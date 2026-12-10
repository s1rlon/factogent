#Requires -Version 5.1
<#
.SYNOPSIS
    Downloads the latest factogent-api mod release from GitHub and installs it
    into a Factorio mods directory (desktop demo clients).

.DESCRIPTION
    The factogent-api RCON bridge mod is not on the Factorio mod portal, so
    "sync mods with server" cannot fetch it. This script automates the desktop
    install steps from the root README / docs/operations.md:

      1. Resolve the latest GitHub Release (default s1rlon/factogent) that
         carries a factogent-api_<version>.zip asset.
      2. Download the zip and verify its sha256 digest (when GitHub provides one).
      3. Extract the inner factogent-api_<version>/ folder into the Factorio
         mods directory (default: %APPDATA%\Factorio\mods).

    Idempotent: if the resolved version is already installed, nothing happens
    (use -Force to reinstall). Pass -Version to install a specific release
    (e.g. to match a demo host that pins an older mod version).

    After installing, enable the mod in Factorio and restart Factorio -- mods
    are not hot-reloaded. The desktop Factorio version must match the demo
    host FACTORIO_VERSION (default 2.1.25) with the Space Age expansion mods
    enabled (elevated-rails, quality, recycler, space-age).

.PARAMETER ModsDir
    Factorio mods directory. Defaults to %APPDATA%\Factorio\mods.

.PARAMETER Version
    Optional mod version to install (e.g. 0.3.9). Defaults to the latest
    release carrying a factogent-api_*.zip asset.

.PARAMETER Repo
    GitHub repository (owner/name) to fetch releases from.

.PARAMETER Force
    Reinstall even when the resolved version is already present.

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File .\install-factogent-api-mod.ps1

.EXAMPLE
    .\install-factogent-api-mod.cmd -Version 0.3.9 -Force

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\install-factogent-api-mod.ps1 -Version 0.3.9 -Force

.NOTES
    Part of factogent -- see docs/operations.md (join-and-watch demos) and
    .github/workflows/release-factogent-api.yml (what publishes the zips).

    Keep this file ASCII-only: Windows PowerShell 5.1 decodes BOM-less
    scripts as ANSI/CP1252, so UTF-8 punctuation (em-dash, smart quotes)
    can corrupt or break parsing. If non-ASCII is ever required, save with
    a UTF-8 BOM.
#>
[CmdletBinding()]
param(
    [string] $ModsDir,
    [string] $Version,
    [string] $Repo = 's1rlon/factogent',
    [switch] $Force
)

