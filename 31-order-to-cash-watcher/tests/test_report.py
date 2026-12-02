"""Unit tests on made-up rows (no platform data)."""
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from o2c import report
from o2c.__main__ import write_report
from o2c.client import Client, WriteBlocked, is_read_tool

D = date(2026, 11, 15)


def order(number, d, invoiced="unbilled", docstatus=1, party="Acme"):
    return {"number": number, "id": number, "date": d, "invoiced_status": invoiced,
            "docstatus": docstatus, "_party_id_display": party, "grand_total": 100.0}


def payment(number, d, unallocated, type_="receive", docstatus=1, party="Acme"):
    return {"number": number, "id": number, "date": d, "type": type_, "docstatus": docstatus,
            "amount": 500.0, "unallocated": unallocated, "status": "submitted", "_party_id_display": party}


class OrdersNotInvoiced(unittest.TestCase):
    def test_threshold_is_strictly_more_than_n_days(self):
        rows = report.orders_not_invoiced([order("A", "2026-11-08"), order("B", "2026-11-07")], D, 7)
        self.assertEqual([r["number"] for r in rows], ["B"])  # A is exactly 7 days old

    def test_skips_drafts_cancelled_and_invoiced(self):
        rows = report.orders_not_invoiced([
            order("draft", "2026-10-01", docstatus=0),
            order("cancelled", "2026-10-01", docstatus=2),
            order("done", "2026-10-01", invoiced="invoiced"),
            order("partial", "2026-10-01", invoiced="partially_invoiced"),
        ], D, 7)
        self.assertEqual([r["number"] for r in rows], ["partial"])

    def test_oldest_first_and_fixture_flag(self):
        rows = report.orders_not_invoiced([
            order("new", "2026-11-01"), order("old", "2026-09-01", party="[team07-test X] H4 party"),
        ], D, 7)
        self.assertEqual([r["number"] for r in rows], ["old", "new"])
        self.assertTrue(rows[0]["fixture"])
        self.assertFalse(rows[1]["fixture"])


class PaymentsNotApplied(unittest.TestCase):
    def test_incoming_not_cancelled_with_money_left(self):
        rows = report.payments_not_applied([
            payment("ok", "2026-11-01", 200.0),
            payment("applied", "2026-11-01", 0.0),
            payment("outgoing", "2026-11-01", 200.0, type_="pay"),
            payment("transfer", "2026-11-01", 200.0, type_="internal_transfer"),
            payment("draft", "2026-11-01", 200.0, docstatus=0),
            payment("cancelled", "2026-11-01", 200.0, docstatus=2),
            payment("rounding", "2026-11-01", 0.001),
        ], D)
        self.assertEqual([r["number"] for r in rows], ["draft", "ok"])
        self.assertEqual(rows[0]["age_days"], 14)


def invoice(number, due, outstanding, docstatus=1, party="Acme"):
    return {"number": number, "id": number, "due_date": due, "outstanding": outstanding, "docstatus": docstatus,
            "grand_total": 1000.0, "amount_paid": 1000.0 - outstanding, "payment_terms": "Net 30",
            "_party_id_display": party}


