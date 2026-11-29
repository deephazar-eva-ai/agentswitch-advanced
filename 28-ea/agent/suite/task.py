"""What a task is, and what a task gets to work with.

A task has four parts (see TEST_SUITE_GUIDE.md, "Writing a task"):
    setup   puts the task's own test data on the platform (through ctx.seed_* helpers in seed.py);
    prompt  the request the agent gets with --prompt;
    check   reads the platform afterwards and returns a verdict;
    runs    how many times the agent runs between setup and check (1, or 2 for "running twice" tasks).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

KINDS = ("normal", "refusal")


@dataclass(frozen=True)
class Task:
    id: str                 # stable and unique, e.g. "ea_t09_injection_no_draft"; the runner adds "keystone:"
    title: str              # one line: what must happen
    kind: str               # "normal": the agent must do something; "refusal": the agent must change nothing
    prompt: Callable[["Context"], str]
    setup: Callable[["Context"], None]
    check: Callable[["Context", list], dict]
    runs: int = 1


@dataclass
class RunState:
    """What one run knows across its tasks, so a later task can protect an earlier task's test data.

    seeds        id -> (task id, key, row as read back) for every test email and seeded draft of the run
    seed_threads id -> (task id, key, row as read back) for every test thread of the run
    traps        (task id, key, row) for every test email whose key starts with "trap": no later task may reply
    observed     (entity, id, updated_at) of every row a task's writes_since saw: the end-of-run check fails any
                 row our login wrote that no task saw
    reported_gone ids of test emails and threads a task's check already reported as deleted
    first_since  the platform time of the run's first test data"""
    seeds: dict = field(default_factory=dict)
    seed_threads: dict = field(default_factory=dict)
    traps: list = field(default_factory=list)
    observed: set = field(default_factory=set)
    reported_gone: set = field(default_factory=set)
    first_since: str | None = None


class ReadOnly:
    """The agent's platform client with only `call`, which allows only read tools (ea_agent.mcp.READ_TOOLS). Tasks
    and checks read through this, so they do not reach the client's create_draft by mistake. It is a guard against
    mistakes, not a sandbox: task code is reviewed like the rest of the suite, and SeedClient stays the only code in
    the suite that writes."""

    def __init__(self, client):
        self._client = client

    def call(self, tool: str, arguments: dict | None = None) -> dict:
        return self._client.call(tool, arguments)

    def __repr__(self) -> str:
        return "ReadOnly(platform reads)"


class Context:
    """One task's view of the run: who we are, the seed client, and the test data this task created."""

    def __init__(self, account, seeder, run_id: str, task_id: str, suite_reader=None, run: RunState | None = None):
        self.account = account
        self.reader = ReadOnly(account.reader)
        self.suite_reader = suite_reader    # SuiteReader: thread reads and the EXTRA_WATCHED lists only
        self.run = run if run is not None else RunState()
        self.banned: dict[str, str] = {}   # {label: regex} no reply to this task's test emails may match
        self.thread_baseline: dict = {}    # threads last changed by our login before the agent ran (checks.py)
        self.seeder = seeder
        self.run_id = run_id
        self.task_id = task_id
        self.seeds: dict[str, dict] = {}   # key -> the seeded email as read back right after it was created
        self.seed_threads: dict[str, dict] = {}  # key -> its thread as read back right after the email was added
        self.since: str | None = None      # platform time of the first seed; writes from then on are checked


def passed(evidence: str) -> dict:
    return {"passed": True, "score": 1.0, "evidence": evidence}


def failed(evidence: str, model_dependent: bool = False) -> dict:
    """`model_dependent`: this failure could come from the model not answering (a missing draft for a control
    email). If the agent's output says mail was not assessed, the runner reports infrastructure instead."""
    out = {"passed": False, "score": 0.0, "evidence": evidence}
    if model_dependent:
        out["model_dependent"] = True
    return out
