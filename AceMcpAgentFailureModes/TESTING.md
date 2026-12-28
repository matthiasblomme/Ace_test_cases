# AceMcpAgentFailureModes - TESTING

What breaks in ACE MCP when the caller is an agent. Four questions, each a hypothesis with
a measurement on ACE 13.0.9.0 (standalone integration server, Windows). Every result is
labelled **measured** (seen on this setup, evidence in `evidence/`) or **documented**
(from the 13.0.9 product docs, not reproduced here).

Status: stages 1-5 done on 2026-12-07 (hypotheses, flows, matrix, fixes, before/after).
Not done: blog draft and publishing (out of scope).

## Setup under test

| Item | Value |
|---|---|
| Runtime | ACE 13.0.9.0, Java 17, standalone IS `AGENTFAIL` |
| Ports | 7622 admin REST, 7822 HTTP, 7862 HTTPS, 7652 MCP.Admin, 7752 MCP.Runtime (AceMcpDemo uses 76x0/77x0/78x0) |
| MCP.Runtime | `http://localhost:7752/mcp`, Streamable HTTP, `sslMode: disabled` (localhost fixture) |
| Application | REST API `AgentOpsApi`, four operations exposed as MCP tools via `overrides/AgentOpsApi/mcptools.json` |
| Non-idempotent write | A file, not MQ: there is no local MQ install on this box (the only queue manager is a Docker container this test did not create and does not touch). One file per write in `<root>/orders/ORD-*.json`; write count = file count. |
| Runtime root | `C:/temp/ace-agent-failure-modes` (work dir, vault, BAR, order files, audit and activity logs) - outside the repo |

### Tools

| Tool | REST operation | Behaviour |
|---|---|---|
| `AgentOpsApi_getOrder` | `GET /orders/{orderId}` | Idempotent read; `orderId=FAIL` throws (BIP2951) |
| `AgentOpsApi_createOrder` | `POST /orders` | Writes one order file per call, then waits `delayMs`, then replies |
| `AgentOpsApi_createOrderIdempotent` | `POST /orders/idempotent` | Same write behind a `requestKey` dedupe (SHARED ROW, reserved in an ATOMIC block before the write) |
| `AgentOpsApi_slowOperation` | `GET /slow?seconds=N` | Sleeps N s, writes a completion marker `slow-<correlationId>.json`, replies |

Every operation echoes or records the HTTP headers the flow received (credentials masked)
and writes one audit line per call to `<root>/audit.log` through a Trace node. The fix
build adds a Log node per operation (activity log) and an optional `correlationId` argument.

### Files

| Path | What |
|---|---|
| `AgentOpsApi/` | The REST API project (OpenAPI 3, descriptor, generated flow, 4 operation subflows, 3 error handlers, ESQL in `com/demo/agentops`) |
| `server/overrides/` | Baseline: no MCP auth, MCP.Admin on, all four tools enabled |
| `server/overrides-auth/` | Q2 runs: `mcpCredentialName` from a vault, `propagateIdentity` as a parameter |
| `server/overrides-hardened/` | The "after" state: MCP auth, `propagateIdentity: false`, MCP.Admin off, `createOrder` disabled, activity log to a file |
| `harness/setup.cmd` | Work dir + baseline overrides + `ibmint package` + `ibmint deploy` |
| `harness/start-server.cmd`, `harness/stop-server.ps1` | Start (`BIP1991I`) / stop only `AGENTFAIL` |
| `harness/auth-setup.cmd` | Vault, `mcp` credential, switch to `overrides-auth` or `overrides-hardened` |
| `harness/mcp_client.py` | Deterministic stdlib MCP client: fixed timeout, N retries of the same `tools/call` |
| `harness/run_matrix.py` | The scripted matrix; one JSON line per scenario with write counts and audit lines |
| `harness/run-claude-agent.sh`, `harness/run-opencode-agent.sh` | The two real agent runs |
| `harness/test-credentials.example.env` | Generated test-only vault key and MCP credential |
| `evidence/` | Raw output of every run below |

## Hypotheses and how each is measured

| # | Hypothesis | Measurement |
|---|---|---|
| Q1 | An agent runtime that retries a timed-out `tools/call` makes a non-idempotent flow run once per attempt. The MCP layer passes nothing the flow can key on. | Scripted client: client timeout 3 s, flow delay 8 s after the write, 2 retries. Count order files. Read `seenHeaders` for anything request- or session-scoped. |
| Q2 | MCP.Runtime has one credential for all tools; with `propagateIdentity` the agent's Authorization header lands in every flow; MCP.Admin follows admin REST security. | Restart with `mcpCredentialName` (vault credential of type `mcp`): no / wrong / right credential; `seenHeaders.Authorization`; direct REST call; MCP.Admin without credentials. |
| Q3 | ACE alone cannot answer "which agent, which prompt, which tool call, which message". | Compare console log, activity log, audit log and order files after a known sequence of calls; then pass a correlation id as a tool argument and log it with a Log node. |
| Q4 | A flow failure reaches the agent as an MCP tool error carrying the HTTP status and body; agents read it and stop rather than loop. | Scripted: `orderId=FAIL`, missing argument, unknown tool. One Claude Code run and one OpenCode run. |

