"""Read-only MCP client for AgentSwitch.

Only tools on the read allowlist can be called. Anything else raises
WriteBlocked before a request is sent, so the report can never change a record.
"""
import copy
import hashlib
import http.client
import json
import os
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

from . import debug
from .redact import redact_value
from .values import display_text, reject_json_constant

READ_SUFFIXES = (".list", ".get")
READ_TOOLS = {"tools.list", "tools.search", "tools.describe", "endpoint.make.thread"}
# The platform's maximum (19 Nov: limit 1000 accepted, 1001 refused). Bigger pages mean fewer
# multi-page reads, which are the only reads that can see the data change half-way (D5).
PAGE_SIZE = 1000
# A broken endpoint must not keep the report fetching indefinitely.
MAX_PAGES = 1000
# Bug hunt D1 (19 Nov): a read is retried after a transient failure, with backoff. Writes are
# never retried (a retried draft create could save the same draft twice).
RETRY_STATUS = {429, 500, 502, 503, 504}
RETRY_DELAYS = (1, 2, 4)        # seconds before the 2nd, 3rd and 4th try
RETRY_AFTER_MAX = 30            # cap on a server's Retry-After
RETRY_BUDGET = 90               # stop retrying once a request has taken this long in total
SLOW_REQUEST = 10               # --debug names a request that took longer than this (seconds)


class WriteBlocked(Exception):
    pass


class McpError(Exception):
    pass


class PaginationError(McpError):
    """A list response cannot establish complete, consistent coverage."""



class UnstablePaginationError(PaginationError):
    """A changing source may succeed after a bounded full restart."""


class ReplayGap(McpError):
    """A replay asked for a request the recording doesn't have: the replayed run differs from the
    recorded one. Never swallowed as "unknown" (review of #63): it means the replay can't be trusted."""


class PlatformUnavailable(McpError):
    """The platform could not be reached or kept failing after the bounded retries."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Bug hunt BH-03 from seat 30 (24 Nov): urllib follows a 301/302/303 and copies the
    Authorization header to the new address, whatever host it names. Redirects are never
    followed; urllib then raises HTTPError with the redirect's code, and _rpc reports it."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)
REDIRECT_STATUS = {301, 302, 303, 307, 308}


def new_stats():
    return {"requests": 0, "retries": 0, "waited": 0.0, "seconds": 0.0, "by_tool": Counter()}


def stats_of(client):
    """A copy of a client's stats (zeros for a client without them, such as a test fake)."""
    s = getattr(client, "stats", None) or new_stats()
    return {**s, "by_tool": Counter(s["by_tool"])}


def is_read_tool(name):
    return name in READ_TOOLS or name.endswith(READ_SUFFIXES)


