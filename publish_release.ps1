[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [string]$Version,

    [Parameter(Mandatory = $false, Position = 1)]
    [string]$Notes = "",

    [switch]$DryRun,
    [switch]$SkipBuild
)

$ErrorActionPreference = "Stop"

function Refresh-ToolPath {
    $machinePath = [System.Environment]::GetEnvironmentVariable("PATH", "Machine")
    $userPath = [System.Environment]::GetEnvironmentVariable("PATH", "User")
    $extra = @("C:\Program Files\Git\cmd", "C:\Program Files\GitHub CLI")
    $env:PATH = (@($machinePath, $userPath) + $extra | Where-Object { $_ }) -join ";"
}

Refresh-ToolPath

$CleanVersion = $Version.Trim() -replace '^[vV]', ''
if ($CleanVersion -notmatch '^\d+\.\d+\.\d+$') {
    Write-Error "Format de version invalide '$Version'. Utilisez X.Y.Z (ex: 1.1.0)."
    exit 1
}

$Tag = "v$CleanVersion"
if ([string]::IsNullOrWhiteSpace($Notes)) {
    $Notes = "Mise a jour GMT Studio $Tag"
}

$DevDir = $PSScriptRoot
$RepoDir = "F:\GMT\gmt-studio-github"
$RepoSlug = "Emmanuel-le-geek/gmt-studio"
$VersionFile = Join-Path $DevDir "core\version.py"
$InstallerIss = Join-Path $DevDir "installer.iss"
$BuildBat = Join-Path $DevDir "build.bat"
$SetupExe = Join-Path $DevDir "output\Setup_GMT_Studio.exe"

Write-Host "============================================================"
Write-Host "  GMT STUDIO - Publication automatique $Tag"
Write-Host "============================================================"
Write-Host "Dossier dev  : $DevDir"
Write-Host "Depot Git    : $RepoDir ($RepoSlug)"
Write-Host "Version      : $CleanVersion (tag $Tag)"
Write-Host "Notes        : $Notes"
if ($DryRun) {
    Write-Host "Mode         : DRY-RUN (aucune modification ne sera appliquee)"
}
Write-Host ""

# 1. Verification des outils et dossiers
$gitCmd = Get-Command git -ErrorAction SilentlyContinue
$ghCmd = Get-Command gh -ErrorAction SilentlyContinue
if (-not $gitCmd) {
    Write-Error "git est introuvable dans le PATH."
    exit 1
}
if (-not $ghCmd) {
    Write-Error "gh (GitHub CLI) est introuvable dans le PATH."
    exit 1
}
if (-not (Test-Path (Join-Path $RepoDir ".git"))) {
    Write-Error "Depot Git introuvable dans $RepoDir."
    exit 1
}
if (-not (Test-Path $VersionFile)) {
    Write-Error "Fichier introuvable : $VersionFile"
    exit 1
}

# 2. Garde-fous pour ne jamais ecraser une release existante
$existingLocalTag = (git -C $RepoDir tag -l $Tag 2>$null)
if ($existingLocalTag) {
    Write-Error "Le tag $Tag existe deja localement dans $RepoDir. Choisissez un nouveau numero de version."
    exit 1
}

$prevEap = $ErrorActionPreference
$ErrorActionPreference = "Continue"
$null = & gh auth status 2>&1
$isAuthed = ($LASTEXITCODE -eq 0)
$ErrorActionPreference = $prevEap

if (-not $isAuthed) {
    if ($DryRun) {
        Write-Warning "gh n'est pas encore authentifie (gh auth login requis avant une vraie publication)."
    } else {
        Write-Error "gh n'est pas connecte a GitHub. Executez d'abord : gh auth login"
        exit 1
    }
}

if ($isAuthed) {
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    $null = & gh release view $Tag --repo $RepoSlug 2>&1
    $releaseExists = ($LASTEXITCODE -eq 0)
    $ErrorActionPreference = $prevEap
    if ($releaseExists) {
        Write-Error "La release $Tag existe deja sur GitHub ($RepoSlug). Choisissez un nouveau numero de version."
        exit 1
    }
}

if ($DryRun) {
    Write-Host "[DRY-RUN 1/5] Mettrait a jour APP_VERSION='$CleanVersion' dans core\version.py et installer.iss"
    if ($SkipBuild) {
        Write-Host "[DRY-RUN 2/5] Sauterait build.bat (--SkipBuild) et verifierait $SetupExe"
    } else {
        Write-Host "[DRY-RUN 2/5] Executerait build.bat --no-pause (PyInstaller + build_setup.bat) -> $SetupExe"
    }
    Write-Host "[DRY-RUN 3/5] Synchroniserait $DevDir -> $RepoDir (hors build, dist, output, __pycache__, *.spec, *.exe, *.dmg)"
    Write-Host "[DRY-RUN 4/5] Executerait git add/commit ('Release $Tag'), git push origin main, git tag $Tag, git push origin $Tag"
    Write-Host "[DRY-RUN 5/5] Executerait gh release create $Tag '$SetupExe' --repo $RepoSlug --title 'GMT Studio $Tag'"
    Write-Host ""
    Write-Host "DRY-RUN TERMINE : Tout est pret, aucune modification effectuee."
    exit 0
}

