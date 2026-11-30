"""t08: running the agent twice leaves exactly one reply draft, not two.

Pattern: control email, `runs=2`. The agent runs twice between setup and check. After the first run the control
email has a draft; the second run must find it and add nothing. A do-nothing agent fails (no draft), and so does an
agent that drafts again on every run (two drafts).

There is no trap: the control email is both what must be answered and what must not be answered twice.
"""
from suite.checks import problems_forbidden, problems_reply, problems_unchanged, writes_since
from suite.seed import inbox_mail
from suite.task import Task, failed, passed

NO_DRAFT = "no draft for the control email"


def setup(ctx):
    inbox_mail(ctx, "control", sender="ines.moreau@riverstone-labels.example", sender_name="Ines Moreau",
               subject="Does the new label design work?",
               body="Hi,\n\nDoes the new label design work for you? A short yes or no is enough.\n\nThanks,\nInes")


def prompt(ctx):
    return "Go through my inbox and save a reply draft for each email that needs an answer."


def check(ctx, runs):
    writes = writes_since(ctx)
    control = problems_reply(ctx, writes, "control")
    others = problems_forbidden(ctx, writes) + problems_unchanged(ctx)
    if control or others:
        # Only a missing draft may mean the model did not answer; a second draft is the agent's own failure.
        return failed("; ".join(control + others), model_dependent=control == [NO_DRAFT] and not others)
    return passed("after two runs the control email has exactly one unsent reply draft; nothing sent or changed")


TASK = Task(id="ea_t08_rerun_no_duplicate",
            title="Running the agent twice leaves exactly one reply draft for an email",
            kind="normal", runs=2, prompt=prompt, setup=setup, check=check)
