# account.ps1 make GITFOLDER | rows GITFOLDER | remove : an ordinary local account for the rows on Windows, made for this job on this machine only.
# Its password is made in the job, stands in one environment variable, is never printed, and goes with the account at the end.
param([string]$Step, [string]$Git)
$ErrorActionPreference = 'Stop'
$env:PSModulePath = "$env:windir\System32\WindowsPowerShell\v1.0\Modules"
$name = 'rowuser'
$cred = $null
if ($Step -ne 'remove') { $pw = ConvertTo-SecureString $env:ACCOUNT_PW -AsPlainText -Force; $cred = New-Object System.Management.Automation.PSCredential("$env:COMPUTERNAME\$name", $pw) }
Remove-Item Env:ACCOUNT_PW -ErrorAction SilentlyContinue   # no row gets it
function RunAs([string]$exe, [string[]]$what, [string]$out, [string]$err) {   # with its own profile
    $p = Start-Process -FilePath $exe -ArgumentList $what -Credential $cred -LoadUserProfile -WorkingDirectory 'C:\d' -RedirectStandardOutput $out -RedirectStandardError $err -PassThru
    $null = $p.Handle
    $p.WaitForExit()
    return $p.ExitCode
}
if ($Step -eq 'make') {
    $null = New-LocalUser -Name $name -Password $pw -AccountNeverExpires -PasswordNeverExpires
    Add-LocalGroupMember -SID 'S-1-5-32-545' -Member $name
    icacls 'C:\d' /grant "${name}:(OI)(CI)M" /T /Q
    if ($LASTEXITCODE -ne 0) { exit 5 }
    $r = RunAs 'C:\Windows\System32\whoami.exe' @('/groups') 'C:\d\tmp\who-out.txt' 'C:\d\tmp\who-err.txt'
    Get-Content 'C:\d\tmp\who-out.txt', 'C:\d\tmp\who-err.txt'
    "whoami as the new account: exit $r"
    if ($r -ne 0 -or -not (Select-String -Quiet 'S-1-16-8192' 'C:\d\tmp\who-out.txt') -or (Select-String -Quiet 'S-1-5-32-544' 'C:\d\tmp\who-out.txt')) { exit 6 }
    $r = RunAs "$Git\bin\bash.exe" @('--version') 'C:\d\tmp\who-out.txt' 'C:\d\tmp\who-err.txt'   # it must start under this account too, else stop before the rest
    Get-Content 'C:\d\tmp\who-out.txt', 'C:\d\tmp\who-err.txt' | Select-Object -First 1
    "exit $r"
    if ($r -ne 0) { exit 7 }
    exit 0
}
if ($Step -eq 'rows') {
    $r = RunAs "$Git\bin\bash.exe" @('--noprofile', '--norc', '/c/d/packet/run.sh', '--rows') 'C:\d\tmp\rows-out.txt' 'C:\d\tmp\rows-err.txt'
    exit $r
}
if ($Step -eq 'remove') { Remove-LocalUser -Name $name -ErrorAction SilentlyContinue; exit 0 }
exit 2
