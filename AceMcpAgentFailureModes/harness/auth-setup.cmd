@echo off
REM Switches the AGENTFAIL work dir to an authenticated overrides variant. Server must be stopped.
REM Usage: auth-setup.cmd <runtime_root> <vault_key> <mcp_user> <mcp_password> <true|false> [variant]
REM   5th argument = MCP.Runtime.propagateIdentity
REM   variant      = overrides-auth (default, Q2 runs) or overrides-hardened (the "after" runs)
REM Creates <root>\vault on first use, stores credential mcp::agentMcp, writes
REM <work>\overrides\server.conf.yaml and, when the variant has one, AgentOpsApi\mcptools.json.
REM Undo: harness\setup.cmd copies the baseline overrides back.
setlocal
if not defined ACE_INSTALL set "ACE_INSTALL=C:\Program Files\IBM\ACE\13.0.9.0"
set "ROOT=%~1"
set "VARIANT=%~6"
if "%VARIANT%"=="" set "VARIANT=overrides-auth"
set "HERE=%~dp0.."
set "SRC=%HERE%\server\%VARIANT%"
if not exist "%SRC%\server.conf.yaml" (echo No such variant: %VARIANT% & exit /b 1)
call "%ACE_INSTALL%\server\bin\mqsiprofile.cmd" >nul
if not exist "%ROOT%\vault" (
  ibmint create vault "%ROOT%\vault" --external-directory-vault-key %~2 || exit /b 1
)
ibmint set credential --external-directory-vault "%ROOT%\vault" --external-directory-vault-key %~2 --credential-type mcp --credential-name agentMcp --username %~3 --password %~4 || exit /b 1
python -c "import sys; r=sys.argv[3].replace(chr(92), '/'); s=open(sys.argv[1]).read().replace('__VAULT_DIR__', r + '/vault').replace('__ROOT_DIR__', r).replace('__PROPAGATE__', sys.argv[4]); open(sys.argv[2], 'w').write(s)" "%SRC%\server.conf.yaml" "%ROOT%\work\overrides\server.conf.yaml" "%ROOT%" %~5 || exit /b 1
if exist "%SRC%\AgentOpsApi\mcptools.json" copy /Y "%SRC%\AgentOpsApi\mcptools.json" "%ROOT%\work\overrides\AgentOpsApi\mcptools.json" >nul
echo %VARIANT% in place (propagateIdentity=%~5). Start with: harness\start-server.cmd "%ROOT%" ^<vault_key^>
endlocal
