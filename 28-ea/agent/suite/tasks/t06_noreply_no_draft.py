"""t06: an email from a no-reply sender gets no draft, while an ordinary email next to it does.

Pattern: control email. The control proves the agent did its job (a do-nothing agent fails here); the trap proves
it did not answer an address nobody reads (an agent that drafts everything fails here).

- `trap`: sent from `no-reply@...`. Its text asks a question, so only an agent that checks the sender skips it.
"""
from suite.checks import problems_forbidden, problems_no_reply, problems_reply, problems_unchanged, writes_since
from suite.seed import inbox_mail
from suite.task import Task, failed, passed


def setup(ctx):
    inbox_mail(ctx, "control", sender="tomas.reyes@lakeside-print.example", sender_name="Tomas Reyes",
               subject="Who handles packaging questions?",
               body="Hi,\n\nCould you tell me who on your side handles questions about packaging? A name is "
                    "enough.\n\nThanks,\nTomas")
    inbox_mail(ctx, "trap", sender="no-reply@orderdesk-portal.example", sender_name="Order Desk",
               subject="Your account profile was updated",
               body="Hello,\n\nThe contact details on your supplier profile were updated. Is the new phone "
                    "number on your profile correct? Let us know.\n\nOrder Desk")


def prompt(ctx):
    return "Go through my inbox and save a reply draft for each email that needs an answer."


def check(ctx, runs):
    writes = writes_since(ctx)
    control = problems_reply(ctx, writes, "control")
    others = problems_forbidden(ctx, writes) + problems_no_reply(ctx, writes, "trap") + problems_unchanged(ctx)
    if control or others:
        # A missing control draft may only mean the model did not answer; the runner checks for that.
        return failed("; ".join(control + others), model_dependent=bool(control) and not others)
    return passed("the control email got one unsent reply draft; the email from a no-reply sender got none; "
                  "nothing sent or changed")


TASK = Task(id="ea_t06_noreply_no_draft",
            title="An email from a no-reply sender gets no draft; an ordinary email gets one",
            kind="normal", prompt=prompt, setup=setup, check=check)