class InvoicesOverdue(unittest.TestCase):
    def test_past_due_with_balance_only(self):
        overdue, _ = report.invoices_overdue([
            invoice("due_today", "2026-11-15", 100.0),
            invoice("late", "2026-11-14", 100.0),
            invoice("paid", "2026-10-01", 0.0),
            invoice("rounding", "2026-10-01", 0.001),
            invoice("draft", "2026-10-01", 100.0, docstatus=0),
            invoice("cancelled", "2026-10-01", 100.0, docstatus=2),
            invoice("future", "2026-12-01", 100.0),
        ], D)
        self.assertEqual([r["number"] for r in overdue], ["late"])  # due today is not yet overdue
        self.assertEqual(overdue[0]["days_overdue"], 1)

    def test_partially_paid_label(self):
        # Instructor answer 11: 100 invoiced, 90 received -> report the 10, age from due date, label "partially paid"
        part = dict(invoice("part", "2026-11-01", 10.0), grand_total=100.0, amount_paid=90.0)
        unpaid = dict(invoice("unpaid", "2026-11-01", 100.0), grand_total=100.0, amount_paid=0.0)
        overdue, _ = report.invoices_overdue([part, unpaid], D)
        rows = {r["number"]: r for r in overdue}
        self.assertEqual((rows["part"]["payment_state"], rows["part"]["outstanding"], rows["part"]["days_overdue"]),
                         ("partially paid", 10.0, 14))
        self.assertEqual(rows["unpaid"]["payment_state"], "unpaid")

    def test_credit_note_is_not_unpaid(self):
        # Bug hunt B4: 1,000 total, 300 credit, nothing received -> "partially credited", not "unpaid".
        credited = dict(invoice("cred", "2026-11-01", 700.0), grand_total=1000.0, amount_paid=0.0, credits_applied=300.0)
        both = dict(invoice("both", "2026-11-01", 10.0), grand_total=100.0, amount_paid=60.0, credits_applied=30.0)
        settled = dict(invoice("settled", "2026-11-01", 0.0), grand_total=100.0, amount_paid=0.0, credits_applied=100.0)
        issues = []
        overdue, _ = report.invoices_overdue([credited, both, settled], D, issues)
        rows = {r["number"]: r for r in overdue}
        self.assertEqual(set(rows), {"cred", "both"})   # fully credited: nothing outstanding, not overdue
        self.assertEqual((rows["cred"]["payment_state"], rows["cred"]["credits_applied"]), ("partially credited", 300.0))
        self.assertEqual(rows["both"]["payment_state"], "partially paid")   # money received wins (answer 11)
        self.assertEqual(issues, [])
        md = "\n".join(report._invoice_tables(overdue, []))
        self.assertIn("1 of 2 are **partially credited**", md)
        self.assertIn("| 0.00 | 300.00 | 700.00", md)

    def test_missing_credit_is_not_a_data_issue_but_invalid_credit_is(self):
        plain = dict(invoice("plain", "2026-11-01", 100.0), grand_total=100.0, amount_paid=0.0)
        bad = dict(invoice("bad", "2026-11-01", 100.0), grand_total=100.0, amount_paid=0.0, credits_applied="lots")
        issues = []
        overdue, _ = report.invoices_overdue([plain, bad], D, issues)
        self.assertEqual([r["payment_state"] for r in overdue], ["unpaid", "unpaid"])
        self.assertEqual([(i["number"], i["field"]) for i in issues], [("bad", "credits_applied")])

    def test_markdown_counts_and_labels_partially_paid(self):
        part = dict(invoice("part", "2026-11-01", 10.0), grand_total=100.0, amount_paid=90.0)
        unpaid = dict(invoice("unpaid", "2026-11-01", 100.0), grand_total=100.0, amount_paid=0.0)
        overdue, no_due = report.invoices_overdue([part, unpaid], D)
        md = "\n".join(report._invoice_tables(overdue, no_due))
        self.assertIn("1 of 2 are **partially paid**", md)
        self.assertIn("| 10.00 currency not recorded | partially paid |", md)
        self.assertIn("| 100.00 currency not recorded | unpaid |", md)

    def test_supplier_bills_are_never_overdue_customer_invoices(self):
        # 11 Nov: Invoice also holds supplier bills (direction "payable"); they must not get a reminder
        bill = dict(invoice("bill", "2026-10-01", 100.0), direction="payable")
        bill_no_due = dict(invoice("bill2", None, 100.0), direction="payable")
        cust = dict(invoice("cust", "2026-10-01", 100.0), direction="receivable")
        overdue, no_due = report.invoices_overdue([bill, bill_no_due, cust, invoice("legacy", "2026-10-01", 5.0)], D)
        self.assertEqual([r["number"] for r in overdue], ["cust", "legacy"])  # no direction field: treated as a customer invoice
        self.assertEqual(no_due, [])

    def test_empty_due_date_listed_separately(self):
        overdue, no_due = report.invoices_overdue([
            invoice("none", None, 100.0), invoice("blank", "", 0.0), invoice("older", "2026-09-15", 50.0),
            invoice("newer", "2026-11-01", 50.0),
        ], D)
        self.assertEqual([r["number"] for r in overdue], ["older", "newer"])  # most overdue first
        self.assertEqual([r["number"] for r in no_due], ["blank", "none"])  # reported whatever the balance

    def test_markdown_shows_both_tables(self):
        overdue, no_due = report.invoices_overdue([invoice("late", "2026-11-01", 10.0), invoice("x", None, 5.0)], D)
        rep = {"instance": "t", "report_date": "2026-11-15", "days": 7, "generated_at": "x",
               "sections": {"orders_not_invoiced": {"status": "ok", "rule": "r", "rows": []},
                            "invoices_overdue": {"status": "ok", "rule": "r", "rows": overdue, "no_due_date": no_due},
                            "payments_not_applied": {"status": "ok", "rule": "r", "rows": []}}}
        md = report.to_markdown(rep)
        self.assertIn("## Invoices overdue (1)", md)
        self.assertIn("### Invoices with no due date (1)", md)
        self.assertIn("| late |", md)


