@echo off
rem Integration node with its own vault AND an external directory vault at the same time.
rem Usage: run_test.cmd [ACE version] [base dir]   (defaults 13.0.9.0 and %TEMP%\ace-dualvault)
rem Creates node DUALVAULT and server SRV1, proves both vaults, then deletes everything.
setlocal
set ACEVER=%~1
if "%ACEVER%"=="" set ACEVER=13.0.9.0
set BASE=%~2
if "%BASE%"=="" set BASE=%TEMP%\ace-dualvault
set NODE=DUALVAULT
set NODEKEY=nodekey12345
set EXTKEY=extkey12345
call "C:\Program Files\IBM\ACE\%ACEVER%\server\bin\mqsiprofile.cmd" >nul 2>&1
mkdir "%BASE%\ext" "%BASE%\work" 2>nul

echo === 1. external directory vault + one credential in it
mqsivault --ext-vault-dir "%BASE%\ext" --ext-vault-key %EXTKEY% --create
mqsicredentials --ext-vault-dir "%BASE%\ext" --ext-vault-key %EXTKEY% --create --credential-type ldap --credential-name EXTCRED --username extuser --password extpw

echo === 2. node with BOTH --vault-key and --ext-vault-dir
mqsicreatebroker %NODE% --vault-key %NODEKEY% --ext-vault-dir "%BASE%\ext" --workpath "%BASE%\work"

echo === 3. start with the node key only - EXPECT BIP10000W
mqsistart %NODE% --vault-key %NODEKEY%
echo rc=%ERRORLEVEL% (expect non-zero)

echo === 4. start with both keys
mqsistart %NODE% --vault-key %NODEKEY% --ext-vault-key %EXTKEY%
mqsicreateexecutiongroup %NODE% -e SRV1 -w 120

echo === 5. credential in the node's own vault (running node needs --vault-key)
mqsicredentials --integration-node %NODE% --vault-key %NODEKEY% --create --credential-type ldap --credential-name NODECRED --username nodeuser --password nodepw

echo === 6. server sees both: expect provider 'nodevault' and provider 'extdirvault'
mqsicredentials --integration-node %NODE% --integration-server SRV1 --report --credential-type ldap

echo === 7. cleanup
mqsistop %NODE%
mqsideletebroker %NODE%
rmdir /s /q "%BASE%"
mqsilist
endlocal
