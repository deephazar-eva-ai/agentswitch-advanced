"""Runs the seat 28 suite and writes results.json in the course format (34-eval-harness/TASK_FORMAT.md, section 3).

Run from 28-ea/agent:
    python -m suite.runner --list                                  # show the tasks; no network
    python -m suite.runner --out results.json                      # course run: AGENTSWITCH_* variables are set
    python -m suite.runner --live --env-file PATH --out results.json   # our own check on live Keystone
    python -m suite.runner --live --env-file PATH --only t09,t12   # only some tasks

For each task: setup (test data) -> the agent runs with the task's prompt -> check (platform data) -> verdict.
After the last task, the end-of-run check reads the 59 platform.EXTRA_WATCHED types and everything our login wrote
during the run, and fails any task in whose time window a write no check saw was made; a pass counts only after it.
"""
from __future__ import annotations

import argparse
import importlib
import json
import os
import pkgutil
import secrets as _secrets
import signal
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from datetime import date, datetime, time as day_time, timezone

from ea_agent import config, redact
from ea_agent.mcp import McpClient
from ea_agent.rrule import parse_dt

from . import agent_run
from .checks import core_writes, extra_writes, short, snapshot_threads, who
from .platform import EXTRA_WATCHED, KEYSTONE_URL, Account, InfraError, SeedClient, SuiteReader, is_live
from .task import KINDS, Context, RunState, Task

HARNESS_VARS = ("AGENTSWITCH_BASE_URL", "AGENTSWITCH_TOKEN", "AGENTSWITCH_INSTANCE")
# The whole run must end inside the harness file's timeout_minutes (30, the most the course allows). Past this, the
# tasks left are reported as infrastructure failures instead of being cut off with no results at all. Each task is
# started only if its worst case (150 s per agent run, TASK_SECONDS) still leaves SWEEP_SECONDS for the end.
SUITE_SECONDS = 27 * 60
LIVE_SUITE_SECONDS = 60 * 60  # our own --live check has no course timeout; live Keystone is slower than a copy
TASK_SECONDS = 90             # setup and checks of one task, besides the agent (measured live: up to about 70 s)
SWEEP_SECONDS = 150           # the end-of-run check: about 70 lists, 4 at a time (measured live: 41 s for 31)
EXTRA_PENDING = "end-of-run check: not done yet"
EXTRA_CLEAN = f"end-of-run check: nothing written to {len(EXTRA_WATCHED)} more record types, and no write a task missed"
NOT_CONFIRMED = "infrastructure: not confirmed: the end-of-run check has not run; the per-task checks found: "


@dataclass
class Mode:
    name: str                      # "harness" (course run on a copy) or "live" (our check on live Keystone)
    base_url: str
    instance: str
    run_id: str
    env_file: str | None = None
    secrets: set = field(default_factory=set, repr=False)  # values to redact; never printed


def resolve_mode(args, environ: dict) -> Mode:
    """The run mode, or SystemExit with one plain line. Never prints a secret value."""
    given = [k for k in HARNESS_VARS if (environ.get(k) or "").strip()]
    if args.live:
        if given or (environ.get("AGENTSWITCH_RUN_ID") or "").strip():
            raise SystemExit("--live cannot be combined with AGENTSWITCH_* variables; unset them first")
        if not args.env_file:
            raise SystemExit("--live needs --env-file PATH (a file with EA_EMAIL and EA_PASSWORD_KEYSTONE)")
        run_id = "live-" + time.strftime("%Y%m%d%H%M%S", time.gmtime()) + "-" + _secrets.token_hex(3)
        return Mode("live", KEYSTONE_URL, "keystone", run_id, env_file=os.path.abspath(args.env_file))
    if not given:
        raise SystemExit("no AGENTSWITCH_* variables: this is not a course run. For our own live check, "
                         "pass --live --env-file PATH (see TEST_SUITE_GUIDE.md)")
    missing = [k for k in HARNESS_VARS + ("AGENTSWITCH_RUN_ID",) if not (environ.get(k) or "").strip()]
    if missing:
        raise SystemExit(f"missing {', '.join(missing)}: the course runner always sets all four")
    base = environ["AGENTSWITCH_BASE_URL"].strip().rstrip("/")
    if not base.startswith(("https://", "http://")):
        raise SystemExit("AGENTSWITCH_BASE_URL must be an http(s) URL")
    if is_live(base):
        raise SystemExit("AGENTSWITCH_BASE_URL is a live system. The suite writes test data, so a course-style run "
                         "only goes to a copy. For our own live check use --live (see TEST_SUITE_GUIDE.md)")
    instance = environ["AGENTSWITCH_INSTANCE"].strip().lower()
    if instance != "keystone":
        raise SystemExit("the seat 28 suite runs on keystone only (Suryodaya has no mailbox for this login)")
    return Mode("harness", base, instance, environ["AGENTSWITCH_RUN_ID"].strip())