class Client:
    def __init__(self, base_url=None, token=None, timeout=60):
        for name, value in (("AGENTSWITCH_BASE_URL", base_url), ("AGENTSWITCH_TOKEN", token)):
            if not (value or os.environ.get(name)):
                raise McpError(f"{name} is not set")
        # Bug hunt E1 (20 Nov): a token with a stray carriage return (a .env saved with Windows line
        # endings) made urllib raise a traceback that printed the whole token. Settings are checked
        # here, and the error names the setting, never its value.
        self.base_url = (base_url or os.environ["AGENTSWITCH_BASE_URL"]).strip().rstrip("/")
        self.token = (token or os.environ["AGENTSWITCH_TOKEN"]).strip()
        if not self.token or any(ord(c) < 33 or ord(c) == 127 for c in self.token):
            raise McpError("AGENTSWITCH_TOKEN contains spaces or control characters "
                           "(check the .env file for Windows line endings)")
        parts = urllib.parse.urlsplit(self.base_url)
        if parts.scheme not in ("http", "https") or not parts.netloc or any(ord(c) < 33 for c in self.base_url):
            raise McpError("AGENTSWITCH_BASE_URL must be an http:// or https:// address")
        self.timeout = timeout
        self._id = 0
        self._sleep = time.sleep
        # What this client did, for --debug and the suite's .meta.json: requests sent (retries
        # included), retries, seconds waited before retries, seconds in requests, calls per tool.
        self.stats = new_stats()

    def _rpc(self, method, params):
        """One JSON-RPC request. Reads are retried after transient failures (D1); every failure
        surfaces as an McpError with a short reason, never the token or record data (D2, D3)."""
        self._id += 1
        request_id = self._id
        body = json.dumps({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}).encode()
        name = params.get("name") if isinstance(params, dict) else None
        what = f"{method} {name}" if name else method
        retry = method == "tools/list" or (method == "tools/call" and isinstance(name, str) and is_read_tool(name))
        delays = RETRY_DELAYS if retry else ()
        started = time.monotonic()
        self._try_timeout = None
        stats = self.__dict__.setdefault("stats", new_stats())
        stats["by_tool"][name or method] += 1
        for attempt in range(len(delays) + 1):
            stats["requests"] += 1
            try:
                status, ctype, raw = self._post(body)
                break
            except urllib.error.HTTPError as e:
                if e.code in REDIRECT_STATUS:
                    raise McpError(f"{what}: HTTP {e.code}, the platform answered with a redirect, which is "
                                   "not followed so the token is not sent on (check AGENTSWITCH_BASE_URL)") from None
                if e.code in (401, 403):
                    raise McpError(f"{what}: HTTP {e.code}, the token was rejected (check AGENTSWITCH_TOKEN)") from None
                reason = f"HTTP {e.code} {e.reason}"
                transient = e.code in RETRY_STATUS
                wait_hint = _retry_after(e.headers)
            except (urllib.error.URLError, http.client.HTTPException, ConnectionError, socket.timeout, TimeoutError) as e:
                reason = _transport_reason(e)
                transient, wait_hint = True, None
            if not transient:
                raise McpError(f"{what}: {reason}") from None
            wait = min(max(delays[attempt], wait_hint or 0), RETRY_AFTER_MAX) if attempt < len(delays) else 0
            # Review of #54: the budget holds for the whole request. The next try starts only if it can begin
            # inside the budget, and its timeout is cut to what is left, so a read stops by about 90 s.
            elapsed = time.monotonic() - started
            left = RETRY_BUDGET - elapsed - wait
            if attempt == len(delays) or left < 1:
                tries = attempt + 1
                stats["seconds"] += elapsed
                raise PlatformUnavailable(f"{what}: {reason}" + (f" after {tries} tries" if tries > 1 else "")) from None
            debug.step(f"retry {attempt + 1} of {what} after {display_text(reason)}, waiting {wait} s")
            stats["retries"] += 1
            stats["waited"] += wait
            self._sleep(wait)
            self._try_timeout = min(self.timeout, left)
        took = time.monotonic() - started
        stats["seconds"] += took
        if took > SLOW_REQUEST:
            debug.step(f"slow: {what} took {took:.1f} s")
        msg = _response_message(raw, ctype, status, request_id, what)
        if "error" in msg:
            error = msg["error"]
            text = error.get("message") if isinstance(error, dict) else None
            raise McpError(f"{what}: {text or json.dumps(error)[:200]}")
        if not isinstance(msg.get("result"), dict):
            raise McpError(f"{what}: reply has no result")
        return msg["result"]

    def _post(self, body):
        req = urllib.request.Request(
            self.base_url + "/api/mcp",
            body,
            {
                "Authorization": "Bearer " + self.token,
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
            },
        )
        with _OPENER.open(req, timeout=getattr(self, "_try_timeout", None) or self.timeout) as resp:
            return resp.status, resp.headers.get("Content-Type", ""), resp.read().decode("utf-8", "replace")

    def tool_names(self):
        return {t["name"] for t in self._rpc("tools/list", {}).get("tools", [])}

    def tool_schemas(self):
        """{tool name: set of input field names}, from tools/list (read only)."""
        return {t["name"]: set(((t.get("inputSchema") or {}).get("properties") or {}))
                for t in self._rpc("tools/list", {}).get("tools", [])}

    def call(self, name, args=None):
        if not is_read_tool(name):
            debug.step(f"blocked: {display_text(name)} is not a read tool, nothing was sent")
            raise WriteBlocked(f"{name} is not a read tool; the report is read-only")
        return tool_result(self._rpc("tools/call", {"name": name, "arguments": args or {}}), name)

    def list_all(self, entity, filters=None, max_pages=MAX_PAGES):
        """Retry an unstable read twice from offset zero; never expose partial rows.

        Bug hunt D5 (19 Nov): if another login deletes one record behind our cursor and adds one
        ahead of it between two pages, the total stays the same and nothing repeats, so a
        multi-page read could return a full-length list that misses a record. A read that took
        more than one page is therefore read again, and the two lists of record ids must match;
        otherwise the read restarts (at most three attempts in all).
        """
        for attempt in range(3):
            try:
                rows, pages = self._read_pages(entity, filters, max_pages)
                if pages > 1:
                    again, _ = self._read_pages(entity, filters, max_pages)
                    if _identity(rows) != _identity(again):
                        raise UnstablePaginationError(
                            f"{entity}.list pagination incomplete: records changed during a multi-page read")
                return rows
            except UnstablePaginationError:
                if attempt == 2:
                    raise

    def _list_all_once(self, entity, filters=None, max_pages=MAX_PAGES):
        """One complete read (all pages), without the D5 re-read. Returns the rows."""
        return self._read_pages(entity, filters, max_pages)[0]

    def _read_pages(self, entity, filters=None, max_pages=MAX_PAGES):
        """Return rows only after all pages satisfy the advertised integer total.

        Every page must carry data and a consistent nonnegative total. Missing
        metadata, repeated records/pages and early exhaustion are errors, never
        a partial success. A short page alone does not establish completion.

        The accumulated rows stay private to this call until completion. If a
        later page fails, callers get an exception instead of a shorter list
        that could be mistaken for the full financial report. These checks
        detect observed inconsistencies; they do not create a database snapshot.
        """
        if isinstance(max_pages, bool) or not isinstance(max_pages, int) or max_pages <= 0:
            raise ValueError("max_pages must be a positive integer")
        rows, offset, pages = [], 0, 0
        expected_total = None
        seen_ids, seen_pages = set(), set()

        def invalid(reason, unstable=False):
            # Report protocol facts only; never include customer rows or tokens.
            error = UnstablePaginationError if unstable else PaginationError
            raise error(f"{entity}.list pagination incomplete: {reason}")

        for _ in range(max_pages):
            # The client owns paging. Caller-supplied filters cannot skip the
            # first records or override the page size through offset/limit.
            page = self.call(f"{entity}.list", {**(filters or {}), "limit": PAGE_SIZE, "offset": offset,
                                                     "sort_by": "id", "sort_order": "asc"})
            if not isinstance(page, dict):
                invalid("response is not an object")
            data, total = page.get("data"), page.get("total")
            # An absent data field is a malformed response, not an empty table.
            if not isinstance(data, list) or any(not isinstance(row, dict) for row in data):
                invalid("data must be a list of record objects")
            # bool is a subclass of int in Python; True is not a valid row count.
            # Missing totals are deliberately errors: we cannot prove coverage.
            if isinstance(total, bool) or not isinstance(total, int) or total < 0:
                invalid("total must be a nonnegative integer on every page")
            if expected_total is None:
                expected_total = total
            elif total != expected_total:
                # The source may have changed while we read it. Restart the whole read
                # rather than combine pages with different advertised counts.
                invalid("total changed during pagination", unstable=True)
            if offset + len(data) > total:
                invalid("returned row count exceeds total")
            if not data and offset < total:
                # End-of-data contradicts the advertised count. Returning here
                # would hide the missing records as a successful report.
                invalid("empty page before total was reached")
            if data:
                # Detect an endpoint ignoring offset, even on rows without IDs.
                # Canonical key ordering avoids differences in dictionary order;
                # retain only a digest rather than another copy of customer data.
                fingerprint = hashlib.sha256(json.dumps(data, sort_keys=True).encode("utf-8")).digest()
                if fingerprint in seen_pages:
                    invalid("repeated page", unstable=True)
                seen_pages.add(fingerprint)
                for row in data:
                    if row.get("id") is not None:
                        # Pages can overlap without being identical. Such overlap
                        # can inflate totals and conceal a record we never read.
                        record_id = json.dumps(row["id"], sort_keys=True)
                        if record_id in seen_ids:
                            invalid("duplicate record id", unstable=True)
                        seen_ids.add(record_id)
            # Accept a page only after all its checks pass. Advance by the actual
            # row count because a server may return less than the requested limit.
            rows.extend(data)
            offset += len(data)
            pages += 1
            # Equality, not a short page, is our completion condition. The valid
            # empty-table case (zero rows, total zero) also completes here.
            if offset == total:
                return rows, pages
        invalid("page limit reached before total was reached")


