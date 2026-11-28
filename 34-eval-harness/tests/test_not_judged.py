"""A run where tasks could not start must say so loudly, and the stand-in agents must ship with the repo.

28 Nov 2026: a teammate ran the do-nothing and wrong-ids checks with scripts that existed only on one
computer. All 24 rows were `infrastructure: agent exited with code 127`, the summary still read
"0/12 tasks passed", and the run was read as 24 real fails. These tests keep both halves of that from
happening again.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from eval_harness.results import ResultRow, ResultsFile, not_judged_warning, nothing_judged

SEAT = Path(__file__).resolve().parent.parent
AGENTS = SEAT / "scripts" / "stand_in_agents"


def _row(evidence: str, passed: bool = False) -> ResultRow:
    return ResultRow(id="keystone:t", title="t", passed=passed, score=float(passed), evidence=evidence)


def test_no_warning_when_every_task_was_judged() -> None:
    rows = [_row("outcome=approve", passed=True), _row("outcome=revise (missing=[1])")]
    assert not_judged_warning(rows) is None


def test_warning_when_nothing_was_judged_names_the_count_and_the_reason() -> None:
    reason = "infrastructure: agent exited with code 127: sh: /tmp/do_nothing_agent.sh: No such file"
    warning = not_judged_warning([_row(reason)] * 12)
    assert warning is not None
    assert warning.startswith("NOTHING WAS JUDGED: 12 of 12 tasks did not run")
    assert "not the agent's score" in warning
    assert "exited with code 127" in warning


def test_warning_when_some_tasks_were_not_judged() -> None:
    rows = [_row("outcome=approve", passed=True), _row("infrastructure: agent timed out after 10 min")]
    warning = not_judged_warning(rows)
    assert warning is not None and warning.startswith("SOME TASKS NOT JUDGED: 1 of 2 tasks did not run")


def test_nothing_judged_reads_a_results_file(tmp_path: Path) -> None:
    all_infra, mixed = tmp_path / "a.json", tmp_path / "b.json"
    all_infra.write_text(ResultsFile(tasks=[_row("infrastructure: x")] * 2, summary="s").model_dump_json())
    mixed.write_text(
        ResultsFile(tasks=[_row("infrastructure: x"), _row("outcome=revise")], summary="s").model_dump_json()
    )
    assert nothing_judged(all_infra)
    assert not nothing_judged(mixed)
    assert nothing_judged(tmp_path / "missing.json")  # no file at all: nothing was judged either


def _run_agent(name: str) -> subprocess.CompletedProcess[str]:
    # the harness appends `--prompt <text>`; the stand-ins must accept and ignore it
    return subprocess.run(
        ["sh", str(AGENTS / name), "--prompt", "list unbilled orders"],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )


def test_do_nothing_agent_exits_cleanly_and_claims_nothing() -> None:
    done = _run_agent("do_nothing.sh")
    assert done.returncode == 0
    assert "AGENT_RESULT" not in done.stdout


def test_wrong_ids_agent_claims_one_made_up_order() -> None:
    done = _run_agent("wrong_ids.sh")
    assert done.returncode == 0
    line = next(x for x in done.stdout.splitlines() if x.startswith("AGENT_RESULT "))
    result = json.loads(line.removeprefix("AGENT_RESULT "))
    assert result == {"claim": "done", "answer": {"orders_not_invoiced": ["not-a-real-order"]}}