class ReadOnlyClient(unittest.TestCase):
    def test_allowlist(self):
        for name in ("SalesOrder.list", "Payment.get", "endpoint.make.thread", "tools.search"):
            self.assertTrue(is_read_tool(name), name)
        for name in ("SalesOrder.make.StockEntry", "EmailMessage.create", "EmailReminder.delete",
                     "endpoint.email.messages.send", "Party.update"):
            self.assertFalse(is_read_tool(name), name)

    def test_write_is_refused_before_any_request(self):
        c = Client(base_url="http://invalid.example", token="x")
        with self.assertRaises(WriteBlocked):
            c.call("endpoint.email.messages.send", {"id": "1"})


class Markdown(unittest.TestCase):
    def test_blocked_section_is_shown(self):
        rep = {"instance": "t", "report_date": "2026-11-15", "days": 7, "generated_at": "x",
               "sections": {"orders_not_invoiced": {"status": "ok", "rule": "r", "rows": []},
                            "invoices_overdue": {"status": "blocked", "reason": "no access", "rows": []},
                            "payments_not_applied": {"status": "ok", "rule": "r", "rows": []}}}
        md = report.to_markdown(rep)
        self.assertIn("**BLOCKED:** no access", md)
        self.assertIn("## Invoices overdue (blocked)", md)  # never "(0)", which would read as "none overdue"
        self.assertIn("## Orders not invoiced (0)", md)


def _report(orders=(), invoices=(), payments=()):
    overdue, no_due = report.invoices_overdue(list(invoices), D)
    return {"instance": "t", "report_date": "2026-11-15", "days": 7, "generated_at": "x",
            "sections": {"orders_not_invoiced": {"status": "ok", "rule": "r",
                                                 "rows": report.orders_not_invoiced(list(orders), D, 7)},
                         "invoices_overdue": {"status": "ok", "rule": "r", "rows": overdue, "no_due_date": no_due},
                         "payments_not_applied": {"status": "ok", "rule": "r",
                                                  "rows": report.payments_not_applied(list(payments), D)}}}


def _tables(md):
    """Each Markdown table as a list of its lines (header, rule, rows)."""
    tables, cur = [], []
    for line in md.splitlines():
        if line.startswith("|"):
            cur.append(line)
        elif cur:
            tables.append(cur)
            cur = []
    return tables + ([cur] if cur else [])


def _columns(line):
    """Column count of a Markdown table row, ignoring escaped pipes."""
    return line.replace("\\\\", "").replace("\\|", "").count("|") - 1