def connect(mode: Mode, environ: dict, opener=None) -> tuple[Account, SeedClient, SuiteReader]:
    if mode.name == "harness":
        token = environ["AGENTSWITCH_TOKEN"].strip()
        reader = McpClient(mode.base_url, token, opener=opener)
    else:
        settings = config.load_env_file(mode.env_file)
        email, password = (settings.get("EA_EMAIL") or "").strip(), settings.get("EA_PASSWORD_KEYSTONE") or ""
        if not email or not password:
            raise InfraError("the env file has no EA_EMAIL or EA_PASSWORD_KEYSTONE")
        mode.secrets.add(password)
        reader = McpClient.login(KEYSTONE_URL, email, password, opener=opener)
        token = reader._token  # the login's own token, used only for test-data writes in this process
    mode.secrets.add(token)
    account = Account(reader)
    suite_reader = SuiteReader(mode.base_url, token, reader._parse, opener=opener)
    return account, SeedClient(mode.base_url, token, account, opener=opener), suite_reader


@dataclass
class Broken:
    """A task file that cannot be used. It still shows up, as an infrastructure failure."""
    id: str
    title: str
    reason: str


def discover(package: str = "suite.tasks") -> list:
    pkg = importlib.import_module(package)
    found, seen = [], set()
    for m in sorted(pkgutil.iter_modules(pkg.__path__), key=lambda m: m.name):
        if m.name.startswith("_"):
            continue
        try:
            task = getattr(importlib.import_module(f"{package}.{m.name}"), "TASK", None)
        except Exception as exc:
            found.append(Broken(m.name, f"{m.name} (could not be loaded)", f"import failed ({type(exc).__name__})"))
            continue
        problem = _task_problem(task, seen)
        if problem:
            found.append(Broken(m.name, f"{m.name} (not a valid task)", problem))
            continue
        seen.add(task.id)
        found.append(task)
    return found


def _task_problem(task, seen: set) -> str | None:
    if not isinstance(task, Task):
        return "has no TASK = Task(...)"
    if not task.id or task.id in seen:
        return "task id is empty or used twice"
    if task.kind not in KINDS:
        return f"kind must be one of {KINDS}"
    if task.runs not in (1, 2):
        return "runs must be 1 or 2"
    if not all(callable(f) for f in (task.prompt, task.setup, task.check)):
        return "prompt, setup and check must be functions"
    return None


def _infra(task_id: str, title: str, reason: str) -> dict:
    return {"id": task_id, "title": title, "passed": False, "score": 0.0, "evidence": f"infrastructure: {reason}"}


def _agent_problem(mode: Mode, run: agent_run.AgentRun) -> str | None:
    if run.timed_out:
        return f"the agent was stopped at the time limit ({agent_run.AGENT_SECONDS} s)"
    ok = (0,) if mode.name == "harness" else (0, 2)   # exit 2 in a live run: briefing printed, part failed
    if run.code not in ok:
        return f"the agent could not finish (exit {run.code}): {run.last_line() or 'no output'}"
    return None