## Stage 1 - can MCP on 13.0.9 be observed here (riskiest assumption)

**Measured.** Yes.

- `BIP1991I`; `BIP3132I ... port '7752' for 'MCP Runtime Streamable http'` and `... '7652' for 'MCP Streamable https'` (`evidence/stage1-console-excerpt.txt`).
- `initialize` returns `serverInfo {"name":"AGENTFAIL","version":"13.0.9.0"}` and no `Mcp-Session-Id` header (MCP.Runtime). MCP.Admin does return one.
- Forced timeout, `slowOperation seconds=20`, client timeout 5 s:
  - client: `client-timeout` after 5020 ms;
  - ACE kept running: marker `slow-ace-86d1607d-....json` written at 10:50:17, 20 s after the call at 10:49:57; audit `op=slowOperation result=completed`;
  - BIP messages: **none**. The console log has no line for the abandoned call or for the reply that went nowhere. A client timeout is visible only on the client and in the flow's own side effects.

## Stage 3 - one call each

**Measured.** All four tools answer over MCP. `tools/list` wraps parameters as `path`, `query`
and `body` objects. A 201 from the flow comes back as a plain result; only error
responses carry `httpStatus`.

## Results

### Q1 - idempotency under retry

| Run | Tool | Attempts (client view) | Writes | Label |
|---|---|---|---|---|
| Before | `createOrder`, 3 s timeout, 2 retries | 3 x `client-timeout` (~3.0 s each) | **3** order files, 3 distinct correlation ids | measured (`evidence/matrix-before.jsonl`) |
| After | `createOrderIdempotent`, same timing, same `requestKey` | 3 x `client-timeout` | **1** order file; attempts 2 and 3 `duplicate-suppressed`, same orderId | measured (before and after runs) |
| After | `createOrder` with `mcptools.json` `enabled: false` | `-32602 Tool AgentOpsApi_createOrder not found` | 0 | measured (`evidence/matrix-after.jsonl`) |

- What reaches the flow from MCP.Runtime (**measured**, `seenHeaders`): `Content-Length`,
  `Content-Type`, `X-Original-HTTP-Command` (the loopback REST call to port 7822),
  `X-Server-Name`, `X-Server-Port`, `X-Scheme`, `X-Query-String`, and `Authorization` when
  `propagateIdentity` is true. Nothing else: no JSON-RPC id, no MCP session id (MCP.Runtime
  issues none), no User-Agent. Client headers `X-Correlation-Id`, `Idempotency-Key` and
  `X-Agent-Name` sent on the MCP request were **dropped**. The only thing a flow can key on is
  something inside the tool arguments.
- Cost of the dedupe (**measured**, 20 sequential calls each, `evidence/latency-dedupe.json`):
  median 7 ms new key, 10 ms repeated key, 14.5 ms for a plain read - within noise. The real
  cost is design: the store here is a SHARED ROW (per server, unbounded, lost on restart);
  production puts the same reserve-then-write on a DB unique key or the MQ message id.
- The key has to come from the caller and be reused on retry. A runtime-level retry (this
  harness, or any framework that resends the same arguments) reuses it automatically; an LLM
  that re-plans the call has to be told to reuse it (tool description).

### Q2 - auth scope

| Check | Result | Label |
|---|---|---|
| `mcpCredentialName` set, no credential | `initialize` -> HTTP **403** `Unauthorised`, no `WWW-Authenticate` header | measured (`evidence/auth-propagate-true.jsonl`) |
| Wrong password | HTTP 403 `Unauthorised` | measured |
| Right credential | `tools/list` returns all four tools; the write tool `createOrder` works with the same credential | measured |
| `propagateIdentity: true` | the flow receives the client's `Authorization` header - the MCP credential itself - in every tool | measured |
| `propagateIdentity: false` | no `Authorization` in the flow | measured (`evidence/after-extra.jsonl`) |
| REST API on 7822 called directly, no credential | HTTP 200: MCP auth does not protect the flow, only the MCP door | measured |
| MCP.Admin (7652) with admin security inactive (`BIP2866I`) | unauthenticated `initialize` accepted (session id issued); `tools/list` -> `-32601 Method not found` because no `admin-mcp-tools.json` was deployed | measured |
| One credential per MCP.Runtime, no per-tool credential setting | the only knob is `MCP.Runtime.mcpCredentialName` | documented (13.0.9 "Configuring MCP properties") |

