@echo off
REM Starts the test integration server AGENTFAIL. Ready at BIP1991I.
REM Usage: start-server.cmd [runtime_root] [vault_key]
REM The vault key is only needed for the auth runs (server/overrides-auth).
REM Ports: 7622 admin REST, 7822 HTTP, 7862 HTTPS, 7652 MCP.Admin, 7752 MCP.Runtime.
setlocal
if not defined ACE_INSTALL set "ACE_INSTALL=C:\Program Files\IBM\ACE\13.0.9.0"
set "ROOT=%~1"
if "%ROOT%"=="" set "ROOT=C:\temp\ace-agent-failure-modes"
call "%ACE_INSTALL%\server\bin\mqsiprofile.cmd" >nul
if "%~2"=="" (
  IntegrationServer --work-dir "%ROOT%\work" --name AGENTFAIL --console-log
) else (
  IntegrationServer --work-dir "%ROOT%\work" --name AGENTFAIL --ext-vault-key %~2 --console-log
)
endlocal
