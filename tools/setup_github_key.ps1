# Gives this PC its own login to the Portfolio repository: an SSH key that works for that ONE repository only (a GitHub "deploy key").
# It does not touch any other GitHub login saved on this PC. Run once; running it again changes nothing that already exists.
#   powershell -ExecutionPolicy Bypass -File tools\setup_github_key.ps1
# Afterwards: add the printed public key at  GitHub -> Portfolio -> Settings -> Deploy keys -> Add deploy key  (tick "Allow write access").
param([string]$Repo = 'Himanshu515/Portfolio')
$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$sshDir = Join-Path $env:USERPROFILE '.ssh'
New-Item -ItemType Directory -Force $sshDir | Out-Null
$key = Join-Path $sshDir 'portfolio_deploy_ed25519'

if (-not (Test-Path $key)) {
    # no passphrase: the key only works for this one repository, and a background task has nobody to ask
    cmd /c "ssh-keygen -q -t ed25519 -N """" -C portfolio-autosync@$env:COMPUTERNAME -f ""$key"""
    if (-not (Test-Path "$key.pub")) { throw 'ssh-keygen did not create the key' }
}

# GitHub's published host keys, so the first connection does not need a "do you trust this host?" answer
$meta = Invoke-RestMethod -Uri 'https://api.github.com/meta' -Headers @{ 'User-Agent' = 'portfolio-setup' }
$known = Join-Path $sshDir 'known_hosts_portfolio'
($meta.ssh_keys | ForEach-Object { "github.com $_" }) | Set-Content -Path $known -Encoding ascii

$config = Join-Path $sshDir 'config'
$already = (Test-Path $config) -and (Select-String -Path $config -Pattern '^Host github-portfolio' -Quiet)
if (-not $already) {
    $block = "`r`n# Portfolio auto-sync (added by tools/setup_github_key.ps1)`r`nHost github-portfolio`r`n    HostName github.com`r`n    User git`r`n    IdentityFile ~/.ssh/portfolio_deploy_ed25519`r`n    IdentitiesOnly yes`r`n    BatchMode yes`r`n    UserKnownHostsFile ~/.ssh/known_hosts_portfolio`r`n    StrictHostKeyChecking yes`r`n"
    Add-Content -Path $config -Value $block -Encoding ascii
}

git -C $project remote set-url origin "git@github-portfolio:$Repo.git"
Write-Host "origin is now: $(git -C $project remote get-url origin)"
Write-Host ''
Write-Host 'Public key (safe to share; add it as a deploy key with write access):'
Get-Content "$key.pub"