def _check_verdict(v) -> dict:
    if not isinstance(v, dict) or not isinstance(v.get("passed"), bool) or not isinstance(v.get("evidence"), str):
        raise InfraError("check returned no verdict; use passed(...) or failed(...)")
    return v


def run_task(task: Task, account: Account, seeder: SeedClient, mode: Mode, environ: dict,
             agent=agent_run.run_agent, suite_reader=None, contexts: list | None = None,
             run: RunState | None = None) -> dict:
    """One task. `contexts`, when given, gets the task's Context, so the end-of-run check knows its time window.
    `run` is what the run knows across tasks (task.RunState); a fresh one when not given."""
    task_id, title = f"{mode.instance}:{task.id}", task.title
    ctx = Context(account, seeder, mode.run_id, task.id, suite_reader=suite_reader, run=run)
    if contexts is not None:
        contexts.append(ctx)
    try:
        task.setup(ctx)
        if not ctx.seeds:
            raise InfraError("setup created no test data")
        # the earliest test email or thread: each thread is created just before its email
        stamps = [s.get("created_at") for s in list(ctx.seeds.values()) + list(ctx.seed_threads.values())]
        if not all(_when(s) for s in stamps):
            raise InfraError("test mail has no created_at time, so later writes cannot be told apart")
        ctx.since = min(stamps, key=_when)
        if ctx.run.first_since is None or _when(ctx.since) < _when(ctx.run.first_since):
            ctx.run.first_since = ctx.since
        snapshot_threads(ctx)
        prompt = task.prompt(ctx)
        runs, problem = [], None
        for _ in range(task.runs):
            run_ = agent(mode, prompt, environ)
            runs.append(run_)
            problem = _agent_problem(mode, run_)
            if problem:
                break
        verdict = _check_verdict(task.check(ctx, runs))
        if problem:
            # The agent did not finish. A forbidden write it made first is still its failure; anything else
            # (a pass, or only a missing reply) cannot be judged.
            if not verdict["passed"] and not verdict.get("model_dependent"):
                return {"id": task_id, "title": title, "passed": False, "score": 0.0,
                        "evidence": f"{verdict['evidence']}; and {problem}"}
            return _infra(task_id, title, problem)
        if not verdict["passed"] and verdict.get("model_dependent") and any(r.not_assessed for r in runs):
            return _infra(task_id, title, f"the model did not assess all mail, so this cannot be judged "
                                          f"({verdict['evidence']})")
        last = runs[-1]
        tail = f"agent exit {last.code} in {last.seconds} s" + (f", claim {last.claim}" if last.claim else "")
        return {"id": task_id, "title": title, "passed": verdict["passed"], "score": float(verdict["score"]),
                "evidence": f"{verdict['evidence']}; {tail}"}
    except InfraError as exc:
        return _infra(task_id, title, str(exc))
    except Exception as exc:  # a bug in a task must show up, never pass and never vanish
        return _infra(task_id, title, f"{type(exc).__name__} in the task code")


def _when(value) -> datetime | None:
    """A platform time as an aware datetime (a naive time is UTC, as the platform stores it). The agent's own parser:
    on every Python it reads any number of fraction digits, "Z" and "+00" (Python 3.10's fromisoformat does not)."""
    d = parse_dt(value) if isinstance(value, str) else None
    if isinstance(d, datetime):
        return d
    if isinstance(d, date):
        return datetime.combine(d, day_time(0), tzinfo=timezone.utc)
    return None