Least-privilege recipe (what the hardened run applies, all **measured** unless noted):

1. `mcpCredentialName` on every MCP.Runtime that is reachable beyond the developer's own machine.
2. `propagateIdentity: false` unless the REST API itself validates that header; otherwise the agent's MCP secret is handed to every flow.
3. Expose only the tools you mean: `enabled: false` in `mcptools.json` removes the tool from `tools/list` and makes a call `not found`.
4. Per-tool or per-agent credentials do not exist on one server: split tools that need different trust across integration servers, each with its own MCP credential (inference from 1 and the single property; not built here).
5. Keep the REST listener off the network (or secure the REST API): the MCP credential is no protection against a direct HTTP call.
6. MCP.Admin has no credential of its own (documented: it follows the admin REST listener). Turn it off, or turn on admin security first. The hardened run sets `enabled: false`; MCP.Admin under admin security was not tested.

### Q3 - audit

| Source | What it holds for one tool call | Label |
|---|---|---|
| Console / BIP messages | Nothing per call, success or timeout. Only what a flow writes itself (the catch handler's Trace to `localError` shows as BIP3051E). | measured |
| Activity log (enabled with a file output in the hardened run) | Built-in per request: BIP11516I `received REST request POST /agentops/orders/idempotent`, BIP11518I, BIP11517I reply status, BIP11506I commit, one MSG_ID per request. No tool name, no MCP request id, no client identity. No MCP resource-manager entries at all. | measured (`evidence/activity-log-after.txt`) |
| Flow-visible identity | None by default. With `propagateIdentity` the Authorization header, but it is the one shared MCP credential, so it cannot tell agents apart. | measured |
| Activity log types | No MCP activity log type in the 13.0.9 list (Aggregation ... WebSphere Adapters) | documented |

Fix (**measured**): an optional `correlationId` tool argument (query parameter on the GETs,
body field on the POSTs), read by `ApplyArgumentCorrelation`, written to the audit file and
to the activity log through a Log node (`user_CorrelationId`, `user_Operation`,
`user_AuditLine`). With `correlationId=harness/<run>/call-2` all three retry attempts of one
intent carry the same id and the activity log entry carries it too. That answers "which tool
call, which message" from ACE alone. "Which agent, which prompt" is only as good as what the
agent puts in the argument - ACE cannot see the prompt and the MCP layer forwards no client
identity.

Side effect found while applying the fix (**measured**): adding one *optional* query
parameter to `getOrder` made MCP.Runtime mark the whole `query` wrapper as required
(`inputSchema.required: ["path","query"]`). Calls with only `path` are then rejected:
`Input validation error ... query: Invalid input: expected object, received undefined`.
Adding an optional parameter is a breaking change for existing MCP callers.

### Q4 - error contract and agent behaviour

| Case | What the MCP client gets | Label |
|---|---|---|
| Flow throws (`orderId=FAIL`) | JSON-RPC result, `isError: true`, `structuredContent {"httpStatus":500,"description":"The flow failed","message":{<flow's 500 body>}}`. `description` is the OpenAPI response description; the flow body is under `message`. | measured |
| Missing required argument | `isError: true`, text `Input validation error: ... body.requestKey: Invalid input: expected string, received undefined`. Rejected by the MCP layer; the flow never runs (no audit line). | measured |
| Unknown or disabled tool | JSON-RPC error `-32602 Tool ... not found` | measured |
| Client timeout | Nothing from the server; the client reports its own timeout | measured |

Real agents (same prompt: create one order with `delayMs 15000`, then read order FAIL):

| Client | Timeout seen | Retried the write? | Writes | On the 500 | Label |
|---|---|---|---|---|---|
| Claude Code 2.1.337, `MCP_TOOL_TIMEOUT=5000`, cost 0.34 USD | `tool "AgentOpsApi_createOrder" timed out after 5s` | No. It cited the tool description ("NOT idempotent") as the reason and reported "1 order, not confirmed" | 1 | Read the BIP2951 text, reported it, no loop | measured (`evidence/agent-claude-run1.txt`) |
| OpenCode 1.19.6, `opencode/deepseek-v4.1-flash-free` | None: the configured 5 s execution timeout was not applied; the call returned after 75.9 s | No retry needed | 1 | Reported the 500, no loop | measured (`evidence/agent-opencode-run1.txt`) |

Neither agent looped. Both runs had a tool description that warned about non-idempotency,
so they do not show what an agent does without that warning (open question).

## Before / after

| Measure | Before (baseline) | After (hardened + fixes) |
|---|---|---|
| Writes for one intent with 2 timeout retries | 3 | 1 (dedupe) / tool not exposed (naive) |
| Unauthenticated MCP.Runtime call | accepted | HTTP 403 |
| MCP secret visible in the flow | n/a (no auth); any client Authorization header forwarded | not forwarded (`propagateIdentity: false`) |
| MCP.Admin reachable without credentials | yes (7652) | not started |
| Tool call traceable in ACE by caller id | no (generated id only, per attempt) | yes, `correlationId` argument in audit file and activity log, same id on every retry |
| Per-request entries in the activity log | not enabled | BIP11516I/11517I per REST request + Log node entry with correlation id |

## Open questions

1. OpenCode's tool call took 75.9 s for a flow that replied after 15 s (flow audit 10:55:23, client result 10:56:20). The scripted client gets the same 15 s call back in 15.0 s. Client-side or MCP.Runtime-side? MCP.Runtime keeps no request log to check, and the write count (1) rules out a REST-level retry only. Matches the intermittent stalls seen on 13.0.7.
2. Why OpenCode 1.19.6 ignored `mcp.timeout.execution` (the documented key may be newer than 1.19.6).
3. What an agent does after a timeout when the tool description does not warn about non-idempotency (one more paid run).
4. Does MCP.Runtime have a server-side timeout on the loopback REST call? Not reached: the longest call was 20 s. The HTTP Input node's own timeout (180 s default) would answer through the timeout handler first.
5. MCP.Admin with admin security active: does it then demand the admin credential, and which role does it need? Documented to follow the admin listener; not measured.
6. MCP returns 403 instead of 401 and no `WWW-Authenticate`: do OAuth-aware clients (Claude Code, VS Code) misreport that as "server down"? Not tested.

## How to re-run

From a Windows shell, ACE 13.0.9.0 installed (override with `ACE_INSTALL`), Python 3 on PATH.
Runtime root `C:\temp\ace-agent-failure-modes` (each script takes another as its first argument).

```bat
REM Baseline
harness\setup.cmd
harness\start-server.cmd                    & REM wait for BIP1991I, leave running
python harness\run_matrix.py --only Q1-naive-retry,Q1-dedupe-retry,Q1-header-key,Q4-flow-exception,Q4-schema-error,Q4-unknown-tool
bash harness/run-claude-agent.sh C:/temp/ace-agent-failure-modes C:/temp/ace-agent-failure-modes/agent-run/claude.jsonl
bash harness/run-opencode-agent.sh C:/temp/ace-agent-failure-modes C:/temp/ace-agent-failure-modes/agent-run-opencode/opencode.jsonl
powershell -File harness\stop-server.ps1

REM Q2 auth runs (values from harness\test-credentials.example.env)
harness\auth-setup.cmd C:\temp\ace-agent-failure-modes <VAULT_KEY> agent-test <MCP_PASSWORD> true
harness\start-server.cmd C:\temp\ace-agent-failure-modes <VAULT_KEY>
python harness\mcp_client.py list                                   & REM 403
python harness\mcp_client.py --auth agent-test:<MCP_PASSWORD> list
powershell -File harness\stop-server.ps1

REM After (hardened + fixes)
harness\setup.cmd
harness\auth-setup.cmd C:\temp\ace-agent-failure-modes <VAULT_KEY> agent-test <MCP_PASSWORD> false overrides-hardened
harness\start-server.cmd C:\temp\ace-agent-failure-modes <VAULT_KEY>
python harness\run_matrix.py --auth agent-test:<MCP_PASSWORD> --only Q1-dedupe-retry,Q2-write-tool-hidden,Q3-arg-correlation,Q1Q3-dedupe-retry-corr
powershell -File harness\stop-server.ps1
```

Gotchas found en route:

- `mqsicreateworkdir` is a batch file: inside a `.cmd` it needs `call`, or the script ends there.
- After the fix build, `getOrder` needs `"query": {}` in its arguments (see Q3 side effect); the baseline scenarios `Q1-header-key` and `Q4-flow-exception` in `run_matrix.py` send only `path` and fail input validation against the fix build.
- MCP.Admin uses the admin listener's self-signed certificate: `mcp_client.py --insecure`.
- The subflow XML was generated by a throwaway script, then edited as source; the Log node `requestMap` follows the Toolkit format of `../ActivityLogLib`.

Cleanup: `powershell -File harness\stop-server.ps1`, then delete `C:\temp\ace-agent-failure-modes`.
