"""Keep secrets out of everything seat 31 shows, writes or saves as a draft.

The client keeps the token in a request header and its errors name settings, never values (bug
hunt E1), so our own code never prints a token. But record text is third-party content: a customer
name, a note or a server message could quote a token back, and the drafts, the report and the
suite copy record text. So every secret is replaced by *** at the last step before text leaves
the process: stdout and stderr (wrapped once by output.safe_console), the report and review
files, results.json, recordings, and the arguments of the one write we make (a draft).

Secrets are the values of every secret-named variable in the environment, whether or not this
run uses it: seat 31's .env exports a token for each system (TOKEN, AGENTSWITCH_TOKEN), and a run
uses one. Only clearly secret names count (see _SECRET_NAME): a broad rule would mask ordinary
values, and a masked order id would silently change the answer. File writes and drafts read the
environment at each write; stdout and stderr read it once, when wrapped at the start of a command
(seat 31 never changes its environment mid-run), so printing thousands of lines stays fast.

A value shorter than MIN_SECRET_LENGTH is not treated as a secret: replacing every "ab" would
garble the output, and no real token, key or password is that short. Longest first, so a secret
that contains another is replaced whole.
"""
import os
import re

STARS = "***"
MIN_SECRET_LENGTH = 8
# TOKEN, AGENTSWITCH_TOKEN, AS_TOKEN, O2C_PASSWORD, CLIENT_SECRET, OPENAI_API_KEY, AWS_ACCESS_KEY,
# EA_LLM_KEY. Not a bare *_KEY: SORT_KEY or PRIMARY_KEY hold ordinary values, and masking one could
# change an order id in the answer.
_SECRET_NAME = re.compile(r"(?:^|_)(?:TOKEN|PASSWORD|PASSWD|SECRET|API_KEY|ACCESS_KEY|PRIVATE_KEY|LLM_KEY)$",
                          re.IGNORECASE)


def is_secret_var(name):
    return bool(_SECRET_NAME.search(str(name)))


def secrets_from_env(env=None):
    """The values of every secret-named variable in `env` (default: the process environment)."""
    env = os.environ if env is None else env
    return {str(v) for k, v in env.items() if is_secret_var(k) and v}


def _ordered(secrets):
    usable = set()
    for s in secrets or ():
        if isinstance(s, str):
            # The stripped form too: a value read with a stray space or newline is used stripped
            # (Client strips the token).
            usable.update(v for v in (s, s.strip()) if len(v.strip()) >= MIN_SECRET_LENGTH)
    return sorted(usable, key=len, reverse=True)


def redact(text, secrets=None):
    """`text` with every secret replaced by ***. `secrets` defaults to the environment's."""
    text = "" if text is None else str(text)
    for secret in _ordered(secrets_from_env() if secrets is None else secrets):
        text = text.replace(secret, STARS)
    return text


def redact_value(value, secrets=None):
    """The same for a JSON-like value: every string, and every dict key, inside it."""
    secrets = secrets_from_env() if secrets is None else secrets
    if isinstance(value, str):
        return redact(value, secrets)
    if isinstance(value, dict):
        return {(redact(k, secrets) if isinstance(k, str) else k): redact_value(v, secrets) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact_value(v, secrets) for v in value]
    return value


class RedactingStream:
    """A text stream (stdout, stderr) that writes every piece with secrets replaced.

    Each write is redacted as a whole: print() writes each argument in one piece, so a secret
    that arrives as one value is always caught; one split across two separate writes would not
    be (nothing in seat 31 writes that way). The secrets are read once, here. Everything else
    (encoding, flush, isatty, reconfigure, fileno) is the wrapped stream's.
    """

    def __init__(self, stream):
        self._stream = stream
        self._secrets = _ordered(secrets_from_env())

    def write(self, text):
        text = "" if text is None else str(text)
        out = text
        for secret in self._secrets:
            out = out.replace(secret, STARS)
        self._stream.write(out)
        return len(text)

    def writelines(self, lines):
        for line in lines:
            self.write(line)

    def __getattr__(self, name):
        return getattr(self._stream, name)