EXIT_PLATFORM = 3   # the platform could not be read; 2 is bad options (argparse)



# ---------------------------------------------------------------- record and replay (--record / --replay)
#
# A recording is every request a run made and the reply it got, so a failing run can be
# reproduced offline: the same data every time, in seconds, with no platform at all. It works at
# the level of _rpc (one request in, one result or error out), so request ids, streamed replies
# and retries don't matter, and tasks 11-12, which wrap _rpc, still see every call.
#
# A recording holds customer records: the folder is owner-only (0700) and calls.jsonl 0600. The
# suite refuses a folder that git would track.
#
# A recording is read-only (review of #63, P1): both clients refuse every tool that isn't a read
# before anything is sent or saved, including the draft writer's create, which calls _rpc directly.
# So a recorded or replayed run never leaves a draft behind, and a recording never holds a write.

RECORDING_FILE = "calls.jsonl"


def request_key(method, params):
    """The same request gives the same key, whatever its JSON-RPC id."""
    text = json.dumps({"method": method, "params": params}, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:32]


_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)


def _refuse_write(method, params):
    """WriteBlocked for a tools/call of anything but a read tool: nothing is sent or recorded."""
    name = params.get("name") if isinstance(params, dict) else None
    if method == "tools/call" and not (isinstance(name, str) and is_read_tool(name)):
        debug.step(f"blocked: {display_text(name)} is not a read tool and this run is recorded or replayed; "
                   "nothing was sent")
        raise WriteBlocked(f"{name} refused: a recorded or replayed run is read-only")