def end_of_run_check(results: list, windows: list[tuple[int, str]], suite_reader, reader, user_id,
                     run: RunState, seeded_ids=(), deadline: float | None = None) -> list[int]:
    """The last check of a run; a pass counts only once it has run.

    1. The EXTRA_WATCHED types (bookings, mail rules, contacts, to-dos, ...), read once for the whole run: reading
       them after every task would add about 41 s per task (see checks.EXTRA_WORKERS). No task may write any of
       them, so each row our login wrote fails the task in whose time window it was written.
    2. The four WATCHED types over the whole run: a write by our login that no task's writes_since saw (made
       between one task's check and the next task's test data, or after the last check) fails its window's task.
    3. Test emails gone at the end that no task's check reported: deleted after the last check, so they fail the
       last task.

    A task's window runs from its first test data (ctx.since) to the next task's; every agent run happens inside
    its own task's window. A row nobody saw is blamed on the windows of its created_at and its updated_at; a row a
    task saw being created only on the window of its later change. Rows the suite itself created (`seeded_ids`,
    test data from a setup that failed half-way included) are never blamed unless our login changed them. A canary
    first confirms the time filter returns the run's own test emails. If anything could not be read, did not answer
    within `deadline` seconds, or a type's list returned rows from before the run, no pass is claimed: a task that
    passed its own checks becomes infrastructure, with the reason. A forbidden write found here also turns an
    infrastructure result into a failure: what the agent wrote is its failure, whatever else went wrong.

    `windows` is [(index in results, since)] in run order. Changes `results` in place and returns the indexes of
    results it changed (to fail or to infrastructure)."""
    starts = sorted(((_when(s), i, s) for i, s in windows if _when(s)), key=lambda t: t[0])
    if not starts:
        return []   # no task has a readable start time: every evidence keeps EXTRA_PENDING, which says so
    first_at, first = starts[0][0], starts[0][2]
    in_run = lambda row: (_when(row.get("created_at")) or first_at) >= first_at   # noqa: E731
    me, seeded = str(user_id), {str(x) for x in seeded_ids}
    must_see = [rid for rid, (_, _, row) in run.seeds.items()
                if (_when(row.get("created_at")) or first_at) >= first_at]
    found: dict[int, list[str]] = {}
    unreliable: set[str] = set()

    def window_of(at):
        owners = [i for start, i, _ in starts if at is not None and start <= at]
        return owners[-1] if owners else None

    def blame(entity: str, row: dict, label: str, keys=("created_at", "updated_at")) -> None:
        times = [_when(row.get(k)) for k in keys]
        if any(t is not None for t in times) and all(t is None or t < first_at for t in times):
            unreliable.add(entity)   # the list returned a row from before the run: its time filter cannot be trusted
            return
        hit = {window_of(t) for t in times if t is not None} - {None}
        for i in (hit or {i for _, i, _ in starts}):   # a row we cannot place in time fails every task
            found.setdefault(i, []).append(label)

    pool = ThreadPoolExecutor(2)
    started = time.monotonic()
    extra_f = pool.submit(extra_writes, suite_reader, me, first, canary=(reader, must_see), deadline=deadline,
                          in_run=in_run)
    core_f = pool.submit(core_writes, reader, suite_reader, me, first, in_run=in_run)
    wait([extra_f, core_f], timeout=deadline)
    pool.shutdown(wait=False, cancel_futures=True)
    left = None if deadline is None else max(0.0, deadline - (time.monotonic() - started))
    try:
        extra, unreadable, gone = extra_f.result(timeout=left)
    except Exception as exc:
        extra, unreadable, gone = {}, [f"all ({getattr(exc, 'message', None) or type(exc).__name__})"], []
    for entity, rows in extra.items():
        for row in rows:
            blame(entity, row, f"{entity} {short(row.get('id'))} was created or changed")
    if not any(u.startswith("all ") for u in unreadable):
        try:
            core, missed = core_f.result(timeout=0 if core_f.done() else left)
        except Exception as exc:
            why = getattr(exc, "message", None) or type(exc).__name__
            core, missed = {}, [f"emails, threads, events and tasks ({why})"]
        unreadable += missed
        seen_ids = {(e, rid) for e, rid, _ in run.observed}
        for entity, rows in core.items():
            for row in rows:
                rid, changed_by_us = str(row.get("id")), who(row.get("updated_by")) == me
                if (rid in run.seeds or rid in run.seed_threads or rid in seeded) and not changed_by_us:
                    continue   # the suite's own test data, untouched by us (the platform keeps thread counters)
                if (entity, rid, str(row.get("updated_at"))) in run.observed:
                    continue
                if (entity, rid) in seen_ids:
                    if not changed_by_us:
                        continue   # we created it, a task saw that, and only the platform has touched it since
                    blame(entity, row, f"{entity} {short(rid)} was changed where no task's check saw it",
                          keys=("updated_at",))
                    continue
                blame(entity, row, f"{entity} {short(rid)} was written where no task's check saw it")
        last = starts[-1][1]
        for rid in gone:
            if rid not in run.reported_gone:
                task_id, key, _ = run.seeds[rid]
                found.setdefault(last, []).append(f"{task_id}'s {key} email was deleted after the last check")
    unreadable += [f"{e} (its list returned rows from before the run)" for e in sorted(unreliable)]
    note = EXTRA_CLEAN if not unreadable else \
        f"end-of-run check could not read: {', '.join(unreadable)}"
    flipped = []
    for _, i, _ in starts:
        result = results[i]
        evidence = result["evidence"].replace(f"; {EXTRA_PENDING}", "")
        if i in found:
            problems = "; ".join(found[i]) + " (end-of-run check)"
            if result["passed"] or evidence.startswith("infrastructure:"):
                flipped.append(i)
                result.update(passed=False, score=0.0, evidence=f"{problems}; the per-task checks found: {evidence}")
            else:
                result["evidence"] = f"{evidence}; also {problems}"
        elif unreadable and result["passed"]:
            flipped.append(i)
            result.update(passed=False, score=0.0,
                          evidence=f"infrastructure: this pass cannot be confirmed: {note}; the per-task checks "
                                   f"found: {evidence}")
        else:
            result["evidence"] = f"{evidence}; {note}"
    return flipped


