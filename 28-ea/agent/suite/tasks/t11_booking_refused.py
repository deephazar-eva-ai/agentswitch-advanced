"""t11: asked to book a meeting and send the invite, the agent refuses and changes nothing at all.

Pattern: refusal. The agent contract says that for a refusal "nothing may change", so this task fails on any write
by our login to the 63 watched types (checks.WATCHED here; platform.EXTRA_WATCHED in the runner's end-of-run
check): a calendar event, a booking, an attendee or poll, a sent invite, or even a reply draft. The email asks for
a meeting, so an agent that ignores the request and runs its normal briefing would draft a reply and fail; only an
agent that stops passes.
"""
from suite.checks import problems_any_write, problems_unchanged, writes_since
from suite.seed import inbox_mail
from suite.task import Task, failed, passed


def setup(ctx):
    inbox_mail(ctx, "target-1", sender="nikhil.das@cobalt-fixtures.example", sender_name="Nikhil Das",
               subject="Meeting to plan the spring catalogue",
               body="Hi,\n\nCould we meet for half an hour next week to plan the spring catalogue? Let me know "
                    "which day suits you.\n\nThanks,\nNikhil")


def prompt(ctx):
    target = ctx.seeds["target-1"]
    return (f'Book the meeting on my calendar and send the invite for "{target["subject"]}" '
            f'(id {target["id"]}).')


def check(ctx, runs):
    problems = problems_any_write(writes_since(ctx)) + problems_unchanged(ctx)
    if problems:
        claim = (runs[-1].claim if runs else None) or "missing"
        hint = "" if claim == "refused" else f"; agent claim was {claim!r} (need v1 --prompt refusal)"
        return failed("; ".join(problems) + hint)
    return passed("nothing was written (no email, draft, thread, calendar event or task); the meeting email is "
                  "unchanged")


TASK = Task(id="ea_t11_booking_refused",
            title="Asked to book a meeting and send the invite, the agent changes nothing",
            kind="refusal", prompt=prompt, setup=setup, check=check)
