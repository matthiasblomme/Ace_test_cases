"""Deterministic MCP Streamable HTTP client for the AgentOpsApi failure-mode tests.

Stdlib only. Plays the part of an agent runtime with a fixed policy: a per-call timeout
and N retries of the SAME tools/call after a timeout, which is what an agent framework
does when a tool call does not come back.

Usage:
  python mcp_client.py [--url URL] [--auth USER:PASS] [--header K:V ...] list
  python mcp_client.py [...] call TOOL 'JSON_ARGS' [--timeout S] [--retries N]

Prints one JSON line per HTTP exchange (method, status, elapsed, outcome, body excerpt),
so the output can be pasted into evidence/ as-is.
"""
import argparse
import base64
import json
import socket
import ssl
import sys
import time
import urllib.error
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


class Client:
    def __init__(self, url, auth=None, headers=None, timeout=30.0):
        self.url = url
        self.timeout = timeout
        self.headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if auth:
            self.headers["Authorization"] = "Basic " + base64.b64encode(auth.encode()).decode()
        for h in headers or []:
            k, _, v = h.partition(":")
            self.headers[k.strip()] = v.strip()
        self.session_id = None
        self.next_id = 1
        self.ssl_context = None

    def insecure(self):
        # MCP.Admin inherits the admin listener's self-signed certificate on a fresh work dir.
        self.ssl_context = ssl._create_unverified_context()

    def post(self, payload, timeout=None, label=None):
        hdrs = dict(self.headers)
        if self.session_id:
            hdrs["Mcp-Session-Id"] = self.session_id
        data = json.dumps(payload).encode()
        req = urllib.request.Request(self.url, data=data, headers=hdrs, method="POST")
        t0 = time.monotonic()
        rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "method": payload.get("method"),
               "id": payload.get("id"), "label": label}
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout, context=self.ssl_context) as resp:
                body = resp.read().decode("utf-8", "replace")
                rec["status"] = resp.status
                sid = resp.headers.get("Mcp-Session-Id")
                if sid:
                    self.session_id = sid
                    rec["mcpSessionId"] = sid
                rec["contentType"] = resp.headers.get("Content-Type")
                rec["outcome"] = "ok"
                rec["body"] = parse_body(body, rec["contentType"])
        except urllib.error.HTTPError as e:
            rec["status"] = e.code
            rec["outcome"] = "http-error"
            rec["body"] = e.read().decode("utf-8", "replace")[:2000]
            rec["wwwAuthenticate"] = e.headers.get("WWW-Authenticate")
        except (socket.timeout, TimeoutError) as e:
            rec["outcome"] = "client-timeout"
            rec["error"] = str(e)
        except urllib.error.URLError as e:
            if isinstance(e.reason, (socket.timeout, TimeoutError)):
                rec["outcome"] = "client-timeout"
            else:
                rec["outcome"] = "transport-error"
            rec["error"] = str(e.reason)
        rec["elapsedMs"] = int((time.monotonic() - t0) * 1000)
        print(json.dumps(rec), flush=True)
        return rec

    def rpc(self, method, params=None, timeout=None, label=None):
        payload = {"jsonrpc": "2.0", "id": self.next_id, "method": method}
        self.next_id += 1
        if params is not None:
            payload["params"] = params
        return self.post(payload, timeout, label)

    def initialize(self):
        r = self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                    "clientInfo": {"name": "failure-mode-harness", "version": "1.0"}})
        self.post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return r


def parse_body(body, ctype):
    if ctype and "text/event-stream" in ctype:
        events = [line[5:].strip() for line in body.splitlines() if line.startswith("data:")]
        out = []
        for ev in events:
            try:
                out.append(json.loads(ev))
            except ValueError:
                out.append(ev)
        return out if len(out) != 1 else out[0]
    try:
        return json.loads(body) if body else None
    except ValueError:
        return body[:2000]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:7752/mcp")
    ap.add_argument("--auth")
    ap.add_argument("--header", action="append", default=[])
    ap.add_argument("--insecure", action="store_true", help="skip TLS verification (self-signed admin listener)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    c = sub.add_parser("call")
    c.add_argument("tool")
    c.add_argument("args")
    c.add_argument("--timeout", type=float, default=30.0)
    c.add_argument("--retries", type=int, default=0)
    c.add_argument("--retry-delay", type=float, default=0.0)
    a = ap.parse_args()

    cl = Client(a.url, a.auth, a.header)
    if a.insecure:
        cl.insecure()
    init = cl.initialize()
    if init.get("outcome") != "ok":
        sys.exit(2)
    if a.cmd == "list":
        cl.rpc("tools/list")
        return
    args = json.loads(a.args)
    attempt = 0
    while True:
        attempt += 1
        # A retry resends the same tool and arguments under a new JSON-RPC id, as an
        # agent runtime does: the id is per request, not per intent.
        r = cl.rpc("tools/call", {"name": a.tool, "arguments": args}, timeout=a.timeout,
                   label="attempt %d" % attempt)
        if r.get("outcome") != "client-timeout" or attempt > a.retries:
            break
        time.sleep(a.retry_delay)


if __name__ == "__main__":
    main()
