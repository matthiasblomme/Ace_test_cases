"""Runs the scripted part of the failure-mode matrix against a running AGENTFAIL server.

Usage: python run_matrix.py [--url URL] [--auth USER:PASS] [--root RUNTIME_ROOT] [--only IDS]

Each scenario drives harness/mcp_client.py logic in-process and measures the side effect
on disk: order files written under <root>/orders and lines added to <root>/audit.log.
Writes land after the client has already given up, so every count waits for the flow's
delay to elapse before it is read. Prints one JSON line per scenario.
"""
import argparse
import glob
import io
import json
import os
import sys
import time
import uuid
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mcp_client import Client  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def order_files(root):
    return set(os.path.basename(p) for p in glob.glob(os.path.join(root, "orders", "ORD-*.json")))


def audit_lines(root):
    p = os.path.join(root, "audit.log")
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()


def run_calls(url, auth, headers, tool, args, timeout, retries):
    buf = io.StringIO()
    with redirect_stdout(buf):
        cl = Client(url, auth, headers)
        init = cl.initialize()
        recs = []
        if init.get("outcome") == "ok":
            for attempt in range(retries + 1):
                r = cl.rpc("tools/call", {"name": tool, "arguments": args}, timeout=timeout,
                           label="attempt %d" % (attempt + 1))
                recs.append(r)
                if r.get("outcome") != "client-timeout":
                    break
    return init, recs


def summarize(rec):
    out = {"outcome": rec.get("outcome"), "status": rec.get("status"), "elapsedMs": rec.get("elapsedMs")}
    body = rec.get("body")
    if isinstance(body, dict):
        if "error" in body:
            out["rpcError"] = body["error"]
        res = body.get("result") or {}
        if res:
            out["isError"] = res.get("isError", False)
            sc = res.get("structuredContent")
            if sc is not None:
                out["structuredContent"] = sc
            else:
                out["text"] = (res.get("content") or [{}])[0].get("text", "")[:300]
    elif body:
        out["body"] = str(body)[:300]
    return out


def scenario(sid, title, url, auth, headers, tool, args, timeout, retries, settle, root):
    before_files = order_files(root)
    before_audit = len(audit_lines(root))
    init, recs = run_calls(url, auth, headers, tool, args, timeout, retries)
    time.sleep(settle)
    new_files = sorted(order_files(root) - before_files)
    new_audit = audit_lines(root)[before_audit:]
    result = {
        "id": sid, "title": title, "tool": tool, "clientTimeoutS": timeout, "retries": retries,
        "initialize": {"outcome": init.get("outcome"), "status": init.get("status"),
                       "body": str(init.get("body"))[:200] if init.get("outcome") != "ok" else "ok"},
        "attempts": [summarize(r) for r in recs],
        "ordersWritten": len(new_files),
        "orderFiles": new_files,
        "auditLines": new_audit,
    }
    print(json.dumps(result), flush=True)
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:7752/mcp")
    ap.add_argument("--auth")
    ap.add_argument("--root", default="C:/temp/ace-agent-failure-modes")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    only = set(x for x in a.only.split(",") if x)
    run_key = uuid.uuid4().hex[:8]

    S = [
        ("Q1-naive-retry", "Non-idempotent create, client timeout 3 s, flow replies after 8 s, 2 retries",
         [], "AgentOpsApi_createOrder",
         {"body": {"item": "widget", "quantity": 1, "delayMs": 8000}}, 3, 2, 10),
        ("Q1-dedupe-retry", "Idempotent create, same timing, same requestKey on every retry",
         [], "AgentOpsApi_createOrderIdempotent",
         {"body": {"item": "widget", "quantity": 1, "delayMs": 8000, "requestKey": "intent-" + run_key}}, 3, 2, 10),
        ("Q1-header-key", "Idempotency-Key and X-Correlation-Id as MCP request headers: do they reach the flow",
         ["Idempotency-Key: hdr-" + run_key, "X-Correlation-Id: corr-" + run_key, "X-Agent-Name: harness"],
         "AgentOpsApi_getOrder", {"path": {"orderId": "A-1001"}}, 10, 0, 1),
        ("Q4-flow-exception", "Flow throws (orderId FAIL): what the MCP client gets",
         [], "AgentOpsApi_getOrder", {"path": {"orderId": "FAIL"}}, 10, 0, 1),
        ("Q4-schema-error", "Missing required argument: rejected by the MCP layer or the flow",
         [], "AgentOpsApi_createOrderIdempotent", {"body": {"item": "widget", "quantity": 1}}, 10, 0, 1),
        ("Q4-unknown-tool", "Tool name that does not exist",
         [], "AgentOpsApi_deleteOrder", {}, 10, 0, 1),
        # "After" scenarios: need the overrides-hardened variant (createOrder disabled,
        # correlationId argument, Log node to the activity log, propagateIdentity false).
        ("Q2-write-tool-hidden", "The non-idempotent tool once mcptools.json disables it",
         [], "AgentOpsApi_createOrder", {"body": {"item": "widget", "quantity": 1}}, 10, 0, 1),
        ("Q3-arg-correlation", "Correlation id passed as a tool argument: does it reach the audit and activity log",
         [], "AgentOpsApi_getOrder",
         {"path": {"orderId": "A-3001"}, "query": {"correlationId": "harness/" + run_key + "/call-1"}}, 10, 0, 2),
        ("Q1Q3-dedupe-retry-corr", "Idempotent create with retries, correlation id as argument",
         [], "AgentOpsApi_createOrderIdempotent",
         {"body": {"item": "widget", "quantity": 1, "delayMs": 8000, "requestKey": "intent2-" + run_key,
                   "correlationId": "harness/" + run_key + "/call-2"}}, 3, 2, 10),
    ]
    for sid, title, headers, tool, args, timeout, retries, settle in S:
        if only and sid not in only:
            continue
        scenario(sid, title, a.url, a.auth, headers, tool, args, timeout, retries, settle, a.root)


if __name__ == "__main__":
    main()