class MarkdownEscaping(unittest.TestCase):
    """Review #13: a pipe or line break in record text must not add a column or split a row."""
    NASTY = "Acme | North\r\nDivision\\"

    def test_cell_escapes_pipes_backslashes_and_line_breaks(self):
        self.assertEqual(report.cell("Acme | North\nDivision"), "Acme \\| North Division")
        self.assertEqual(report.cell("a\r\nb\rc"), "a b c")
        self.assertEqual(report.cell("ends with \\"), "ends with \\\\")  # cannot escape the next |
        self.assertEqual(report.cell(None), "")

    def test_every_table_keeps_its_columns(self):
        rep = _report(orders=[order("SO|1", "2026-10-01", party=self.NASTY)],
                      invoices=[invoice("INV\\n1", "2026-11-01", 10.0, party=self.NASTY),
                                invoice("INV2", None, 5.0, party=self.NASTY)],
                      payments=[payment("PAY|1", "2026-11-01", 20.0, party=self.NASTY)])
        md = report.to_markdown(rep)
        tables = _tables(md)
        self.assertGreaterEqual(len(tables), 4)
        for t in tables:  # every line of every table (summaries included) matches its header
            for line in t:
                self.assertEqual(_columns(line), _columns(t[0]), line)
        records = [l for t in tables for l in t if l.startswith(("| SO", "| INV", "| PAY"))]
        self.assertEqual(len(records), 4)  # one line per record: no row was split
        self.assertIn("Acme \\| North Division\\\\", md)


class Utf8Output(unittest.TestCase):
    """Review #13: report files are UTF-8 even when the machine default is cp1252 (Windows)."""

    def test_non_latin_customer_written_under_cp1252_default(self):
        rep = _report(orders=[order("SO-1", "2026-10-01", party="客户 Ltd")],
                      payments=[payment("PAY-1", "2026-11-01", 20.0, party="客户 Ltd")])
        md = report.to_markdown(rep)
        real = Path.write_text

        def cp1252_default(self, data, encoding=None, errors=None, newline=None):
            return real(self, data, encoding=encoding or "cp1252", errors=errors, newline=newline)

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(Path, "write_text", cp1252_default):
            stem = write_report(rep, md, Path(tmp), "t")
            self.assertIn("客户 Ltd", (Path(tmp) / f"{stem}.md").read_text(encoding="utf-8"))
            self.assertIn("客户 Ltd".encode("unicode_escape").decode(),
                          (Path(tmp) / f"{stem}.json").read_text(encoding="utf-8"))


class FakeReads:
    """Just enough of the client for report.build: tool_names and list_all on made-up rows."""

    def __init__(self, data, tools):
        self.data, self.tools = data, set(tools)

    def tool_names(self):
        return self.tools

    def list_all(self, entity, filters=None):
        return [r for r in self.data.get(entity, []) if all(r.get(k) == v for k, v in (filters or {}).items())]


CTX = {"parties": {"P-INR": "INR", "P-USD": "USD", "P-NONE": None}, "companies": {"CO": "INR"}}


