# One-time setup for the HB Outbox on this PC (run "Install HB Outbox.cmd", which calls this).
# 1. Copies the watcher to %LOCALAPPDATA%\HBOutbox
# 2. Asks for a GitHub token once and stores it encrypted for this Windows user (DPAPI)
# 3. Makes the "HB Outbox" folder on the Desktop, starts the watcher, and starts it again at every sign-in
param([switch]$Uninstall)
$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$App = Join-Path $env:LOCALAPPDATA 'HBOutbox'
$Box = Join-Path ([Environment]::GetFolderPath('Desktop')) 'HB Outbox'
$Startup = Join-Path ([Environment]::GetFolderPath('Startup')) 'HB Outbox.lnk'
$Repo = 'Haganational/mac-26-27'

function Stop-Watcher {
    Get-CimInstance Win32_Process -Filter "Name = 'powershell.exe'" | Where-Object { $_.CommandLine -like '*HB-Outbox.ps1*' } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
}

if ($Uninstall) {
    Stop-Watcher
    Remove-Item -LiteralPath $Startup -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $App -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host ''
    Write-Host 'HB Outbox is off and removed from this PC (the saved token is deleted too).' -ForegroundColor Green
    Write-Host "Your 'HB Outbox' folder on the Desktop is left as it is."
    return
}

Write-Host ''
Write-Host 'HB Outbox setup' -ForegroundColor Cyan
Write-Host 'Needs a GitHub fine-grained token for' $Repo 'with Contents: Read and write and Pull requests: Read and write'
Write-Host '(the same kind the desk uses). Make one at https://github.com/settings/personal-access-tokens/new'
Write-Host ''
$sec = Read-Host 'Paste the token here and press Enter (it will not show)' -AsSecureString
$p = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
$tok = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($p); [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($p)
if (-not $tok.Trim()) { throw 'No token pasted.' }
try {
    $r = Invoke-RestMethod -Uri "https://api.github.com/repos/$Repo" -Headers @{ Authorization = "Bearer $($tok.Trim())"; 'User-Agent' = 'hb-outbox' } -UseBasicParsing
    if ($r.permissions -and -not $r.permissions.push) { throw 'This token can read the repo but not write to it: give it Contents: Read and write.' }
} catch { throw "GitHub did not accept that token: $($_.Exception.Message)" }

Stop-Watcher
New-Item -ItemType Directory -Force -Path $App, $Box, (Join-Path $Box 'Posted') | Out-Null
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'HB-Outbox.ps1') -Destination (Join-Path $App 'HB-Outbox.ps1') -Force
(ConvertTo-SecureString $tok.Trim() -AsPlainText -Force | ConvertFrom-SecureString) | Set-Content -LiteralPath (Join-Path $App 'token.dat')
@'
HB OUTBOX
Save a Word (.docx), text (.txt) or Markdown (.md) story in this folder and close it.
About ten minutes later it is live on Hardwood Bricks as a Fieldhouse Notes dispatch,
and the file moves into the Posted folder.

- The first line is the headline (a Word Title or Heading, or a short line with no period).
- Bold, italics, links, lists and photos in a Word file come with it.
- 250 words or more with a headline runs as an original article on its own page.
- To fix something after it posts: edit the file in Posted, then drag it back into this folder.
  Same file name = the same dispatch, updated.
- A file that is still open in Word waits until you close it.
- Want a game, team or conference on it? Start the file with the desk's header, for example:
  ---
  kind: arena
  game: 401812345
  title: Zips win a weird one
  ---
- The tray icon (blue "i") means it is on. Right-click it for the log or to quit.
'@ | Set-Content -LiteralPath (Join-Path $Box 'READ ME.txt') -Encoding UTF8

$ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$argLine = '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + (Join-Path $App 'HB-Outbox.ps1') + '"'
$sh = New-Object -ComObject WScript.Shell
$lnk = $sh.CreateShortcut($Startup)
$lnk.TargetPath = $ps; $lnk.Arguments = $argLine; $lnk.WindowStyle = 7; $lnk.Description = 'HB Outbox watcher'
$lnk.Save()
Start-Process -FilePath $ps -ArgumentList $argLine -WindowStyle Hidden

Write-Host ''
Write-Host "Done. The 'HB Outbox' folder is on your Desktop and the watcher is running (blue 'i' in the tray)." -ForegroundColor Green
Write-Host 'It starts by itself when you sign in. To remove it, run "Uninstall HB Outbox.cmd".'