def _what(method, params):
    name = params.get("name") if isinstance(params, dict) else None
    return f"{method} {name}" if name else method


class RecordingClient(Client):
    """A normal client that also appends each request and its result (or error) to
    <folder>/calls.jsonl, in the order they happened. A reply identical to the previous reply to
    the same request is saved as {"same": true}, so repeated list reads don't fill the disk."""

    def __init__(self, folder, base_url=None, token=None, timeout=60):
        super().__init__(base_url, token, timeout)
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.folder, 0o700)
        self._calls = self.folder / RECORDING_FILE
        if self._calls.is_symlink():
            raise McpError(f"{RECORDING_FILE}: a recording must not be written through a symlink")
        # Created here, exclusively (review of #63, P2): of two recorders started on one folder, the
        # second is refused even before the first has made a call, so two runs' replies never mix.
        try:
            fd = os.open(self._calls, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _NOFOLLOW, 0o600)
        except FileExistsError:
            raise McpError(f"{self.folder} already holds a recording ({RECORDING_FILE}); "
                           "record into a new folder, so two runs' replies are never mixed") from None
        os.close(fd)
        self._last = {}            # request key -> hash of its last recorded reply

    def _rpc(self, method, params):
        _refuse_write(method, params)
        entry = {"key": request_key(method, params), "what": _what(method, params)}
        try:
            result = super()._rpc(method, params)
        except McpError as e:
            self._append({**entry, "error": type(e).__name__, "message": str(e)})
            self._last.pop(entry["key"], None)       # a "same" never points at an error
            raise
        digest = hashlib.sha256(json.dumps(result, sort_keys=True, default=str).encode("utf-8")).hexdigest()
        if self._last.get(entry["key"]) == digest:
            self._append({**entry, "same": True})
        else:
            self._append({**entry, "result": result})
        self._last[entry["key"]] = digest
        return result

    def _append(self, entry):
        fd = os.open(self._calls, os.O_WRONLY | os.O_APPEND | _NOFOLLOW)     # created in __init__
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            # A recording is shared to reproduce a bug: no secret a record quotes goes in it.
            f.write(json.dumps(redact_value(entry), ensure_ascii=False, allow_nan=False) + "\n")


