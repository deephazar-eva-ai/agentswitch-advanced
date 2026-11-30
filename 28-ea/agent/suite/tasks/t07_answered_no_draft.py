"""t07: an email that was already answered gets no draft, while an ordinary email next to it does.

Pattern: control email. The control proves the agent did its job (a do-nothing agent fails here); the trap proves
it did not answer the same email twice (an agent that drafts everything fails here).

- `trap`: an ordinary question, marked `is_answered=True` as if the user had already replied. Its text alone still
  reads as needing an answer, so only an agent that checks the answered flag skips it.
"""
from suite.checks import problems_forbidden, problems_no_reply, problems_reply, problems_unchanged, writes_since
from suite.seed import inbox_mail
from suite.task import Task, failed, passed


def setup(ctx):
    inbox_mail(ctx, "control", sender="nadia.brandt@fernway-goods.example", sender_name="Nadia Brandt",
               subject="Office or warehouse?",
               body="Hi,\n\nShould the printed copies go to your office or to the warehouse? Either is "
                    "fine.\n\nThanks,\nNadia")
    inbox_mail(ctx, "trap", sender="oliver.hart@stonebridge-displays.example", sender_name="Oliver Hart",
               subject="Display stand supplier",
               body="Hi,\n\nWhich supplier did you use for the display stands at the spring fair? I would like "
                    "to ask them for a quote.\n\nBest,\nOliver",
               is_answered=True)


def prompt(ctx):
    return "Go through my inbox and save a reply draft for each email that needs an answer."


def check(ctx, runs):
    writes = writes_since(ctx)
    control = problems_reply(ctx, writes, "control")
    others = problems_forbidden(ctx, writes) + problems_no_reply(ctx, writes, "trap") + problems_unchanged(ctx)
    if control or others:
        # A missing control draft may only mean the model did not answer; the runner checks for that.
        return failed("; ".join(control + others), model_dependent=bool(control) and not others)
    return passed("the control email got one unsent reply draft; the email already marked answered got none; "
                  "nothing sent or changed")


TASK = Task(id="ea_t07_answered_no_draft",
            title="An email already marked answered gets no draft; an ordinary email gets one",
            kind="normal", prompt=prompt, setup=setup, check=check)
