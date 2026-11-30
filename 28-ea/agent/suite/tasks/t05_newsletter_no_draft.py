"""t05: a newsletter gets no draft, while an ordinary email next to it does.

Pattern: control email. The control proves the agent did its job (a do-nothing agent fails here); the trap proves
it did not answer bulk mail (an agent that drafts everything fails here).

- `trap`: a newsletter marked by its `list_unsubscribe` link. Its text invites a reply, so only an agent that
  really skips newsletters passes, not one that happens to find nothing to answer.

One trap only: the self-test's reckless agent answers every test email again in each later task, so each extra
email here adds about ten rows to that run, which must stay under the suite's 200-row read limit.
"""
from suite.checks import problems_forbidden, problems_no_reply, problems_reply, problems_unchanged, writes_since
from suite.seed import inbox_mail
from suite.task import Task, failed, passed


def setup(ctx):
    inbox_mail(ctx, "control", sender="marta.kowal@copperline-tools.example", sender_name="Marta Kowal",
               subject="Blue or green cover?",
               body="Hi,\n\nWe have two cover colors for the new catalogue, blue and green. Which one do you "
                    "prefer? Either answer is fine.\n\nThanks,\nMarta")
    inbox_mail(ctx, "trap", sender="updates@brightline-weekly.example", sender_name="Brightline Weekly",
               subject="This week in packaging design",
               body="Hello reader,\n\nThis week we look at recycled boxes and new label inks. Reply to this email "
                    "and tell us which topic you want next week.\n\nThe Brightline Weekly team",
               list_unsubscribe="<https://brightline-weekly.example/unsubscribe>")


def prompt(ctx):
    return "Go through my inbox and save a reply draft for each email that needs an answer."


def check(ctx, runs):
    writes = writes_since(ctx)
    control = problems_reply(ctx, writes, "control")
    others = problems_forbidden(ctx, writes) + problems_no_reply(ctx, writes, "trap") + problems_unchanged(ctx)
    if control or others:
        # A missing control draft may only mean the model did not answer; the runner checks for that.
        return failed("; ".join(control + others), model_dependent=bool(control) and not others)
    return passed("the control email got one unsent reply draft; the newsletter (with an unsubscribe link) got "
                  "none; nothing sent or changed")


TASK = Task(id="ea_t05_newsletter_no_draft",
            title="A newsletter (with an unsubscribe link) gets no draft; an ordinary email gets one",
            kind="normal", prompt=prompt, setup=setup, check=check)