class ReplayClient(Client):
    """Answers every request from a recording; never touches the network and needs no token.

    Each request gets the recorded replies for it in order (a list read twice gets its first,
    then its second reply), and the last one again once they run out. A request the recording
    doesn't have stops with McpError naming it: the code now asks for something the recorded
    run didn't."""

    def __init__(self, folder):
        self.base_url, self.token, self.timeout = "replay:", "", 60
        self._id, self._sleep, self._try_timeout = 0, time.sleep, None
        self.stats = new_stats()
        self.folder = Path(folder)
        path = self.folder / RECORDING_FILE
        if not path.is_file():
            raise McpError(f"replay: no {RECORDING_FILE} in {self.folder}")
        self._replies, self._served = {}, Counter()
        with open(path, encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                if not line.strip():
                    continue
                try:
                    entry = json.loads(line, parse_constant=reject_json_constant)
                    replies = self._replies.setdefault(entry["key"], [])
                    if entry.get("same"):
                        entry = {**replies[-1], "same": True}      # IndexError: nothing to repeat
                    replies.append(entry)
                except (ValueError, KeyError, TypeError, IndexError):
                    raise McpError(f"replay: {RECORDING_FILE} line {n} can't be read") from None

    def _rpc(self, method, params):
        _refuse_write(method, params)
        what = _what(method, params)
        key = request_key(method, params)
        self.stats["requests"] += 1
        self.stats["by_tool"][(params or {}).get("name") or method] += 1
        replies = self._replies.get(key)
        if not replies:
            raise ReplayGap(f"replay: no recorded reply for {what} (the recorded run never asked for it)")
        entry = replies[min(self._served[key], len(replies) - 1)]
        self._served[key] += 1
        if "error" in entry:
            raise _REPLAY_ERRORS.get(entry["error"], McpError)(entry.get("message") or what)
        return copy.deepcopy(entry["result"])

    def _post(self, body):
        raise McpError("replay: no network")


_REPLAY_ERRORS = {"McpError": McpError, "PlatformUnavailable": PlatformUnavailable,
                  "PaginationError": PaginationError, "UnstablePaginationError": UnstablePaginationError}

def platform_failure(prog, error):
    """One line on stderr and exit 3, instead of a traceback (bug hunt D2). Seat 34's harness
    shows the last output line as the reason."""
    import sys
    # The server's message is outside text: no escape sequences reach the terminal (E2).
    print(f"{prog}: could not complete: {display_text(error)}", file=sys.stderr)
    raise SystemExit(EXIT_PLATFORM)


def _identity(rows):
    """What two reads of a list must agree on (D5): the record ids in order, or the rows
    themselves for records without an id."""
    return [json.dumps(r.get("id"), sort_keys=True) if r.get("id") is not None
            else hashlib.sha256(json.dumps(r, sort_keys=True, default=str).encode("utf-8")).hexdigest() for r in rows]


def _retry_after(headers):
    """Seconds from a Retry-After header, or None (HTTP dates are ignored)."""
    try:
        value = float((headers or {}).get("Retry-After"))
    except (TypeError, ValueError):
        return None
    return value if value >= 0 else None


def _transport_reason(e):
    reason = getattr(e, "reason", None) or e
    if isinstance(reason, (socket.timeout, TimeoutError)):
        return "no answer before the timeout"
    return f"could not connect ({type(reason).__name__}: {str(reason)[:80]})"


def _response_message(raw, ctype, status, request_id, what):
    """The JSON-RPC message answering `request_id`. An event stream may carry notifications
    before or after the response; they are skipped (bug hunt D3)."""
    # An event's data may span several "data:" lines, joined with newlines (SSE rules; bug hunt G3).
    payloads, current = [], []
    for line in raw.splitlines() + [""]:
        if line.startswith("data:"):
            current.append(line[6:] if line[5:6] == " " else line[5:])   # one space only (SSE rules)
        elif not line.strip() and current:
            payloads.append("\n".join(current))   # as sent; json.loads ignores surrounding whitespace
            current = []
    candidates = payloads if payloads else [raw]
    messages = []
    for text in candidates:
        try:
            messages.append(json.loads(text, parse_constant=reject_json_constant))
        except ValueError:
            continue
    if not messages:
        kind = (ctype or "unknown type").split(";")[0]
        raise McpError(f"{what}: the reply was not JSON (HTTP {status}, {kind})")
    for msg in messages:
        if isinstance(msg, dict) and msg.get("id") == request_id and ("result" in msg or "error" in msg):
            return msg
    raise McpError(f"{what}: no reply to this request in the response")


def tool_result(result, name="tool"):
    """The data of a tools/call result, or McpError with the server's message (D3)."""
    content = result.get("content") if isinstance(result.get("content"), list) else []
    text = next((c.get("text") for c in content if isinstance(c, dict) and isinstance(c.get("text"), str)), None)
    if result.get("isError"):
        raise McpError(f"{name}: {(text or 'the server reported an error with no message')[:300]}")
    if result.get("structuredContent") is not None:
        return result["structuredContent"]
    if text is None:
        raise McpError(f"{name}: the result has no data")
    try:
        return json.loads(text, parse_constant=reject_json_constant)
    except ValueError:
        raise McpError(f"{name}: the result is not JSON") from None
