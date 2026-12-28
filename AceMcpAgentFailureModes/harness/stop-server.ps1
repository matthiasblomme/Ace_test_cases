# Stops the AGENTFAIL integration server, and only that one: matched on its --name in the
# command line, so other integration servers on the box are left alone.
# Usage: powershell -File stop-server.ps1
$procs = @(Get-CimInstance Win32_Process -Filter "Name = 'IntegrationServer.exe'" |
    Where-Object { $_.CommandLine -match '--name AGENTFAIL(\s|$)' })
if ($procs.Count -eq 0) { Write-Output 'AGENTFAIL not running'; exit 0 }
foreach ($p in $procs) {
    Stop-Process -Id $p.ProcessId -Force
    Write-Output ("stopped pid {0}" -f $p.ProcessId)
}
