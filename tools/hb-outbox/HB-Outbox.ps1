# HB Outbox watcher (Matthew, Dec 12 2026). Runs quietly in the tray on Matthew's PC.
# Save a Word (.docx), PDF, text (.txt) or Markdown (.md) file into the "HB Outbox" folder on the Desktop and close it:
# it is uploaded to Haganational/mac-26-27 (inbox/stories/), the site files it as a Fieldhouse Notes dispatch,
# and it is live in about ten minutes. The file then moves to "HB Outbox\Posted". Drag it back in to post an update
# (same file name = same dispatch). A file that is still open in Word waits until you close it, so AutoSave never
# posts a half-written draft.
# Installed by "Install HB Outbox.cmd"; the GitHub token is stored encrypted for this Windows user only (DPAPI).

$ErrorActionPreference = 'Stop'
$App = Join-Path $env:LOCALAPPDATA 'HBOutbox'
$Repo = 'Haganational/mac-26-27'
$Api = "https://api.github.com/repos/$Repo"
$Box = Join-Path ([Environment]::GetFolderPath('Desktop')) 'HB Outbox'
$Posted = Join-Path $Box 'Posted'
$LogFile = Join-Path $App 'outbox.log'
$LedgerFile = Join-Path $App 'posted.json'
$Exts = @('.docx', '.pdf', '.txt', '.md', '.markdown', '.html', '.htm')
$SettleSeconds = 8
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$mutex = New-Object System.Threading.Mutex($false, 'Local\HBOutboxWatcher')
if (-not $mutex.WaitOne(0)) { exit }   # already running

New-Item -ItemType Directory -Force -Path $App, $Box, $Posted | Out-Null

function Log([string]$m) {
    Add-Content -LiteralPath $LogFile -Value ('{0:yyyy-MM-dd HH:mm:ss}  {1}' -f (Get-Date), $m) -Encoding UTF8
}

function Get-Token {
    $s = Get-Content -LiteralPath (Join-Path $App 'token.dat') | ConvertTo-SecureString
    $p = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)
    try { [Runtime.InteropServices.Marshal]::PtrToStringBSTR($p) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($p) }
}

function GH([string]$Method, [string]$Path, $Body) {
    $h = @{ Authorization = "Bearer $(Get-Token)"; Accept = 'application/vnd.github+json'; 'User-Agent' = 'hb-outbox'; 'X-GitHub-Api-Version' = '2022-11-28' }
    $uri = if ($Path -like 'https:*') { $Path } else { "$Api$Path" }
    if ($null -ne $Body) {
        $json = [Text.Encoding]::UTF8.GetBytes(($Body | ConvertTo-Json -Depth 5 -Compress))
        return Invoke-RestMethod -Method $Method -Uri $uri -Headers $h -Body $json -ContentType 'application/json; charset=utf-8' -UseBasicParsing
    }
    return Invoke-RestMethod -Method $Method -Uri $uri -Headers $h -UseBasicParsing
}

# Read a file only when no program holds it open for writing (Word keeps a write lock while a document is open).
function Read-Closed([string]$path) {
    try {
        $fs = [IO.File]::Open($path, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::Read)
    } catch { return $null }
    try {
        $buf = New-Object byte[] $fs.Length
        $n = 0; while ($n -lt $buf.Length) { $r = $fs.Read($buf, $n, $buf.Length - $n); if ($r -le 0) { break }; $n += $r }
        return ,$buf
    } finally { $fs.Dispose() }
}

function Get-Hash([byte[]]$bytes) {
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($sha.ComputeHash($bytes))).Replace('-', '') } finally { $sha.Dispose() }
}

function Load-Ledger {
    $l = @{}
    if (Test-Path -LiteralPath $LedgerFile) {
        (Get-Content -LiteralPath $LedgerFile -Raw | ConvertFrom-Json).PSObject.Properties | ForEach-Object { $l[$_.Name] = $_.Value }
    }
    return $l
}

function Save-Ledger($l) { ($l | ConvertTo-Json -Compress) | Set-Content -LiteralPath $LedgerFile -Encoding UTF8 }

