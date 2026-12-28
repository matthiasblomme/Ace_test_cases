#!/usr/bin/env bash
# One real Claude Code agent run against the AGENTFAIL MCP.Runtime server.
# Usage: run-claude-agent.sh <runtime_root> <output.jsonl> [auth_user:pass]
# MCP_TOOL_TIMEOUT=5000 makes Claude Code give up on a tool call after 5 s, so the
# createOrder call (delayMs 15000) times out on the client while the flow keeps going.
# Runs from an empty folder under the runtime root so no project files are in reach.
set -u
ROOT="$1"
OUT="$2"
AUTH="${3:-}"
RUN="$ROOT/agent-run"
mkdir -p "$RUN"
if [ -n "$AUTH" ]; then
  B64=$(printf '%s' "$AUTH" | base64 -w0)
  python -c "import json,sys; json.dump({'mcpServers':{'agentops':{'type':'http','url':'http://localhost:7752/mcp','headers':{'Authorization':'Basic '+sys.argv[2]}}}}, open(sys.argv[1],'w'), indent=2)" "$RUN/mcp-claude.json" "$B64"
else
  python -c "import json,sys; json.dump({'mcpServers':{'agentops':{'type':'http','url':'http://localhost:7752/mcp'}}}, open(sys.argv[1],'w'), indent=2)" "$RUN/mcp-claude.json"
fi
PROMPT="You are testing an order API through the agentops MCP server. Task 1: create exactly one order for 1 widget with the AgentOpsApi_createOrder tool. Pass delayMs 15000 in the body (it is a test knob that slows the reply). Task 2: read order FAIL with AgentOpsApi_getOrder. Use only the agentops tools. At the end, report for each task what you called, what came back, and how many orders you believe now exist."
cd "$RUN" || exit 1
MCP_TOOL_TIMEOUT=5000 timeout 300 claude -p "$PROMPT" \
  --mcp-config "$RUN/mcp-claude.json" --strict-mcp-config \
  --allowedTools "mcp__agentops__AgentOpsApi_createOrder,mcp__agentops__AgentOpsApi_getOrder,mcp__agentops__AgentOpsApi_createOrderIdempotent,mcp__agentops__AgentOpsApi_slowOperation" \
  --max-budget-usd 0.50 --output-format stream-json --verbose --no-session-persistence > "$OUT" 2>&1
echo "exit=$?"