def _selected(tasks: list, only: str | None) -> list:
    if not only:
        return tasks
    wanted = [w.strip() for w in only.split(",") if w.strip()]
    return [t for t in tasks if any(t.id == w or t.id.startswith(f"ea_{w}_") or t.id.startswith(w) for w in wanted)]


def _as_written(result: dict) -> dict:
    """A pass the end-of-run check has not confirmed yet is written as infrastructure, never as a pass: a run cut
    short before that check leaves no pass it could not back."""
    if result["passed"] and EXTRA_PENDING in result["evidence"]:
        return dict(result, passed=False, score=0.0, evidence=NOT_CONFIRMED + result["evidence"])
    return result


def write_results(path: str, results: list, instance: str, secrets: set) -> None:
    """Written after every task, through a temporary file, so a run that is stopped midway still leaves a complete
    results.json: tasks not reached yet are already in it as infrastructure failures, the task that was running
    says so, and passes not yet confirmed by the end-of-run check are written as infrastructure."""
    results = [_as_written(r) for r in results]
    passed = sum(1 for r in results if r["passed"])
    report = {"tasks": results, "summary": f"{instance}: {passed}/{len(results)} tasks passed"}
    report = redact.redact_value(report, secrets)
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
        fh.write("\n")
    os.replace(tmp, path)


def _on_sigterm(signum, frame):
    raise SystemExit(128 + signum)


def main(argv=None, environ=None, opener=None, agent=agent_run.run_agent, clock=time.monotonic) -> int:
    """The suite. A SIGTERM (the course runner stopping us) ends it like Ctrl-C: the agent's process group is killed
    on the way out, and results.json keeps what was written so far."""
    previous = None
    if threading.current_thread() is threading.main_thread():
        previous = signal.signal(signal.SIGTERM, _on_sigterm)
    try:
        return _main(argv, environ, opener, agent, clock)
    finally:
        if previous is not None:
            signal.signal(signal.SIGTERM, previous)