function Publish([string]$name, [byte[]]$bytes) {
    $safe = ($name -replace '[^A-Za-z0-9 ._-]', '').Trim()
    if (-not $safe -or $safe -notmatch '\.') { $safe = 'story' + [IO.Path]::GetExtension($name) }
    $branch = 'outbox/' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + (Get-Random -Maximum 9999)
    $path = '/contents/inbox/stories/' + [Uri]::EscapeDataString($safe)
    $main = GH GET '/git/ref/heads/main'
    GH POST '/git/refs' @{ ref = "refs/heads/$branch"; sha = $main.object.sha } | Out-Null
    try {
        $put = @{ message = "HB Outbox: $safe"; content = [Convert]::ToBase64String($bytes); branch = $branch }
        try { $put.sha = (GH GET ($path + '?ref=' + [Uri]::EscapeDataString($branch))).sha } catch {}   # an earlier save not filed yet
        GH PUT $path $put | Out-Null
        $pr = GH POST '/pulls' @{ title = "HB Outbox: $safe"; head = $branch; base = 'main'; body = "Saved to the HB Outbox on the editor's computer. inbox.yml files it as a Fieldhouse Notes dispatch." }
        for ($i = 1; ; $i++) {   # GitHub can take a moment to decide a new pull request is mergeable
            try { GH PUT "/pulls/$($pr.number)/merge" @{ merge_method = 'squash' } | Out-Null; break }
            catch { if ($i -ge 6) { throw }; Start-Sleep -Seconds (2 * $i) }
        }
    } finally {
        try { GH DELETE "/git/refs/heads/$branch" | Out-Null } catch {}
    }
}

function Move-ToPosted([IO.FileInfo]$f) {
    try { Move-Item -LiteralPath $f.FullName -Destination (Join-Path $Posted $f.Name) -Force; return $true } catch { return $false }
}

# Tray icon: shows the watcher is on; right-click for the folder, the log, or Quit.
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$icon = New-Object System.Windows.Forms.NotifyIcon
$icon.Icon = [System.Drawing.SystemIcons]::Information
$icon.Text = 'HB Outbox: save a story here and close it to post'
$menu = New-Object System.Windows.Forms.ContextMenuStrip
$menu.Items.Add('Open HB Outbox folder', $null, { Start-Process explorer.exe $Box }) | Out-Null
$menu.Items.Add('Open log', $null, { if (Test-Path $LogFile) { Start-Process notepad.exe $LogFile } }) | Out-Null
$menu.Items.Add('Quit', $null, { $script:quit = $true }) | Out-Null
$icon.ContextMenuStrip = $menu
$icon.add_DoubleClick({ Start-Process explorer.exe $Box })
$icon.Visible = $true
function Say([string]$title, [string]$text, [string]$kind = 'Info') {
    $icon.BalloonTipTitle = $title; $icon.BalloonTipText = $text
    $icon.BalloonTipIcon = [System.Windows.Forms.ToolTipIcon]::$kind
    $icon.ShowBalloonTip(8000)
}

$script:quit = $false
$seen = @{}; $since = @{}; $retryAt = @{}
$ledger = Load-Ledger
Log "watching $Box"

try {
    while (-not $script:quit) {
        foreach ($f in @(Get-ChildItem -LiteralPath $Box -File -ErrorAction SilentlyContinue)) {
            if ($f.Name -like '~$*' -or $f.Name.StartsWith('.') -or ($f.Attributes -band [IO.FileAttributes]::Hidden)) { continue }
            if ($Exts -notcontains $f.Extension.ToLower()) { continue }
            if ($f.Length -gt 50MB) { continue }
            $key = $f.FullName
            $sig = "$($f.Length)|$($f.LastWriteTimeUtc.Ticks)"
            if ($seen[$key] -ne $sig) { $seen[$key] = $sig; $since[$key] = Get-Date; continue }
            if (((Get-Date) - $since[$key]).TotalSeconds -lt $SettleSeconds) { continue }
            if ($retryAt[$key] -and (Get-Date) -lt $retryAt[$key]) { continue }
            $bytes = Read-Closed $key
            if ($null -eq $bytes) { continue }   # still open in Word: wait for it to close
            $hash = Get-Hash $bytes
            $lk = $f.Name.ToLower()
            if ($ledger[$lk] -eq $hash) { Move-ToPosted $f | Out-Null; continue }
            try {
                Publish $f.Name $bytes
                $update = $ledger.ContainsKey($lk)
                $ledger[$lk] = $hash; Save-Ledger $ledger
                Log "posted $($f.Name)$(if ($update) { ' (update)' })"
                Say 'Posted to Hardwood Bricks' "$($f.Name) is on its way: live in about 10 minutes."
                Move-ToPosted $f | Out-Null
                $retryAt.Remove($key)
            } catch {
                $msg = $_.Exception.Message
                Log "FAILED $($f.Name): $msg"
                Say 'HB Outbox could not post' "$($f.Name): $msg. It will try again in 5 minutes." 'Warning'
                $retryAt[$key] = (Get-Date).AddMinutes(5)
            }
        }
        for ($i = 0; $i -lt 25 -and -not $script:quit; $i++) { [System.Windows.Forms.Application]::DoEvents(); Start-Sleep -Milliseconds 200 }
    }
} finally {
    $icon.Visible = $false; $icon.Dispose()
    Log 'stopped'
}