$ErrorActionPreference = 'Stop'
# 5.1: progress bar makes Invoke-WebRequest dramatically slower; TLS 1.2 is
# required by the GitHub API on old .NET defaults.
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol =
    [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

function Fail([string] $Message) {
    Write-Host "ERROR: $Message" -ForegroundColor Red
    exit 1
}

if (-not $ModsDir) {
    if (-not $env:APPDATA) {
        Fail 'Cannot resolve the Factorio mods directory (%APPDATA% is unset). Pass -ModsDir <path>.'
    }
    $ModsDir = Join-Path $env:APPDATA 'Factorio\mods'
}

try {
    # --- 1. resolve the release + asset -------------------------------------
    Write-Host "Querying GitHub releases for $Repo ..."
    $releases = Invoke-RestMethod `
        -Uri "https://api.github.com/repos/$Repo/releases?per_page=100" `
        -Headers @{ 'User-Agent' = 'factogent-install-script' }

    $matched = @()
    foreach ($r in @($releases)) {
        if ($r.draft -or $r.prerelease) { continue }
        if ($Version -and $r.tag_name -ne "factogent-api-v$Version") { continue }
        $candidate = @($r.assets | Where-Object { $_.name -like 'factogent-api_*.zip' }) |
            Select-Object -First 1
        if ($candidate) {
            $matched += [pscustomobject]@{ Release = $r; Asset = $candidate }
        }
    }
    if (-not $matched) {
        if ($Version) {
            Fail "No release 'factogent-api-v$Version' with a factogent-api_*.zip asset found in $Repo."
        }
        Fail "No release with a factogent-api_*.zip asset found in $Repo."
    }

    # With -Version the tag match is exact. Otherwise pick the highest
    # parseable version explicitly: the API list order is unreliable (the
    # observed list put recreated releases above newer ones).
    $pick = $null
    if ($Version) {
        $pick = $matched[0]
    }
    else {
        $bestVersion = $null
        foreach ($m in $matched) {
            $parsed = $null
            if ($m.Asset.name -match '^factogent-api_(.+)\.zip$' -and
                [Version]::TryParse($Matches[1], [ref] $parsed)) {
                if (-not $bestVersion -or $parsed -gt $bestVersion) {
                    $bestVersion = $parsed
                    $pick = $m
                }
            }
        }
        if (-not $pick) {
            Fail 'No release asset carries a parseable version (expected factogent-api_<version>.zip).'
        }
    }
    $release = $pick.Release
    $asset = $pick.Asset

    # Asset name defines the install folder: factogent-api_<version>.zip
    if ($asset.name -notmatch '^factogent-api_(.+)\.zip$') {
        Fail "Unexpected asset name '$($asset.name)' (expected factogent-api_<version>.zip)."
    }
    $modVersion = $Matches[1]
    # Hardening: the version string comes from the asset name and flows into
    # Join-Path / Remove-Item -Recurse. Reject anything with path separators
    # (or awkward leading characters) so the target cannot escape $ModsDir.
    if ($modVersion -notmatch '^[A-Za-z0-9][A-Za-z0-9._-]*$') {
        Fail "Unsafe version string '$modVersion' in asset name (expected factogent-api_<version>.zip)."
    }
    $modFolder = "factogent-api_$modVersion"
    $targetDir = Join-Path $ModsDir $modFolder

    Write-Host "Release        : $($release.tag_name) (published $($release.published_at))"
    Write-Host "Asset          : $($asset.name)"

    if ((Test-Path -LiteralPath $targetDir) -and -not $Force) {
        Write-Host "$modFolder is already installed at $targetDir -- nothing to do (use -Force to reinstall)."
        exit 0
    }

    # --- 2. download + verify ------------------------------------------------
    $tmpDir = Join-Path ([System.IO.Path]::GetTempPath()) ("factogent-api-" + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $tmpDir | Out-Null
    try {
        $zipPath = Join-Path $tmpDir $asset.name
        Write-Host "Downloading $($asset.browser_download_url) ..."
        Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $zipPath -UseBasicParsing

        if ($asset.digest -and $asset.digest -match '^sha256:([0-9a-fA-F]+)$') {
            $expected = $Matches[1].ToLowerInvariant()
            $actual = (Get-FileHash -Path $zipPath -Algorithm SHA256).Hash.ToLowerInvariant()
            if ($actual -ne $expected) {
                Fail "sha256 mismatch for $($asset.name): expected $expected, got $actual."
            }
            Write-Host 'sha256 verified.'
        }

        # --- 3. extract + install --------------------------------------------
        $extractDir = Join-Path $tmpDir 'extract'
        Expand-Archive -LiteralPath $zipPath -DestinationPath $extractDir -Force

        $srcDir = Join-Path $extractDir $modFolder
        if (-not (Test-Path -LiteralPath (Join-Path $srcDir 'info.json'))) {
            Fail "Unexpected release layout: no $modFolder/info.json inside $($asset.name)."
        }

        if (-not (Test-Path -LiteralPath $ModsDir)) {
            New-Item -ItemType Directory -Path $ModsDir -Force | Out-Null
            Write-Host "Created mods directory $ModsDir"
        }
        if (Test-Path -LiteralPath $targetDir) {
            Write-Host "Replacing existing $targetDir ..."
            Remove-Item -LiteralPath $targetDir -Recurse -Force
        }
        Copy-Item -Path $srcDir -Destination $targetDir -Recurse
    }
    finally {
        Remove-Item -LiteralPath $tmpDir -Recurse -Force -ErrorAction SilentlyContinue
    }

    Write-Host "Installed $modFolder -> $targetDir" -ForegroundColor Green

    # Older versions are harmless (Factorio picks the version the server
    # requires) but worth flagging for demo hygiene.
    $others = @(Get-ChildItem -LiteralPath $ModsDir -Directory -Filter 'factogent-api_*' |
            Where-Object { $_.Name -ne $modFolder })
    if ($others.Count -gt 0) {
        Write-Host "Note: other factogent-api folders present: $($others.Name -join ', ')" -ForegroundColor Yellow
        Write-Host '      Remove stale ones if the desktop should only see the version you just installed.'
    }

    Write-Host ''
    Write-Host 'Next steps:'
    Write-Host "  1. Enable the '$modFolder' mod in Factorio (mods -> Manage mods)."
    Write-Host '  2. Restart Factorio if it is running -- mods are not hot-reloaded.'
    Write-Host '  3. Desktop Factorio must match the demo host FACTORIO_VERSION'
    Write-Host '     (default 2.1.25) with Space Age expansion mods enabled.'
    Write-Host '  4. Multiplayer -> Direct connect -> <demo-host> game port.'
}
catch {
    Fail $_.Exception.Message
}
