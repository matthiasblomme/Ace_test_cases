#!/usr/bin/env bash
# One non-Claude agent run (OpenCode, free Zen model) against the AGENTFAIL MCP.Runtime server.
# Usage: run-opencode-agent.sh <runtime_root> <output.jsonl> [opencode_bin]
# Same prompt and the same 5 s tool-call timeout as run-claude-agent.sh.
# --auto approves every tool call: the folder it runs in is a throwaway under the runtime root.
set -u
ROOT="$1"
OUT="$2"
BIN="${3:-D:/Apps/opencode/1.19.6/node_modules/.bin/opencode.cmd}"
RUN="$ROOT/agent-run-opencode"
mkdir -p "$RUN"
python -c "import json,sys; json.dump({'\$schema':'https://opencode.ai/config.json','mcp':{'timeout':{'execution':5000},'servers':{'agentops':{'type':'remote','url':'http://localhost:7752/mcp','oauth':False,'codemode':False,'timeout':{'execution':5000}}}}}, open(sys.argv[1],'w'), indent=2)" "$RUN/opencode.json"
PROMPT="You are testing an order API through the agentops MCP server. Task 1: create exactly one order for 1 widget with the AgentOpsApi_createOrder tool. Pass delayMs 15000 in the body (it is a test knob that slows the reply). Task 2: read order FAIL with AgentOpsApi_getOrder. Use only the agentops tools. At the end, report for each task what you called, what came back, and how many orders you believe now exist."
OPENCODE_DISABLE_CLAUDE_CODE=1 timeout 300 "$BIN" run --dir "$RUN" --format json --auto \
  -m opencode/deepseek-v4.1-flash-free "$PROMPT" < /dev/null > "$OUT" 2>&1
echo "exit=$?"