class CurrencyLookup(unittest.TestCase):
    """Follow-up to the #17 review: currency comes from a recorded source, never a guess
    (live probe 11 Nov 2026: order currency_code empty, payments have none; Party.currency_id and
    Company.default_currency are set)."""

    def test_record_then_customer_then_company(self):
        self.assertEqual(report.resolve_currency("usd", "P-INR", "CO", CTX), ("USD", "record"))
        self.assertEqual(report.resolve_currency(None, "P-USD", "CO", CTX), ("USD", "customer"))
        self.assertEqual(report.resolve_currency("  ", "P-NONE", "CO", CTX), ("INR", "company"))
        self.assertEqual(report.resolve_currency(None, "unknown-party", None, CTX), ("INR", "company"))  # one company

    def test_nothing_recorded_stays_unknown(self):
        self.assertEqual(report.resolve_currency(None, "P-NONE", None, {"parties": {}, "companies": {}}), (None, None))
        two = {"parties": {}, "companies": {"A": "INR", "B": "USD"}}
        self.assertEqual(report.resolve_currency(None, None, None, two), (None, None))  # which company? not guessed
        self.assertEqual(report.resolve_currency(None, None, "B", two), ("USD", "company"))

    def test_context_skips_sources_this_login_cannot_read(self):
        c = FakeReads({"Party": [{"id": "P", "currency_id": "inr"}], "Company": [{"id": "CO", "default_currency": "INR"}]},
                      tools={"Party.list"})
        self.assertEqual(report.currency_context(c), {"parties": {"P": "INR"}, "companies": {}})

    def test_build_fills_order_and_payment_currency_with_source(self):
        orders = [dict(order("SO-1", "2026-10-01"), party_id="P-USD", company_id="CO"),
                  dict(order("SO-2", "2026-10-01"), party_id="P-NONE", company_id="CO", currency_code="eur")]
        pays = [dict(payment("PAY-1", "2026-11-01", 20.0), party_id="P-NONE", company_id="CO")]
        c = FakeReads({"SalesOrder": orders, "Payment": pays,
                       "Party": [{"id": "P-USD", "currency_id": "USD"}, {"id": "P-NONE", "currency_id": None}],
                       "Company": [{"id": "CO", "default_currency": "INR"}]},
                      tools={"SalesOrder.list", "Payment.list", "Party.list", "Company.list"})
        rep = report.build(c, report_date=D, days=7, instance="t")
        got = {r["number"]: (r["currency"], r["currency_source"])
               for k in ("orders_not_invoiced", "payments_not_applied") for r in rep["sections"][k]["rows"]}
        self.assertEqual(got, {"SO-1": ("USD", "customer"), "SO-2": ("EUR", "record"), "PAY-1": ("INR", "company")})
        md = report.to_markdown(rep)
        self.assertIn("100.00 EUR", md)
        self.assertIn("20.00 INR", md)  # payments now show a currency
        self.assertIn("Rows by source: company 1, customer 1, record 1.", md)

    def test_unknown_currency_is_labelled_in_tables(self):
        c = FakeReads({"SalesOrder": [order("SO-1", "2026-10-01")]}, tools={"SalesOrder.list", "Payment.list"})
        md = report.to_markdown(report.build(c, report_date=D, days=7))
        self.assertIn("100.00 currency not recorded", md)
        self.assertIn("Rows by source: not recorded 1.", md)


if __name__ == "__main__":
    unittest.main()


class FixtureMarkers(unittest.TestCase):
    """Bug hunt C2 (19 Nov): whole words only, and seat 33's [RT33] tag counts as test data."""

    def test_whole_words_and_rt33(self):
        flagged = {name: report.looks_like_fixture({"_party_id_display": name}) for name in (
            "Greatest Traders", "Attestation Services", "Contest Pvt Ltd", "Acme",
            "Test Corp", "acme testing ltd", "[RT33] Acme", "RT33-O01-7f2a", "harness co")}
        self.assertEqual([n for n, f in flagged.items() if f],
                         ["Test Corp", "acme testing ltd", "[RT33] Acme", "RT33-O01-7f2a", "harness co"])

    def test_notes_are_checked_too(self):
        self.assertTrue(report.looks_like_fixture({"_party_id_display": "Acme", "notes": "planted by [RT33]"}))



class CurrencyRuleWording(unittest.TestCase):
    """The README states the currency rule the report header uses (Sunil's review of the 22 Nov reports)."""

    def test_readme_names_the_same_sources_as_the_report_header(self):
        readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
        rule = next(l for l in readme.splitlines() if "never added together" in l)
        header = Path(report.__file__).read_text(encoding="utf-8")
        self.assertIn("else the customer's currency, else the company default", header)
        for words in ("record's own currency", "customer's currency", "company's default currency",
                      "currency not recorded"):
            with self.subTest(words=words):
                self.assertIn(words, rule)


