@echo off
REM Builds AgentOpsApi and prepares a fresh runtime root outside the repo.
REM Usage: setup.cmd [runtime_root]     default C:\temp\ace-agent-failure-modes
REM Creates <root>\work (mqsicreateworkdir), copies the baseline overrides, packages the
REM BAR and deploys it into the work dir with ibmint. The server is NOT started here.
setlocal
if not defined ACE_INSTALL set "ACE_INSTALL=C:\Program Files\IBM\ACE\13.0.9.0"
set "ROOT=%~1"
if "%ROOT%"=="" set "ROOT=C:\temp\ace-agent-failure-modes"
set "HERE=%~dp0.."

call "%ACE_INSTALL%\server\bin\mqsiprofile.cmd" >nul

if not exist "%ROOT%" mkdir "%ROOT%"
if not exist "%ROOT%\orders" mkdir "%ROOT%\orders"
if not exist "%ROOT%\work\server.conf.yaml" call mqsicreateworkdir "%ROOT%\work" || exit /b 1

xcopy /Y /I /E "%HERE%\server\overrides" "%ROOT%\work\overrides" >nul || exit /b 1

ibmint package --input-path "%HERE%" --project AgentOpsApi --output-bar-file "%ROOT%\AgentOpsApi.bar" || exit /b 1
ibmint deploy --input-bar-file "%ROOT%\AgentOpsApi.bar" --output-work-directory "%ROOT%\work" || exit /b 1
echo Setup done. Start with harness\start-server.cmd "%ROOT%"
endlocal