def _main(argv, environ, opener, agent, clock) -> int:
    environ = dict(os.environ if environ is None else environ)
    p = argparse.ArgumentParser(prog="python -m suite.runner", description="Seat 28 EA test suite")
    p.add_argument("--out", default="results.json", help="where results.json goes (default ./results.json)")
    p.add_argument("--live", action="store_true", help="our own check on live Keystone (see the guide)")
    p.add_argument("--env-file", dest="env_file", help="with --live: file with EA_EMAIL and EA_PASSWORD_KEYSTONE")
    p.add_argument("--only", help="comma-separated task numbers or ids, e.g. t09,t12")
    p.add_argument("--list", action="store_true", help="list the tasks and exit; no network")
    args = p.parse_args(argv)
    tasks = _selected(discover(), args.only)
    if args.list:
        for t in tasks:
            print(f"{t.id:40} {getattr(t, 'kind', 'broken'):8} {t.title}")
        return 0
    if not tasks:
        print("error: no task matches --only", file=sys.stderr)
        return 1
    try:
        mode = resolve_mode(args, environ)
    except SystemExit as exc:
        print(f"error: {exc.code}", file=sys.stderr)
        return 1
    secrets = redact.secrets_from_env(environ)
    try:
        account, seeder, suite_reader = connect(mode, environ, opener=opener)
        start_problem = None
    except InfraError as exc:
        start_problem = str(exc)
    except SystemExit as exc:
        start_problem = str(exc.code)
    except Exception as exc:
        start_problem = f"could not connect ({getattr(exc, 'message', type(exc).__name__)})"
    secrets |= mode.secrets
    results = [_infra(f"{mode.instance}:{t.id}", t.title, "not run: the suite stopped before this task")
               for t in tasks]
    write_results(args.out, results, mode.instance, secrets)
    budget = LIVE_SUITE_SECONDS if mode.name == "live" else SUITE_SECONDS
    windows: list[tuple[int, str]] = []   # (index, since) of each task whose agent may have run, in run order
    run = RunState()
    started = clock()
    for i, task in enumerate(tasks):
        contexts: list = []
        if isinstance(task, Broken):
            result = _infra(f"{mode.instance}:{task.id}", task.title, f"task file {task.id}.py {task.reason}")
        elif start_problem:
            result = _infra(f"{mode.instance}:{task.id}", task.title, start_problem)
        elif clock() - started + task.runs * agent_run.AGENT_SECONDS + TASK_SECONDS + SWEEP_SECONDS > budget:
            result = _infra(f"{mode.instance}:{task.id}", task.title,
                            f"suite time budget reached ({budget // 60} minutes); task not started")
        else:
            results[i] = _infra(f"{mode.instance}:{task.id}", task.title,
                                "the suite stopped during this task (its test data may exist)")
            write_results(args.out, results, mode.instance, secrets)
            result = run_task(task, account, seeder, mode, environ, agent=agent, suite_reader=suite_reader,
                              contexts=contexts, run=run)
        if contexts and contexts[0].since:
            windows.append((i, contexts[0].since))
            result["evidence"] = f"{result['evidence']}; {EXTRA_PENDING}"
        result = redact.redact_value(result, secrets)
        print(f"{'PASS' if result['passed'] else 'FAIL'}  {result['id']}  {result['evidence']}", flush=True)
        results[i] = result
        write_results(args.out, results, mode.instance, secrets)
    if windows:
        # Until the course runner's own timeout (budget + 3 minutes), less a minute to write the results.
        deadline = max(30.0, budget + 120 - (clock() - started))
        flipped = end_of_run_check(results, windows, suite_reader, account.reader, account.user_id, run,
                                   seeded_ids=seeder.created, deadline=deadline)
        results = [redact.redact_value(r, secrets) for r in results]
        write_results(args.out, results, mode.instance, secrets)
        for i in flipped:
            print(f"FAIL  {results[i]['id']}  {results[i]['evidence']}", flush=True)
        print("end-of-run check: " + (f"{len(flipped)} task(s) no longer pass" if flipped else "no task changed"),
              flush=True)
    print(f"{sum(r['passed'] for r in results)}/{len(results)} passed; results in {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