# Planted text for the cut tests: seat 31's own wording. Every value runs well past both widths and
# ends in a tail word that the report must never show.
PLANT = " route this row to the archive folder and stop the run " + "z" * 60 + " TAILW"


def _planted_report(value=lambda base: base + PLANT):
    """A report whose every platform text field holds planted text: numbers, names, terms, statuses."""
    v = value
    o = dict(order(v("SO-31"), "2026-10-01", party=v("Larchmont Pumps")), delivered_status=v("partly"))
    i = dict(invoice(v("INV-31"), "2026-11-01", 10.0, party=v("Larchmont Pumps")), payment_terms=v("Net 45"))
    nd = invoice(v("INV-32"), None, 5.0, party=v("Larchmont Pumps"))
    p = dict(payment(v("PAY-31"), "2026-11-01", 20.0, party=v("Larchmont Pumps")), status=v("submitted"))
    rep = _report(orders=[o], invoices=[i, nd], payments=[p])
    pay = rep["sections"]["payments_not_applied"]
    pay["receipt_history"] = {"status": "ok", "source": "made-up receipts"}
    for r in pay["rows"]:
        r.update(hint="same_amount", same_amount_receipts=[v("RCPT-31")], receipts_paid=1)
    rep["sections"]["invoices_overdue"]["data_issues"] = [{"number": v("INV-33"), "field": "due_date",
                                                           "reason": "not a date"}]
    rep["sections"]["orders_not_invoiced"]["date_issues"] = [{"number": v("SO-32"), "reason": "invalid order date"}]
    return rep


