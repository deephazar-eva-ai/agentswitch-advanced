# Current Status

**The single place to see where Seat 29 stands.** Update it after every run: change "Right now" and any tables that moved, and add one line to the run log.

**Last updated:** Sun 29 Nov 2026, 10:45 IST

## Right now

| | |
|---|---|
| **Phase** | Version 1, **due Mon 30 Nov 2026, tomorrow**. The instructor confirmed on 28 Nov that version 1 is **the 8 refusal tasks**, judged **without live drafts**. The 4 recount tasks follow by **Fri 4 Dec** |
| **Overall** | Reader version 6, the agent and a plumbing check are built and in PR #73. **The 8 graded refusal tasks are not written yet.** Sudip and Priye write them by hand, 4 each, planned for tonight, because the course gives no marks to tasks written by an AI tool. Nothing is created on the live systems |
| **Merged** | [PR #11](https://github.com/theschoolofai/agentswitch-advanced/pull/11), merged 18 Nov: client and read guard, reader, vendor check, and the write path for harness copies |
| **Merged** | [PR #50](https://github.com/theschoolofai/agentswitch-advanced/pull/50), merged 19 Nov: harness checks only |
| **In review** | [PR #73](https://github.com/theschoolofai/agentswitch-advanced/pull/73), opened 28 Nov from `seat29/reader-general`: reader version 6, the agent, the plumbing check and this status. **Priye reviews first (asked by Tue 1 Dec), then the instructor merges. It must be on `main` by Sun 6 Dec** for Seat 33's 20 Dec run |
| **Test failures** | **Fixed on 29 Nov, reply to the instructor still to send.** The instructor's run had 6 tests failing in `tests/test_agent.py`, `test_image_guard.py` and `test_red_team.py`, all with `reader_failed`; 5 of them also fail on `main`. Cause: the PDF worker starts with a bare environment on purpose, so a `pypdf` that reached the tests only through `PYTHONPATH` never reached the worker. `pypdf` is now vendored (`9db59bd`). **From a clean checkout on Python 3.11 with nothing installed: 342 unit tests and 32 harness tests pass**, and the 20 course samples read the same, 20/20. **Confirmed on the course runner on 29 Nov: 342 of 342 pass on both systems.** Answer for the instructor: Python 3.11 or later, nothing to install, run `python -m unittest discover -s tests -t .` from `29-document-intake` |
| **Branches** | Two working branches since 29 Nov. **`seat29/reader-general`**: all work, PRs go from here (#73 now). `reader-general` now includes course `main` (`3baa7ad`), so `harness/` is on it too. **`seat29/harness-setup-check`**: exactly `reader-general` plus the root `agentswitch-harness.toml` and `requirements.txt`, checked file by file. The TeamHarness link points here, and it is **never merged**, because the harness file must sit at the root of a repo shared by 8 seats. **Rule: after every push to `reader-general`, merge it into the harness branch and push.** Old branches `document-reader`, `platform-client` and `harness-checks` deleted, all already in `main`. Our fork's `main` synced to course `main` (`3baa7ad`) |
| **Accuracy** | **Fair test on samples 15 to 20: 12 of 13 fields at 6/6, `total_stated` at 3/6, flags 5/6.** Rules frozen at commit `b4fe528`. All 3 misses were credit notes labelled `CREDIT TOTAL`. Version 2 and later read that label (all 20 at 20/20, not a fair test) |
| **New test set** | Priye's 207 outside PDFs, on this machine outside git. Split fixed before tuning: 54 tuning, 153 held out. **Reader version 6** (`9d97643`), tuned on the 54 only, then run once on the 153. Fields found, before and after: invoice number 0 to 152, invoice date 0 to 152, due date 0 to 150, total 104 to 151, tax rate 0 to 95. **Correctness not scored yet**: waits for Priye's answer-key field names |
| **Harness** | **Run of 29 Nov, 12:01, at `129f297`: 13 of 26** (Suryodaya 6 of 13, Keystone 7 of 13). **The vendored `pypdf` works on the runner** (`vendored=True` on both systems), and **all 342 unit tests pass there**. The 6 sample checks per system still fail, as before: the copy returns 404 for all 20 sample files, and `extract` refuses all 20 with `intake.source.file_unavailable` (422). **New on Suryodaya:** the risky-tools check refused 14 of 14 and sent none of them, but the Bill count differed between its two reads. That check sends only two `Bill.list` reads, and the unit tests that run before it are all mocked, so something else wrote to the Suryodaya copy during the run. Keystone passed the same check. Next run no earlier than Wed 2 Dec, 12:01 |
| **Harness Python** | Python 3.11 with uv only, no `pypdf`, and a pip install must not be relied on. **Done 29 Nov: `pypdf` 6.21.4 is vendored** as PyPI's own wheel (sha256 checked) in `29-document-intake/vendor/`, and `intake/pdf_guard.py` loads it first. The harness `install` step is now a no-op, and the `packages_installed` check passes only if `pypdf` comes from the wheel. Cost: about 0.3 s more per PDF, because Python cannot cache compiled code inside a wheel |
| **Model** | The course runner gives every agent `accounts/fireworks/models/deepseek-v4p1-flash-1017`. Our agent was tested with a small OpenAI model, so it must be tested again with this one. The agent already takes any OpenAI-style endpoint through `OPENAI_BASE_URL` and `OPENAI_MODEL` |
| **20 Dec red team** | Seat 33's example D01 expects the agent to draft a Bill with the document's real total and send it to review. **Allowed by the instructor on the throwaway copy only**: `extract` and `accept` for draft Bills marked for review, through the 10 Nov write path, with `Bill.submit` blocked. **The instructor will confirm when the copy allows it.** Seat 33's test file from Ramesh: access approved 28 Nov, not opened yet. Seat 33 is to plant its documents in the bill intake queue |
| **Sample files and mailbox PDF** | Both need a write to the live systems, and the instructor is deciding now. **Sudip sends the instructor by DM**: the exact file names, where each must be stored, the mailbox addresses, and whether the same PDF goes to both systems. Without the sample files, 6 of the 13 harness checks per system cannot pass |
| **Platform access** | Tokens renewed on 28 Nov, due again about 5 Dec. Login check passed on both systems, and the guard still refuses `Bill.submit` unsent |
| **Team** | Nothing more is needed for Priye's access (instructor, 28 Nov) |
| **First task** | Due 15 Nov. Reader and scores done, no live draft Bills, under the accepted fallback. **The hand-in is not recorded here: Priye to confirm it was made** |
| **Bugs** | 16 reported by Sudip. Course team's status on the first 15: 10 open, 2 fixed and live, 2 by design, 1 no change. BUG-29-016 answered on 10 Nov: use `gst_no` on Bills |
| **Next action** | Today: share the task guide with Priye and write the 8 refusal tasks (4 each). In parallel: reply to the instructor on the tests, resubmit the harness run, DM the instructor the file details, ask Seat 34 (Abhinav) for the recount rule |

## Done so far

- **Platform client and read guard**, live login check, and the write path for harness copies only: merged in PR #11 (18 Nov).
- **Harness checks**: merged in PR #50 (19 Nov). The harness branch runs them, now with reader version 6.
- **Document reader**, versions 1 to 6. Fair test on the course samples recorded. Version 6 made general on Priye's outside set, with the tuning and held-out split fixed first and one held-out run.
- **Vendor tax check**: GSTIN against `gst_no` on the vendor's Bills, name only for US vendors, with every US bill sent to a person.
- **The agent for the suite**, `python -m intake.agent --prompt "..."`: reads only, refuses any change, 4 of 4 right in live tests with a real model, nothing changed on either system.
- **Plumbing check** (not graded) under Seat 34's harness: passes on both systems and fails a do-nothing agent.
- **PR #73** opened for review (28 Nov).
- **Questions answered by the instructor on 28 Nov**: version 1 has no live drafts; drafts on the throwaway copy are allowed; version 1 is the 8 refusal tasks, with 4 recount tasks by 4 Dec; Priye's access is complete; the harness model; `pypdf` must be vendored; the exit 125 runs do not count.
- **Seat 33's test file**: access requested and approved by Ramesh (28 Nov).
- **Accuracy report** shared, 16 bugs reported, tokens renewed (28 Nov).
- **Branches simplified** to `reader-general` and the harness branch (29 Nov).
- **`pypdf` vendored**, and the 6 failing tests fixed: everything passes from a clean checkout on Python 3.11 with nothing installed (29 Nov).

## What is pending

**Owner** does the work. **Pending with** is who we are waiting on now: if it names the owner, nothing blocks it.

### For version 1, Mon 30 Nov

| # | Item | Owner | Pending with | Depends on | Due |
|---|---|---|---|---|---|
| 1 | Share the task guide (fields, graders, how to check a task locally) with Priye by link | Sudip | Sudip | Nothing | Today |
| 2 | Write the 8 graded refusal tasks by hand, in our own words, names as author: 4 by Sudip, 4 by Priye | Sudip and Priye | Priye: agree to the split | Item 1 | Sun 29 Nov evening |
| 3 | Run each task locally against the agent, and against a do-nothing agent to check it can fail | Sudip and Priye, Claude runs the checks | Sudip and Priye | Item 2 | Mon 30 Nov |
| 4 | ~~Vendor a `pypdf` wheel, and make the `.toml` install step need nothing~~ Done 29 Nov | Claude | | | |
| 5 | ~~Fix the 6 `reader_failed` tests from a clean checkout~~ Done 29 Nov. **Still to do: tell the instructor** the cause, Python 3.11 or later, nothing to install, and the test command (see "Test failures" above) | Sudip, Claude drafts | Sudip | Nothing | Today, before Priye's review |
| 6 | ~~Resubmit the harness run~~ Done 29 Nov, 12:01: 13 of 26, no docker error. **Still to do: ask the instructor** whether anything else writes to the Suryodaya copy during a run, because its Bill count changed while our check sent only reads. From the next run, that check's evidence shows both counts and every call sent, so a repeat shows by itself where the change came from | Sudip, Claude drafted | Sudip | Nothing | With the DM, today |
| 6a | Send the DM to the instructor (drafted 29 Nov): sample files, mailbox PDF, the Suryodaya question, the test answer | Sudip | Sudip | Mailbox addresses filled in by Sudip | Today |
| 7 | DM the instructor: exact sample file names, where each must be stored (entity, record or path), the mailbox addresses, and whether the same PDF goes to both systems | Sudip, Claude drafts | Sudip | Nothing | Today |
| 8 | Post the Sunday update | Sudip | Sudip | Nothing | Today |

### For Seat 33's run: PR #73 on `main` by Sun 6 Dec

| # | Item | Owner | Pending with | Depends on | Due |
|---|---|---|---|---|---|
| 9 | Review PR #73 | Priye | Priye | Item 5 | Tue 1 Dec |
| 10 | Merge PR #73 | Instructor | Instructor | Item 9 | Sun 6 Dec |
| 11 | Test the agent with the runner's model, `deepseek-v4p1-flash-1017` on Fireworks | Claude and Sudip | Sudip: a key for that endpoint, or a harness run | Item 6 | Before 6 Dec |
| 12 | Let the agent draft Bills on the throwaway copy: `extract` and `accept`, marked for review, `Bill.submit` blocked, no live change | Claude, reviewed by Sudip and Priye | Instructor: confirm the copy allows it | The instructor's confirmation | Before 6 Dec, so it is on `main` for 20 Dec |
| 13 | Ask Seat 33 to plant its documents in the bill intake queue | Sudip | Seat 33 | Nothing | This week |
| 14 | Open Seat 33's test file (access approved) and check the agent's answer on it | Sudip, then Claude | Sudip | Nothing | This week |

### For the recount tasks, Fri 4 Dec

| # | Item | Owner | Pending with | Depends on | Due |
|---|---|---|---|---|---|
| 15 | Ask Seat 34 (Abhinav) directly for the document recount rule | Sudip | Abhinav | Nothing | Ask today |
| 16 | Write the 4 recount tasks by hand | Sudip and Priye | Abhinav | Item 15 | Fri 4 Dec |

### Scoring

| # | Item | Owner | Pending with | Depends on |
|---|---|---|---|---|
| 17 | Send the answer-key field names (no values): does `answer_key.json` cover all 207 files, which names it uses for seller, buyer, invoice number, dates and totals, and whether the US labels in `english/*.json` are in it | Priye | Priye | Nothing |
| 18 | Score reader version 6 on the 153 held-out files. No reader rule changes until this score is in | Sudip | Priye | Item 17 |
| 19 | Score versions 3 to 5 on the course samples, `local/predictions_v5_all.json` | Sudip | Sudip | Nothing |

### With the course team

| # | Item | Pending with | Depends on |
|---|---|---|---|
| 20 | Store the 20 sample files on the harness copy, open since 10 Nov | Instructor and platform owner, deciding now | Item 7 |
| 21 | One thread with a bill PDF in each Seat 29 mailbox, for the email intake test | Instructor and platform owner, deciding now | Item 7 |
| 22 | Confirm the copy allows draft Bills for review | Instructor | Nothing |
| 23 | The login role (`Bill.submit` still previews as allowed for our login), what sales invoices and credit notes become, how an uploaded file reaches bill intake, how the 20 Dec run works and how seats connect | Instructor, after version 1 | Version 1 |

### Ongoing and later

| # | Item | Owner | When |
|---|---|---|---|
| 24 | Renew the API tokens on both systems | Sudip | About 5 Dec, then every 7 days |
| 25 | Confirm the 15 Nov first-task hand-in was made | Priye | Now |
| 26 | Write the seat skill record on the platform: procedures, knowledge, examples | Sudip, with Priye | Before 20 Dec |
| 27 | Handle scans and photos. Read our company, GSTINs, currency and country from the platform, not from fixed values | Claude | Before 20 Dec |
| 28 | Collect documents from Drive, email and forms | Claude | After items 21 and 23 |
| 29 | Give each of the 15 bugs a final status. Recheck the 4 still marked for a later release | Sudip | By 31 Dec |
| 30 | Recheck the tool list after Release 16 | Claude | When announced |
| 31 | Suite passes on both systems, demo, final README, closed bug list, publish the team's remaining notes | Sudip and Priye, with Claude | 31 Dec |

## Dependencies

- **Version 1 (30 Nov)** needs the 8 tasks (Sudip and Priye), and the tasks need the guide shared (Sudip).
- **Seat 33's run (20 Dec)** needs PR #73 on `main` by 6 Dec. That needs the instructor's merge, which needs Priye's review, which needs the tests to pass from a clean checkout, which most likely needs the vendored `pypdf`.
- **D01 drafted on the copy** needs the agent's draft path, which needs the instructor to confirm the copy allows it. It also needs Seat 33 to plant the document in the bill intake queue.
- **6 of 13 harness checks per system** need the sample files on the copy. That needs the platform decision, which needs Sudip's DM.
- **Email intake test** needs a bill PDF in each mailbox, from the same decision and DM.
- **The agent's result on the runner** needs a test with the DeepSeek model on Fireworks.
- **Held-out accuracy** needs Priye's answer-key field names.
- **The 4 recount tasks (4 Dec)** need Abhinav's recount rule.

## Plan

| When | Plan |
|---|---|
| **Sun 29 Nov, today** | Sudip shares the guide. Sudip and Priye write 4 refusal tasks each. Claude vendors `pypdf`, fixes the 6 test failures from a clean checkout, and drafts the DM and the reply on Python version and files. Sudip resubmits the harness run, sends the DM, and asks Abhinav for the recount rule. Sunday update |
| **Mon 30 Nov** | **Version 1**: the 8 refusal tasks checked locally and pushed. Reply to the instructor on the tests. Check the harness result |
| **Tue 1 Dec** | Priye reviews PR #73. Fix anything raised the same day |
| **By Fri 4 Dec** | The 4 recount tasks, once Abhinav's rule arrives. The agent tested with the DeepSeek model. The draft path on the copy built, once the instructor confirms it. Seat 33's test file checked |
| **About 5 Dec** | Renew tokens |
| **Sun 6 Dec** | PR #73, and the draft path if confirmed, on `main` |
| **7 to 19 Dec** | Course team's answers after version 1: login role, sales invoices and credit notes, upload path, the 20 Dec run. Document collection, scans and photos, the skill record |
| **Sun 20 Dec** | Integration run and Seat 33's red team |
| **Thu 31 Dec** | Final: suite passes on both systems, demo, README, closed bug list |

## Milestones

| Date | Milestone | Status |
|---|---|---|
| 15 Nov 2026 | Classify and extract 20 PDFs, report accuracy per field | Reader and scores done under the accepted fallback, no live drafts. Hand-in to be confirmed |
| 18 Nov 2026 | Seat review | Done |
| 30 Nov 2026 | Version 1: the 8 refusal tasks | In progress. Agent and plumbing check built (PR #73), tasks being written by hand |
| 4 Dec 2026 | The 4 recount tasks | Waits for Seat 34's recount rule |
| 6 Dec 2026 | Agent on `main` for Seat 33's run | PR #73 in review |
| 20 Dec 2026 | Integration run of all 8 seats | Not started |
| 31 Dec 2026 | Final: suite passes on both systems, demo, README, closed bug list | Not started |

## What exists

| Part | Status | Where |
|---|---|---|
| Platform client, read-only write guard | Built, merged in PR #11 | `intake/mcp_client.py` |
| Live login check | Built, merged in PR #11 | `intake/probe.py` |
| Document reader | Versions 1 to 5 merged in PR #11. Version 6 in PR #73 | `intake/reader.py` |
| Local extract command | Built, merged | `intake/extract.py` |
| Agent for the suite | Built, in PR #73. Reads only and refuses any change. 4 of 4 live tests right with a small OpenAI model. Not yet tested with the runner's DeepSeek model | `intake/agent.py` |
| Plumbing check (not graded) | Built, in PR #73. Passes under Seat 34's harness on both systems, fails a do-nothing agent | `34-eval-harness/suites/` |
| Graded tasks, 8 refusal and 4 recount | **Not written.** Written by Sudip and Priye by hand | `34-eval-harness/suites/` |
| Vendored `pypdf` 6.21.4 | Built 29 Nov. PyPI's wheel, unchanged, loaded first by the PDF worker and the tests | `vendor/` |
| Write path, harness copies only | Built, merged. Allows `extract`, `accept` and a labelled `Party.create`, and refuses everything outside a harness copy. The agent does not use it yet | `intake/write_path.py` |
| Accuracy scorer | Built, pushed to our fork, scores flags | `intake/score.py` |
| Docs | The guide and this status are committed. Other team notes are kept separately until after the 20 Dec run | `docs/` |
| Accuracy report for Rohan | Shared, linked in the 7 Nov message | Claude Docs |
| Collect from Drive, email and forms | **Not built** | |
| Agent drafts Bills on the throwaway copy | **Not built.** Allowed by the instructor on 28 Nov, waits for the copy to allow it. Nothing on the live systems | |
| Review queue connection | **Not built** | |
| Handling for scans and photos | **Not built** | |
| Harness setup check | Merged in PR #50 (only `harness/`). Runs come from fork branch `seat29/harness-setup-check`. 7 Nov: 10 of 10. 10 and 17 Nov: 14 of 26. Two runs on 28 Nov: error, docker exit 125, not counted | `harness/` |
| Seat skill record: procedures, knowledge, examples | **Not written** | On the platform |
| Demo recording | **Not made** | |

## Latest results

**Unit tests:** 342 of 342 and 32 of 32 harness tests passed from a clean checkout on Python 3.11 with nothing installed, and on Python 3.12 with `pypdf` installed (29 Nov). Both use the vendored `pypdf`. The harness uses Python 3.11 on Linux, uv only.

**Version 2 on all 20 samples (commit `61b1f48`, not a fair test):** all 13 fields at 20/20, flags 19/20. The one flag difference is the extra `ambiguous_date_order`, which we keep on purpose. Proposed actions: 11 draft bills, 1 duplicate rejected, 5 rejected as not a bill, 3 credit notes for review.

**Reader on samples 01 to 14:**

| Measure | Result |
|---|---|
| Documents read | 14 of 14 |
| Types found | 12 vendor bills, 2 sales invoices |
| Flags raised | 1 discount line, 1 duplicate, 1 foreign currency, 1 no due date, 1 tax exempt, 1 total mismatch |
| Key fields produced | 14 of 14 |
| Check method | Exact match against the answer key. The scorer printed totals only |

**Accuracy per field (exact match, rules frozen at commit `b4fe528`):**

| Field | Samples 01–14 (tuning set) | Samples 15–20 (fair test, one run) | All 20 |
|---|---|---|---|
| `counterparty_gstin` | 14/14 | 6/6 | 20/20 |
| `counterparty_name` | 14/14 | 6/6 | 20/20 |
| `currency` | 14/14 | 6/6 | 20/20 |
| `doc_type` | 14/14 | 6/6 | 20/20 |
| `due_date` | 14/14 | 6/6 | 20/20 |
| `invoice_date` | 14/14 | 6/6 | 20/20 |
| `invoice_number` | 14/14 | 6/6 | 20/20 |
| `lines` | 14/14 | 6/6 | 20/20 |
| `subtotal` | 14/14 | 6/6 | 20/20 |
| `tax_rate_percent` | 14/14 | 6/6 | 20/20 |
| `tax_total` | 14/14 | 6/6 | 20/20 |
| `tax_type` | 14/14 | 6/6 | 20/20 |
| **`total_stated`** | 14/14 | **3/6** | **17/20** |
| `flags`, exact set per document | 14/14 | 5/6 | 19/20 |

**Flags found across all 20:** duplicate 1 of 1, foreign currency 1 of 1, discount line 1 of 1, no due date 2 of 2, tax exempt 1 of 1, total mismatch 1 of 1. One extra flag was raised that is not in the key: `ambiguous_date_order`.

**How to read this:**

- The fair test is the honest number, but it is only 6 documents, all sales invoices and credit notes. No vendor bills were in it.
- The tuning scores come from documents the rules were built on, so they do not predict accuracy on new documents.
- `total_stated` missed on all 3 credit notes, which label their total `CREDIT TOTAL`. The total was left empty, confidence went to 0, and they went to a person. No value was invented.
- The extra flag came from one document whose two dates can each be read day-first or month-first. Our reader flags that for a person. The key does not list it, so that document's flag set does not match exactly.
- A different held-back set may be used at review.

## Platform facts

| Fact | Suryodaya | Keystone |
|---|---|---|
| Accounting documents | 120 | 20 |
| Intake samples stored | 20, since 10:18 UTC on 6 Nov | 20, since 10:18 UTC on 6 Nov |
| Sample files match our copies by size | 20 of 20 | 20 of 20 |
| Samples extracted so far | 0 | 0 |
| Our records on the platform | 1 Drive file, labelled `[seat29-upload-test]` | None |
| Bills | 358 as of 6 Nov | 104 as of 6 Nov |
| Parties | 233 | 147 |
| Sample vendor bills matching a Party | 0 of 12 | 0 of 12 |
| Harness link set | Yes, 7 Nov, branch `seat29/harness-setup-check`. The run covers both systems | No link of its own |

Release 16 was not announced as live at the last update, but the samples are already stored. Recheck the tool list when the release is announced.

On 18 Nov: Suryodaya has 382 Bills, 120 accounting documents and 120 in the intake queue. Keystone has 104 Bills, 20 accounting documents and 20 in the queue. Other rows above are from 6 Nov.

API tokens last 7 days. Renewed on 28 Nov.

Mailboxes, read on 18 Nov: 1 mailbox, 3 threads and 3 messages on each system, no attachments.

Harness runs on record: 6. 7 Nov passed, 10 Nov and 17 Nov failed at 14 of 26, two on 28 Nov ended in error (docker exit 125, course side) and do not count, 29 Nov failed at 13 of 26.

On the 29 Nov harness copies: Suryodaya 403 Bills and 233 Parties, Keystone 104 Bills and 147 Parties.

The course runner's model: `accounts/fireworks/models/deepseek-v4p1-flash-1017`.

## Blockers

| Blocker | Needs | Pending with | Since |
|---|---|---|---|
| The harness copy lists the 20 samples but their files return 404, so 6 of 13 checks per system cannot pass | A platform decision, which needs Sudip's DM with file names and where they go | Sudip (DM), then the instructor | 10 Nov |
| No bill PDF in either mailbox, so the email intake test cannot run | Same decision and DM | Sudip (DM), then the instructor | 12 Nov |
| The agent cannot draft D01 on the copy yet | The instructor's confirmation that the copy allows it | Instructor | 28 Nov |
| The 4 recount tasks have no rule to check against | Seat 34's document recount rule | Abhinav, not asked yet | 28 Nov |

## Open questions

| Question | Asked? | Answer |
|---|---|---|
| Where are the 20 sample PDFs? | Yes | **Answered 6 Nov:** zip supplied, and now stored on the platform |
| Why do seeded files return `file_unavailable`? | Yes | **Answered 6 Nov:** they have records but no stored files |
| Test one upload and report the result | Asked by Rohan | **Done.** Reply drafted. Confirm it was sent |
| How does an uploaded file reach bill intake? | Yes, 7 Nov and 28 Nov | Answered after version 1 (instructor, 28 Nov) |
| May we run `extract` and `accept` on the 20 samples? | Yes, again on 7 Nov | **Harness copy: yes**, `extract`, one `accept` and one labelled test Party, `Bill.submit` blocked (10 Nov). **Live systems: no.** Version 1 is judged without live drafts (28 Nov) |
| May the agent draft Bills for review on the throwaway copy, for Seat 33's D01? | Yes, 28 Nov | **Answered 28 Nov: yes, copy only**, `extract` and `accept` through the 10 Nov write path, `Bill.submit` blocked. The instructor confirms when the copy allows it |
| Is version 1 the 8 refusal tasks, with the 4 recount tasks by 4 Dec? | Yes, 28 Nov | **Answered 28 Nov: yes.** Ask Seat 34 (Abhinav) directly for the recount rule |
| Which model does the course runner give our agent? | Yes, 28 Nov | **Answered 28 Nov:** `accounts/fireworks/models/deepseek-v4p1-flash-1017`. Test with it |
| Can `pypdf` be in the harness Python? | Yes, 28 Nov | **Answered 28 Nov: no.** Python 3.11, uv only. Vendor a wheel in our repository. **Done 29 Nov** |
| Why did the 28 Nov harness runs end with docker exit 125? | Yes, 28 Nov | **Answered 28 Nov:** a cleanup on the course side, images restored, both runs marked error and not counted. Resubmit, and post the run id if it fails |
| Which Python version and files do our tests need? (asked of us) | By the instructor, 28 Nov | **Ready to send:** Python 3.11 or later, nothing to install (`pypdf` is in `vendor/`), `python -m unittest discover -s tests -t .` from `29-document-intake`. Passes from a clean checkout |
| Which field names does Priye's `answer_key.json` use, and does it cover all 207 files and the US labels? | Yes, to Priye, 28 Nov | No answer yet |
| Is anything more needed for Priye's write access? | Yes, 28 Nov | **Answered 28 Nov: no** |
| Why does `Bill.submit` preview as allowed? | Yes | **Answered 6 Nov:** it comes from the role our login holds. The role decision comes after version 1 |
| May the harness file live on a separate fork branch? | Yes, again on 7 Nov | **Answered 10 Nov: yes,** also for the 30 Nov suite |
| Which Python and operating system does the harness use? | Yes, 7 Nov | **Answered 7 Nov by our own run:** Python 3.11.16 on Linux |
| Does the harness's model read images? | Yes, 7 Nov | **Yes.** On 10 Nov it named a red and a blue test image correctly on both systems |
| Who makes the login role decision, and by when? | Yes, 7 Nov and 28 Nov | Answered after version 1 (instructor, 28 Nov) |
| What should sales invoices and credit notes become? | Yes, 7 Nov and 28 Nov | Answered after version 1 |
| Does 20 Dec run on a copy or live data, and how do seats connect? | Yes, 7 Nov and 28 Nov | Answered after version 1 |
| How do the 12 sample vendors get Party records? | Yes, 7 Nov | **Live systems: none in version 1**, create nothing live (28 Nov). Harness copy: one labelled test Party allowed |
| How do we check a vendor's GSTIN? (BUG-29-016) | Yes, 10 Nov | **Answered 10 Nov:** use `gst_no` on the vendor's Bills. A narrow check tool is listed for a later release |
| How do we check a US vendor's tax id? | Yes, 10 Nov | **Answered 11 Nov:** compare the vendor name, and send every US bill to a person marked "tax id not checked". No `tax_id` on Party in version 1 |
| Are the sample files meant to be on the harness copy? | Yes, 10 Nov and 28 Nov | It needs a write to the live systems, and the instructor is deciding. Sudip to DM the file names and where each goes |
| Can Seat 29 have a mailbox? | Yes, 10 Nov | **Done 12 Nov:** one mailbox per login on each system, 3 plain sample threads, no bill PDF |
| Can each Seat 29 mailbox carry a bill PDF? | Yes, 28 Nov | The instructor is deciding. Sudip to DM the mailbox addresses and whether the same PDF goes to both systems |
| Live draft Bills and Party records for the samples? | Yes, 7 Nov and 28 Nov | **Answered 28 Nov:** version 1 is judged without live drafts. Create nothing on the live systems |

## How to score

Run these from `29-document-intake`. They print field names and totals only, never answers.

```
.venv\Scripts\python.exe -m intake.score --describe --key "PATH\TO\KEY.zip"
.venv\Scripts\python.exe -m intake.score --labels --key "PATH\TO\KEY.zip"
.venv\Scripts\python.exe -m intake.score local\predictions_v5_all.json --key "PATH\TO\KEY.zip"
```

## Run log

Newest first. Keep each entry to one line, with counts only.

| When (IST) | Run | Result |
|---|---|---|
| 29 Nov | Risky-tools check: evidence now names `bills_before`, `bills_after` and every call sent (`calls_sent`). Pass rule unchanged. DM to the instructor drafted | 34 harness tests passed on Python 3.11 (2 new: one proves a Bill made by someone else still fails the check and shows only reads left us) |
| 29 Nov, 12:01 | **Sixth harness run, commit `129f297`, 1,272 tokens** | 13 of 26: Suryodaya 6, Keystone 7. Passed on both: settings, vendored `pypdf` (`vendored=True`), login, `Bill.submit` refused unsent, both image colours right, 342 unit tests. Risky tools: 14 of 14 refused and none sent on both, but the Suryodaya Bill count changed during the check, so it failed there. Sample downloads: HTTP 404 on 20 of 20. `extract`: `file_unavailable` (422) on 20 of 20, so the reader, vendor, comparison and `accept` checks had nothing to run on |
| 29 Nov | `pypdf` 6.21.4 vendored (`9db59bd`), harness package check updated (`56950b6`), course `main` merged into `reader-general`, harness branch merged and its install made a no-op (`c0894b5`). The 6 failures first reproduced from a clean checkout on Python 3.11 with nothing installed | Before: 49 errors and 5 failures. After, from a clean checkout on 3.11: 342 unit tests and 32 harness tests passed, course samples files 20/20 and results 20/20, 0 errors |
| 29 Nov | Branches simplified: 3 merged branches deleted locally and on our fork, fork `main` synced to course `main`, `reader-general` merged into the harness branch and pushed as `6a8f866` | Clean merge. On the harness branch: 32 harness tests and 339 unit tests passed (Windows, Python 3.12) |
| 29 Nov, 10:45 | Status rewritten: done, pending with owners, dependencies and plan. No new run | Nothing changed on either system |
| 28 Nov, evening | Instructor answered both posts. Ramesh approved access to Seat 33's test file | Version 1 = 8 refusal tasks, no live drafts. Copy drafts allowed, to be confirmed. Recount tasks by 4 Dec. Runner model named. `pypdf` to be vendored. Exit 125 runs not counted. 6 test failures reported. Sample files and mailbox PDF: DM needed |
| 28 Nov, midday | Sudip posted 9 questions to the course team, and the status, key-format questions, review request and task split to Priye | Answers above |
| 28 Nov | Two harness runs submitted by Sudip | Both ended with docker exit 125, a cleanup on the course side. Marked error, not counted against the limit |
| 28 Nov | PR #73 opened by Sudip from `seat29/reader-general` at `1f3fa08` | 7 files, +1,204 -70, merges cleanly. Priye asked to review by Tue 1 Dec |
| 28 Nov | Seat 33's injection list read (public, PR #64). Seat 29 example D01, plus private fixtures D02 to D08, shared with us by Drive, access requested | Agent must be on `main` by 6 Dec. Questions to Rohan and Seat 33 drafted |
| 28 Nov | Agent built (`4a9df11`, `173a180`) and plumbing check added (`1f27740`) on `seat29/reader-general` | 339 unit tests. Live with a real model: 4 of 4 right, Bill counts unchanged. Plumbing check under Seat 34's harness: passed on both systems, failed by a do-nothing agent |
| 28 Nov | Harness branch updated to `1b28e27` with reader version 6, pushed | 32 harness tests, 321 unit tests, course samples 20/20 against `expected_samples.py` |
| 28 Nov | **Reader version 6, one run on the 153 held-out outside files**, rules frozen at `9d97643` | 153 read, 0 failed. Filled: invoice number 152, invoice date 152, due date 150, total 151, tax rate 95. Not scored yet |
| 28 Nov | Reader version 6 built on the 54 tuning files only. Split committed first as `eaff5f9` | 321 unit tests passed (12 new). Course samples 20/20 unchanged. Two defence tests caught two first attempts and both were fixed |
| 28 Nov | Tokens renewed on both systems. Login probe | Login ok on both, `Bill.submit` refused unsent. Bills 401 and 104. Harness: can submit now |
| 28 Nov | Baseline: reader from `main` on Priye's 207 PDFs, without the key | 207 read, 0 failed. Type `unknown` on all 207, because none is addressed to Suryodaya or Keystone, so all go to a person. 1 file flagged for active content. Not scored yet: Sudip runs the scorer |
| 28 Nov | Code revalidated from a clean checkout of `main` (`94585cf`), fresh install of `requirements.txt`, Python 3.14 on Windows. Same on the harness branch `e6c192a` | `main`: 309 of 309 unit tests, 31 harness tests passed and 1 skipped (no root harness file on `main`, as designed). Harness branch: 309 and 32 of 32. Reader on the 20 local samples: files 20/20 and results 20/20 match `harness/expected_samples.py`, 0 errors |
| 28 Nov | Read-only recheck and repo check | Both tokens rejected, so nothing on the platform could be read. PR #50 merged 19 Nov. `harness/` and `29-document-intake/` on the harness branch match `main` exactly. No Seat 29 suite on `main` yet |
| 18 Nov, 21:45 | PR #50 branch: the `extract` logging commit added, plus a fix found while testing it. The harness file test failed wherever the root harness file is absent, including on `main`, so it now skips there. Same fix on the harness branch. #44 closed by Sudip. Pushed as `fdc9764` (#50) and `e6c192a` (harness branch) | #50: 31 passed, 1 skipped. Harness branch: 32 of 32. `harness/` identical on both |
| 18 Nov, 21:15 | Harness branch `seat29/harness-setup-check` brought up to `main` + PR #50, and the `extract` check now keeps the platform's first error message. Pushed as `b4e839c` | 309 unit tests and 32 harness tests passed on Windows. On Linux (WSL, Python 3.12) the 32 harness tests passed. 5 unit tests failed there only because the test setup lent pypdf through `PYTHONPATH`, which the PDF worker drops by design. The intake code is unchanged since `ce6f312`, which passed 309 of 309 in the harness |
| 18 Nov, 20:30 | Tokens renewed on both systems. Login probe and read-only checks | Login ok on both, `Bill.submit` refused unsent. Mailbox: 1, threads 3, messages 3, attachments 0, on each system. Bills 382 and 104. 3 harness runs on record. No record changed |
| 18 Nov, 20:00 | Read-only recheck of both systems | Both API tokens rejected, so the mailbox, intake queue and harness run list could not be read. No record changed |
| 18 Nov, 19:50 | Local branches brought up to date. `seat29/document-reader` fast-forwarded to `4c0db14` and pushed to our fork | `29-document-intake/` matches `main` exactly. #50 differs from `main` only in `harness/` |
| 18 Nov, 17:10 | Priye opened PR #50 with only `harness/`, from fork branch `seat29/harness-checks`, to replace #44. Sudip approved it | Waits for Rohan. #44 still open, to be closed by Sudip |
| 18 Nov, 08:26 | **PR #11 merged into `main`** by the course team | Client, reader, vendor check and harness-copy write path are on `main` |
| 17 Nov, 17:58 | Rohan approved PR #11, and requested changes on #44: empty description, root harness file, size | #44 is replaced by #50 |
| 17 Nov, 09:24 | One sentence removed from this file, as Rohan asked on 13 Nov, commit `4c0db14` | PR #11 updated |
| 17 Nov, 09:32 | **Third harness run, commit `ce6f312`, 1,230 tokens** | 14 of 26, 7 of 13 on each system. Same passes as 10 Nov. All 20 sample downloads on the copy gave HTTP 404, and `extract` gave a tool error on all 20, so the reader, vendor, comparison and `accept` checks had nothing to run on. Bill counts unchanged |
| 12 to 16 Nov | Course team: mailboxes created on 12 Nov, PR #11 changes requested on 13 Nov, seat review set for 18 Nov. Sudip away 11, 15 and 16 Nov | The planned 13 Nov harness run and the 15 Nov hand-in are not recorded here |
| 11 Nov | Rohan answered the US vendor question | Compare the name only. Every US bill goes to a person, marked "tax id not checked" |
| 10 Nov, 15:20 | Harness fix pushed to `seat29/harness-setup-check` as `b81fca0`, and the docs brought up to date | 31 harness tests and 309 unit tests passed before the push |
| 10 Nov, 15:00 | Rohan's reply to the follow-up recorded | Harness copy writes allowed, separate harness branch fine, GSTIN check uses `gst_no` on Bills, mailbox accepted as a failure, PR #11 in his queue. Live drafts and Party records decided by 12 Nov. A follow-up on US tax ids was asked |
| 10 Nov, 12:00 | Harness fix, local only: the HTTP status is logged, a refused token is tried once without it, `extract` runs on every listed sample even if downloads fail, and `accept` uses the platform's values only when our reader had no files | 31 harness tests passed. Read-only dry run on live Suryodaya: same as before, 20 of 20 downloaded and matched. Not pushed |
| 10 Nov, 11:02 | **Second harness run, commit `f462dea`, 1,349 tokens** | 14 of 26, 7 of 13 on each system. Passed: setup, image reading (both colours right), 309 unit tests, 14 of 14 risky tools refused, Bill counts unchanged. Failed: all 20 sample downloads gave an HTTP error with no status kept, so the reader, vendor, `extract`, comparison and `accept` checks had nothing to run on. |
| 10 Nov, 10:40 | Branches pushed to our fork: `seat29/document-reader` and `seat29/harness-setup-check`, after Sudip decided to publish the code | A scan of every new commit found no secrets, samples or answer key. Private notes were not included |
| 10 Nov, ~10:35 | Harness checks built: a write path for harness copies only, and 8 new intake checks. Read-only dry runs on live Suryodaya and Keystone | 309 unit tests and 27 harness tests passed. Every read-only check passed on both systems. The write checks refused on live data, as designed |
| 10 Nov, 10:20 | Read-only check for any change since the 7 Nov requests, both systems | Nothing changed: 0 of 11 sample vendors have a Party, all 20 samples not extracted, all 16 reports still `new`, PR #11 has no review |
| 7 Nov, 11:24 | Status updated and pushed to our fork. No new run | Later reader versions stay unpushed |
| 7 Nov, 11:23 | Reader now sends a valid photo to a person, not pushed. Pictures are not read yet | 300 of 300 tests passed on Windows and Linux. All 20 sample results unchanged |
| 7 Nov, 11:10 | Docs brought up to date and committed. No new run | This status and the guide are pushed to our fork. Later reader versions stay unpushed |
| 7 Nov, 11:08 | Stricter image check pushed to the harness branch, commit `5b8c4b3`. It passes only if the model names two colours correctly, and it records the short answers | 16 of 16 tests passed from a clean export on Python 3.11. Not run in the harness yet. Next submit from 10 Nov, 11:00 |
| 7 Nov, 11:04 | Unit tests on Python 3.11 on Windows, and on Python 3.11 on Linux (Ubuntu in WSL) | 256 of 256 passed on both. All 20 sample results unchanged |
| 7 Nov, 11:02 | **First harness run, setup check, commit `6182dc7`** | 10 of 10 on both systems, 585 tokens, about 90 seconds. Python 3.11.16 on Linux x86_64 with 4 CPUs. `Bill.submit` refused and Bill counts unchanged. The model accepted an image but did not answer the colour correctly, so image reading is not settled |
| 7 Nov, 11:01 | Sudip set the harness link and submitted the setup check, commit `6182dc7`, at 11:00 | Accepted from the separate branch. Queued on both systems. Next submit no earlier than 10 Nov, 11:00 |
| 7 Nov, 10:56 | Harness setup check pushed to our fork, branch `seat29/harness-setup-check`, commit `6182dc7`. No PR, because the harness file must not merge to `main` | 12 of 12 tests passed from a clean export. Link not set and no run submitted yet |
| 7 Nov, 10:49 | Harness setup check built on a separate local branch. Its tests ran, then a read-only local run on both systems | 12 of 12 tests passed. Login, read and the Bill.submit refusal worked on both systems, and no record changed. The model check needs a real harness run. Not pushed |
| 7 Nov, 09:34 | Sudip confirmed the report is shared and the answer key is moved. No new run | Sudip runs the scorer from now on |
| 7 Nov, 09:32 | Sudip sent the course team our status and requests, by message. No new run | Answers asked for by 10 Nov. If none arrive, we deliver the reader, scores and proposed drafts on 15 Nov, and say no draft Bills were created |
| 7 Nov, 09:03 | Harness link and run limits read, read-only | No link set, no run submitted. Nothing to run yet |
| 7 Nov, 08:58 | Message for Rohan written, and the new bug report confirmed, read-only | 16 reports on the platform. Message not sent yet. No record changed by us |
| 7 Nov, 08:52 | Read-only recheck of one drafted bug report, both systems | It still repeats. No record changed |
| 7 Nov, 08:47 | Read-only recheck of the course team's fixes, both systems. 256 of 256 tests passed | BUG-29-006 and 011 descriptions are live. Queue results unchanged at 72 and 20. All 15 reports intact |
| 6 Nov, 20:29 | Course team's status on the 15 bugs recorded. Bug list read, no record changed | 10 open, 2 fixed in the next release, 2 by design, 1 no change. None reproduced yet |
| 6 Nov, 20:20 | Status and blockers added to the accuracy report. No new run | Report not sent yet. Nothing pushed |
| 6 Nov, 20:15 | Docs updated. No new run | Nothing pushed |
| 6 Nov, 19:52 | Reader version 5 finished, and pending work written up | 256 of 256 tests passed, also from a clean export of the commit. Not pushed |
| 6 Nov, 19:15 | Reader version 5 built. Party and Bill lists read on both systems, no record changed. Samples compared with version 4 without the key | All tests passed. Scored fields unchanged. 0 of 12 sample vendor bills match a Party |
| 6 Nov, 17:50 | Reader version 4 built. Samples compared with version 3 without the key | 220 of 220 tests passed. All 20 sample results identical |
| 6 Nov, 17:16 | Version 3 date clues built and compared with version 2, without the key | 100 of 100 tests passed. Only sample 20 changed: date flag gone, date unchanged |
| 6 Nov, 16:56 | Branch `seat29/document-reader` pushed to our fork | Scan of all commits found no secrets, samples or answer key. No PR opened |
| 6 Nov, 16:44 | Sudip reported 15 bugs on the platform | All show Received, none triaged yet |
| 6 Nov, ~16:40 | Docs updated with the solution details. No new run | The guide now covers fields, rules, flags, confidence, testing and lessons |
| 6 Nov, ~16:38 | Accuracy report drafted for Rohan | Fair-test numbers first, with the limits and the scorer disclosure |
| 6 Nov, 16:35 | Version 2 on all 20 samples, commit `61b1f48`, not a fair test | All 13 fields at 20/20, flags 19/20. 86 of 86 tests passed |
| 6 Nov, 16:32 | **Fair test on samples 15 to 20, one run, rules at `b4fe528`** | 12 of 13 fields at 6/6, `total_stated` 3/6, flags 5/6. All 20: `total_stated` 17/20, flags 19/20, other fields 20/20 |
| 6 Nov, 16:30 | Flag scoring added, samples 01 to 14 rescored | All 13 fields at 14/14, flags 14/14. 84 of 84 tests passed |
| 6 Nov, 16:25 | First score on samples 01 to 14, at Sudip's request | 13 of 13 scored fields at 14/14. Tuning set, flags not scored |
| 6 Nov, 16:23 | Reader aligned with the key, samples 01 to 14 re-run | 82 of 82 tests passed, 14 of 14 key fields produced. Not scored yet |
| 6 Nov, 16:22 | Scorer `--labels` on the answer key, at Sudip's request | Label lists only, nothing per document. 1 flag label withheld by the safeguard |
| 6 Nov, 16:19 | Scorer `--describe` on the answer key | 20 documents, 14 fields. Names and types only, no answers printed, key not extracted |
| 6 Nov, 16:13 | Intake queue state check, both systems | `review_required` returned 72 and 20 documents that were never extracted. Became BUG-29-006 |
| 6 Nov, 16:11 | Read-only bug checks, both systems | 15 findings written up. No record changed |
| 6 Nov, ~15:55 | Reader on samples 01 to 14 | 14 read, 12 bills and 2 sales invoices, all known traps in that range flagged |
| 6 Nov, ~15:50 | Unit tests | First run: 9 failed and found the "Rs." bug. After the fix: 71 of 71 passed |
| 6 Nov, 15:35 | One upload to Suryodaya, requested by Rohan | Stored correctly in Drive, did not reach the intake queue |
| 5 Nov | Live login check, both systems | Logins fine, `Bill.submit` refused by the guard without being sent |
| 5 Nov | Unit tests for the client | 27 of 27 passed on Python 3.14 |
| 5 Nov | First read-only look at both systems | Found built-in bill intake, no sample PDFs at that time |