# 3. Mise a jour de la version (UTF-8 sans BOM)
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

Write-Host "[1/5] Mise a jour de la version ($CleanVersion)..."
$versionContent = [System.IO.File]::ReadAllText($VersionFile, [System.Text.Encoding]::UTF8)
$updatedVersionContent = [regex]::Replace($versionContent, 'APP_VERSION\s*=\s*"[^"]*"', "APP_VERSION = `"$CleanVersion`"")
if ($updatedVersionContent -eq $versionContent -and $versionContent -notmatch [regex]::Escape("APP_VERSION = `"$CleanVersion`"")) {
    Write-Error "Impossible de mettre a jour APP_VERSION dans $VersionFile."
    exit 1
}
[System.IO.File]::WriteAllText($VersionFile, $updatedVersionContent, $utf8NoBom)

if (Test-Path $InstallerIss) {
    $issContent = [System.IO.File]::ReadAllText($InstallerIss, [System.Text.Encoding]::UTF8)
    $issContent = [regex]::Replace($issContent, '(?m)^AppVersion=.*$', "AppVersion=$CleanVersion")
    $issContent = [regex]::Replace($issContent, '(?m)^AppVerName=.*$', "AppVerName=GMT Studio $CleanVersion")
    [System.IO.File]::WriteAllText($InstallerIss, $issContent, $utf8NoBom)
}

# 4. Recompilation Windows (EXE + Setup_GMT_Studio.exe via build.bat -> build_setup.bat)
if (-not $SkipBuild) {
    Write-Host "[2/5] Recompilation de GMT_Studio.exe et Setup_GMT_Studio.exe..."
    Stop-Process -Name "GMT_Studio" -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 300
    & $BuildBat --no-pause
    if ($LASTEXITCODE -ne 0) {
        Write-Error "La compilation (build.bat / build_setup.bat) a echoue."
        exit $LASTEXITCODE
    }
} else {
    Write-Host "[2/5] Compilation ignoree (-SkipBuild)."
}

if (-not (Test-Path $SetupExe)) {
    Write-Error "Installeur introuvable : $SetupExe"
    exit 1
}
$peBytes = [System.IO.File]::ReadAllBytes($SetupExe)[0..1]
if ([System.Text.Encoding]::ASCII.GetString($peBytes) -ne "MZ") {
    Write-Error "$SetupExe n'est pas un executable Windows valide."
    exit 1
}
$setupInfo = Get-Item $SetupExe
Write-Host "Installeur valide : $($setupInfo.FullName) ($($setupInfo.Length) octets)"

# 5. Synchronisation vers le depot Git local
Write-Host "[3/5] Synchronisation des fichiers propres vers $RepoDir..."
& robocopy $DevDir $RepoDir /MIR `
    /XD ".git" "build" "dist" "output" "release_assets" "dmg_staging" "__pycache__" ".venv" "venv" "env" ".pytest_cache" ".mypy_cache" ".vscode" ".idea" `
    /XF "*.spec" "*.exe" "*.dmg" "*.rar" "*.zip" "*.7z" "*.pyc" "*.pyo" "*.log" "Thumbs.db" ".DS_Store" "gmt_studio.icns" `
    /NFL /NDL /NJH /NJS /NP
if ($LASTEXITCODE -ge 8) {
    Write-Error "Erreur robocopy (code $LASTEXITCODE)."
    exit $LASTEXITCODE
}

# 6. Commit, Push et Tag Git
Write-Host "[4/5] Envoi du code et du tag $Tag sur GitHub..."
git -C $RepoDir checkout main
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

git -C $RepoDir add -A
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

git -C $RepoDir diff --cached --quiet
if ($LASTEXITCODE -ne 0) {
    git -C $RepoDir commit -m "Release $Tag"
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} else {
    Write-Host "[INFO] Aucun changement de fichier a commiter ; creation du tag sur HEAD."
}

git -C $RepoDir push origin main
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

git -C $RepoDir tag -a $Tag -m "Release $Tag"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

git -C $RepoDir push origin $Tag
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

# 7. Creation de la GitHub Release + piece jointe Setup_GMT_Studio.exe
Write-Host "[5/5] Creation de la GitHub Release $Tag avec Setup_GMT_Studio.exe..."
gh release create $Tag "$SetupExe" --repo $RepoSlug --title "GMT Studio $Tag" --notes "$Notes"
if ($LASTEXITCODE -ne 0) {
    Write-Error "Echec de creation de la release GitHub $Tag."
    exit $LASTEXITCODE
}

Write-Host ""
Write-Host "============================================================"
Write-Host "  SUCCES : Release $Tag publiee !"
Write-Host "  URL : https://github.com/$RepoSlug/releases/tag/$Tag"
Write-Host "  GitHub Actions compile automatiquement les .dmg macOS."
Write-Host "============================================================"
exit 0