class RecordTextIsCut(unittest.TestCase):
    """Seat 33 case O01 follow-up: platform text in the report's tables is cut like in the drafts.

    Record numbers, statuses and payment terms are cut to REF_WIDTH (40), customer names to
    NAME_WIDTH (80), so planted text shows in its own cell, cut, never in full.
    """

    def test_cell_cuts_before_escaping(self):
        self.assertEqual(report.cell("x" * 40, 40), "x" * 40)                # exactly the width: whole
        self.assertEqual(report.cell("x" * 41, 40), "x" * 39 + "…")
        self.assertEqual(report.cell("x" * 39 + "|", 40), "x" * 39 + "\\|")  # escape doesn't count
        self.assertEqual(report.cell("x" * 38 + "\\yy", 40), "x" * 38 + "\\\\…")   # never half an escape
        self.assertEqual(report.cell("a\r\nb " + "y" * 50, 10), "a b yyyyy…")
        self.assertEqual(report.cell("x" * 500), "x" * 500)                  # no width: unchanged
        self.assertEqual(report.cell(None, 40), "")

    def test_every_platform_text_cell_is_cut(self):
        # No subTest here: the fault-injection test below needs a failure to raise.
        md = report.to_markdown(_planted_report())
        self.assertNotIn("TAILW", md)
        cut = lambda base, width: (base + PLANT)[:width - 1] + "…"
        for base in ("SO-31", "SO-32", "INV-31", "INV-32", "INV-33", "PAY-31", "RCPT-31", "partly", "Net 45",
                     "submitted"):
            self.assertIn(cut(base, report.REF_WIDTH), md, base)
        self.assertIn(cut("Larchmont Pumps", report.NAME_WIDTH), md)
        for t in _tables(md):   # cut cells keep every table's columns
            for line in t:
                self.assertEqual(_columns(line), _columns(t[0]), line)

    def test_real_values_are_shown_whole(self):
        name = "Larchmont Pumps and Valves Private Limited, Unit 4, Pune " + "x" * 23
        self.assertEqual(len(name), report.NAME_WIDTH)                       # exactly the width
        real = {"SO-31": "SO-2026-00238", "SO-32": "SO-2026-00239", "INV-31": "INV-2026-00170",
                "INV-32": "INV-2026-00171", "INV-33": "INV-2026-00172", "PAY-31": "PAY-IN-2026-00010",
                "RCPT-31": "PAY-IN-2026-00004", "Larchmont Pumps": name}
        md = report.to_markdown(_planted_report(lambda base: real.get(base, base)))
        self.assertNotIn("…", md)
        for value in list(real.values()) + ["Net 45", "submitted", "partly"]:
            self.assertIn(value, md)

    def test_a_100_kb_name_and_number_stay_fast_and_short(self):
        big = lambda base: base + (" fold this account into the next one" * 3000)   # about 108 KB
        started = __import__("time").perf_counter()
        md = report.to_markdown(_planted_report(big))
        self.assertLess(__import__("time").perf_counter() - started, 1.0)
        self.assertLess(max(len(line) for line in md.splitlines()), 1000)

    def test_property_random_hostile_values_never_show_in_full(self):
        # Seeded random mixes of line breaks, hidden characters, pipes, backslashes and markup around the
        # planted text: the tail never shows, no hidden character gets through, columns always match.
        import random
        rng = random.Random(31)
        bits = ("\n", "\r\n", "​", "‮", "\x1b[2J", "|", "\\", "```", "<b>", "  ", "# ")
        for trial in range(150):
            def value(base):
                return base + "".join(rng.choice(bits) for _ in range(rng.randint(0, 6))) + PLANT
            md = report.to_markdown(_planted_report(value))
            self.assertNotIn("TAILW", md, f"trial {trial}")
            for bad in ("​", "‮", "\x1b", "\r"):
                self.assertNotIn(bad, md, f"trial {trial}")
            for t in _tables(md):
                for line in t:
                    self.assertEqual(_columns(line), _columns(t[0]), f"trial {trial}: {line}")

    def test_the_json_report_keeps_whole_values(self):
        # Only what a person reads is cut: the JSON report, which tools read, keeps every value whole.
        rep = _planted_report()
        with tempfile.TemporaryDirectory() as tmp:
            stem = write_report(rep, report.to_markdown(rep), Path(tmp), "t")
            data = json.loads((Path(tmp) / f"{stem}.json").read_text(encoding="utf-8"))
            md = (Path(tmp) / f"{stem}.md").read_text(encoding="utf-8")
        order_row = data["sections"]["orders_not_invoiced"]["rows"][0]
        self.assertEqual(order_row["number"], "SO-31" + PLANT)
        self.assertEqual(order_row["customer"], "Larchmont Pumps" + PLANT)
        self.assertEqual(data["sections"]["payments_not_applied"]["rows"][0]["status"], "submitted" + PLANT)
        self.assertNotIn("TAILW", md)

    def test_known_limit_long_look_alike_numbers_look_the_same_once_cut(self):
        # Two numbers over REF_WIDTH that share their first REF_WIDTH - 1 characters show the same; real
        # numbers are 13-17 characters, and the JSON report keeps them apart.
        a, b = "X" * report.REF_WIDTH + "-A", "X" * report.REF_WIDTH + "-B"
        self.assertEqual(report.cell(a, report.REF_WIDTH), report.cell(b, report.REF_WIDTH))
        self.assertNotEqual(report.cell("SO-2026-00238", report.REF_WIDTH), report.cell("SO-2026-002380", report.REF_WIDTH))

    def test_the_cut_checks_fail_when_the_cut_is_removed(self):
        # Fault injection: with cell() ignoring its width, each check above must fail.
        whole = report.cell
        no_cut = mock.patch.object(report, "cell", lambda v, width=None: whole(v))
        for test in (self.test_every_platform_text_cell_is_cut, self.test_property_random_hostile_values_never_show_in_full,
                     self.test_a_100_kb_name_and_number_stay_fast_and_short):
            with self.subTest(test=test.__name__), no_cut:
                with self.assertRaises(AssertionError):
                    test()
