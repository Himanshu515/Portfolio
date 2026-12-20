# Keeps GitHub in step with this folder: commits anything that changed and pushes it.
# Run by the Windows scheduled task "Portfolio GitHub Auto-Sync" (see install_auto_sync.ps1), every 15 minutes and at sign-in.
# Safe to run by hand too. It never asks for a password (the GitHub login of this PC is reused), and a problem only ends in the log:
#   %LOCALAPPDATA%\PortfolioAutoSync\sync.log
$ErrorActionPreference = 'Continue'
$repo = Split-Path -Parent $PSScriptRoot
$dir = Join-Path $env:LOCALAPPDATA 'PortfolioAutoSync'
New-Item -ItemType Directory -Force $dir | Out-Null
$log = Join-Path $dir 'sync.log'
$lock = Join-Path $dir 'running.lock'
$MaxFileMB = 95                      # GitHub refuses a push that contains a file over 100 MB

function Log([string]$m) { Add-Content -Path $log -Value ('{0:yyyy-MM-dd HH:mm:ss}  {1}' -f (Get-Date), $m) }

if ((Test-Path $log) -and ((Get-Item $log).Length -gt 400KB)) { (Get-Content $log -Tail 200) | Set-Content $log }
if ((Test-Path $lock) -and (((Get-Date) - (Get-Item $lock).LastWriteTime).TotalMinutes -lt 30)) { exit 0 }   # another run is still going
Set-Content $lock (Get-Date).ToString()

try {
    Set-Location $repo
    $env:GIT_TERMINAL_PROMPT = '0'
    $env:GCM_INTERACTIVE = 'never'   # in the background, never open a sign-in window

    if ((Test-Path '.git\rebase-merge') -or (Test-Path '.git\rebase-apply') -or (Test-Path '.git\MERGE_HEAD') -or (Test-Path '.git\index.lock')) {
        Log 'skipped: git is busy or a merge is waiting to be finished'
        return
    }

    git add -A 2>&1 | Out-Null
    # a file too big for GitHub would make the whole push fail: leave it out and say so
    foreach ($f in (git diff --cached --name-only 2>$null)) {
        $p = Join-Path $repo $f
        if ((Test-Path -LiteralPath $p) -and ((Get-Item -LiteralPath $p).Length -gt ($MaxFileMB * 1MB))) {
            git reset -q -- $f 2>&1 | Out-Null
            Log "left out (over $MaxFileMB MB, too big for GitHub): $f"
        }
    }

    git diff --cached --quiet 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) {
        $changed = @(git diff --cached --name-only 2>$null).Count
        $out = git commit -q -m ('Auto-update {0:yyyy-MM-dd HH:mm}' -f (Get-Date)) 2>&1
        if ($LASTEXITCODE -eq 0) { Log "committed $changed changed file(s)" } else { Log "commit failed: $out"; return }
    }

    # fetch and rebase as two explicit steps (a plain "git pull" can trip over another program fetching at the same moment)
    $out = git fetch -q origin main 2>&1
    if ($LASTEXITCODE -ne 0) {
        Log "could not reach GitHub, will try again at the next run: $out"
        return
    }
    $out = git rebase --autostash -q origin/main 2>&1
    if ($LASTEXITCODE -ne 0) {
        git rebase --abort 2>&1 | Out-Null
        Log "could not combine with GitHub's newer changes (nothing was pushed): $out"
        return
    }

    $ahead = [int](git rev-list --count 'origin/main..HEAD' 2>$null)
    if ($ahead -gt 0) {
        $out = git push -q origin main 2>&1
        if ($LASTEXITCODE -eq 0) { Log "pushed $ahead commit(s) to GitHub" } else { Log "push failed: $out" }
    }
} catch {
    Log "error: $($_.Exception.Message)"
} finally {
    Remove-Item $lock -ErrorAction SilentlyContinue
}
