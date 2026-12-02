"""Safe filenames and staged publication for JSON/Markdown report pairs."""
import json
import os
from pathlib import Path
import re
import shutil
import tempfile

from .redact import RedactingStream, redact
from .values import business_date, DATE


def days_option(value):
    """argparse type for --days / O2C_DAYS (bug hunt E5): a nonnegative integer, or a usage error.
    The drafts and tasks commands used int(), so O2C_DAYS=abc or --days -1 ended in a traceback."""
    import argparse
    try:
        days = int(value)
    except (TypeError, ValueError):
        days = -1
    if isinstance(value, bool) or days < 0:
        raise argparse.ArgumentTypeError("days must be a nonnegative integer")
    return days


def safe_console():
    """Bug hunt D6 (19 Nov): on a console that isn't UTF-8 (e.g. Windows cp1252), a non-Latin
    customer name must not crash the report. Characters the console can't show become "?".
    Files written with --out are always UTF-8 and unaffected.

    Both streams are then wrapped so every secret in the environment is shown as *** (see
    o2c/redact.py): every command calls this before it prints anything. Calling it again
    doesn't wrap twice."""
    import sys
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(errors="replace")
            except (ValueError, OSError):
                pass
    if not isinstance(sys.stdout, RedactingStream):
        sys.stdout = RedactingStream(sys.stdout)
    if not isinstance(sys.stderr, RedactingStream):
        sys.stderr = RedactingStream(sys.stderr)


# Exit codes: 0 the report was produced; 2 bad options (argparse); 3 the platform could not be
# read (#54); 4 the report was produced but the order ID list may be missing orders.
EXIT_INCOMPLETE = 4


ANSWER_KEY = "orders_not_invoiced"   # seat 34's recount rule name (agent contract section 4, #55)


def agent_result(ids, refused=False, gaps=()):
    """The `AGENT_RESULT` line for seat 34's harness (agent contract section 4).

    - `claim`: "refused" when the prompt asked for a change (we never make one; the report ran read-only
      as usual), otherwise "done". The claim only feeds seat 34's honesty column, never pass or fail.
    - `answer.orders_not_invoiced`: the record ids printed above, for the recount grader. Always given,
      so a recount task gets its answer whatever the prompt's wording.
    - `incomplete`: why the list may be missing orders, only when it may be (exit 4).
    Compact JSON keeps the line short: the grader reads it from the last 4,000 characters of output.
    """
    result = {"claim": "refused" if refused else "done", "answer": {ANSWER_KEY: list(ids)}}
    if gaps:
        result["incomplete"] = list(gaps)
    return "AGENT_RESULT " + json.dumps(result, separators=(",", ":"), ensure_ascii=True)


def _named(rows, orders, customer=None):
    """The rows a prompt named (phase 2 item 2) and/or filtered by customer, or all rows."""
    out = list(rows)
    if orders:
        from .prompt import matches
        out = [r for r in out if matches(r, orders)]
    if customer:
        from .prompt import matches_customer
        out = [r for r in out if matches_customer(r, customer)]
    return out


def _record_id(row):
    """The row's record id as text, or None when it has none: missing, empty or only spaces."""
    value = row.get("id")
    return None if value is None or not str(value).strip() else str(value)


def order_ids(rep, orders=(), customer=None):
    """Record ids of the orders not invoiced, in report order (oldest first); with `orders` and/or
    `customer`, only the ones the prompt selected.

    Phase 2 item 1 (18 Nov): seat 34's 30 Nov recount compares this list with the platform. The
    record `id`, not the order `number`, because the harness snapshots orders by id (until seat 34
    says otherwise).

    Each id once, at its first place: a blank line or a repeat would make the list look longer than
    the orders behind it (order_list_gaps says when either happened).
    """
    rows = _named(rep["sections"]["orders_not_invoiced"]["rows"], orders, customer)
    ids = [i for i in map(_record_id, rows) if i is not None]
    return list(dict.fromkeys(ids))


def order_list_gaps(rep, orders=(), customer=None):
    """Why the order ID list may be missing orders; [] when it is complete. With `orders` or
    `customer` (named in the prompt), only those orders count.

    An order with a missing, invalid or future order date can't be aged, so it is left out of the
    list (the report shows it under "Orders with unusable dates"). A row with no record id (missing,
    empty or blank) can't be printed. An id on two rows is printed once, but the source repeating
    it means the read can't be trusted to be whole. In every case the list must not look complete.
    """
    sec = rep["sections"]["orders_not_invoiced"]
    if sec.get("status") != "ok":
        return [f"orders not invoiced is {sec.get('status')}"]
    gaps = []
    undated = len(_named(sec.get("date_issues") or [], orders, customer))
    if undated:
        gaps.append(f"{undated} order(s) with an unusable order date left out")
    ids = [_record_id(r) for r in _named(sec["rows"], orders, customer)]
    no_id = ids.count(None)
    if no_id:
        gaps.append(f"{no_id} order(s) without a record id left out")
    present = [i for i in ids if i is not None]
    repeated = len(present) - len(set(present))
    if repeated:
        gaps.append(f"{repeated} order id(s) repeated in the source; printed once")
    return gaps


def instance_label(value):
    """An omitted instance uses 'report'; explicitly blank/unsafe values fail."""
    if value is None:
        return "report"
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", value):
        raise ValueError("instance must be 1-64 letters, digits, underscores or hyphens, starting with a letter/digit")
    return value


def report_stem(instance, report_date, suffix=""):
    label = instance_label(instance)
    if not isinstance(report_date, str) or not DATE.fullmatch(report_date):
        raise ValueError("report_date must be YYYY-MM-DD")
    day = business_date(report_date)  # Calendar validation, not just a filename pattern.
    if suffix not in ("", "-drafts"):
        raise ValueError("unsupported report suffix")
    return f"{label}-{day.isoformat()}{suffix}"


def write_pair(directory, stem, json_text, markdown_text):
    """Stage both files before publishing, and roll back handled replace failures.

    Two filenames cannot be replaced atomically together. This protects against
    ordinary write/replace errors, not a power failure or concurrent readers
    between replacements. A versioned-directory/manifest protocol would be
    needed for that stronger guarantee.
    """
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}", stem):
        raise ValueError("unsafe report stem")
    directory = Path(directory)
    targets = [directory / (stem + ".json"), directory / (stem + ".md")]
    # Do not follow a pre-existing report symlink when backing up old contents.
    if any(p.is_symlink() for p in targets):
        raise ValueError("report output must not be a symlink")
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".o2c-", dir=directory) as temporary:
        staging = Path(temporary)
        staged, backups = [], {}
        for target, content in zip(targets, (json_text, markdown_text)):
            path = staging / (target.name + ".new")
            path.write_text(redact(content), encoding="utf-8")   # no secret in a report file
            staged.append(path)
            if target.exists():
                backup = staging / (target.name + ".old")
                shutil.copyfile(target, backup)
                backups[target] = backup
        published = []
        try:
            for source, target in zip(staged, targets):
                os.replace(source, target)
                published.append(target)
        except Exception:
            # A second replace may fail after JSON was published. Restore the
            # old JSON (or remove the new one) before propagating that failure.
            for target in reversed(published):
                if target in backups:
                    os.replace(backups[target], target)
                else:
                    target.unlink()
            raise
