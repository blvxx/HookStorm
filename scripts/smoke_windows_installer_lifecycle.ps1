$ErrorActionPreference = "Stop"

$repositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$projectFile = Join-Path $repositoryRoot "pyproject.toml"
$versionText = & python -c "import tomllib, sys; print(tomllib.load(open(sys.argv[1], 'rb'))['project']['version'])" $projectFile
$versionExitCode = $LASTEXITCODE
if ($versionExitCode -ne 0 -or [string]::IsNullOrWhiteSpace($versionText)) {
    throw "Could not read the HookStorm package version."
}
$version = $versionText.Trim()
$installerPath = Join-Path $repositoryRoot "dist\installer\HookStorm-Setup-$version.exe"
$installDirectory = Join-Path $env:LOCALAPPDATA "Programs\HookStorm"
$appExecutable = Join-Path $installDirectory "HookStorm.exe"

$runnerTemp = $env:RUNNER_TEMP
if ([string]::IsNullOrWhiteSpace($runnerTemp)) {
    $runnerTemp = [System.IO.Path]::GetTempPath()
}
$testRoot = Join-Path $runnerTemp ("hookstorm-installer-lifecycle-" + [guid]::NewGuid().ToString("N"))
$isolatedLocalAppData = Join-Path $testRoot "LocalAppData"
$markerPath = Join-Path (Join-Path $isolatedLocalAppData "HookStorm") "lifecycle-retention.marker"
$originalLocalAppData = $env:LOCALAPPDATA
$ownsInstallDirectory = $false

function Restore-LocalAppData {
    if ($null -eq $originalLocalAppData) {
        Remove-Item Env:LOCALAPPDATA -ErrorAction SilentlyContinue
    }
    else {
        $env:LOCALAPPDATA = $originalLocalAppData
    }
}

function Invoke-InstalledAppSmoke {
    $previousLocalAppData = $env:LOCALAPPDATA
    try {
        # The app's data root is redirected to a unique runner-temp directory.
        # Never create or clean test files in the runner account's real HookStorm data.
        $env:LOCALAPPDATA = $isolatedLocalAppData

        $versionOutput = (& $appExecutable --version 2>&1 | Out-String).Trim()
        $versionExitCode = $LASTEXITCODE
        if ($versionExitCode -ne 0 -or $versionOutput -notmatch [regex]::Escape($version)) {
            throw "Installed app --version check failed: $versionOutput"
        }
        Write-Host "Installed app version check passed: $versionOutput"

        $smokeOutput = (& $appExecutable --smoke-test 2>&1 | Out-String).Trim()
        $smokeExitCode = $LASTEXITCODE
        if ($smokeExitCode -ne 0) {
            throw "Installed app UI/download smoke test failed with exit code $smokeExitCode. Output: $smokeOutput"
        }
        Write-Host "Installed app UI/download smoke test passed."
    }
    finally {
        if ($null -eq $previousLocalAppData) {
            Remove-Item Env:LOCALAPPDATA -ErrorAction SilentlyContinue
        }
        else {
            $env:LOCALAPPDATA = $previousLocalAppData
        }
    }
}

function Invoke-Installer {
    param([Parameter(Mandatory = $true)][string]$Label)

    $originalTemp = $env:TEMP
    $originalTmp = $env:TMP
    try {
        # Inno Setup writes its standard /LOG output to TEMP. Redirect that
        # output into this test's unique directory so failures remain inspectable.
        $env:TEMP = $testRoot
        $env:TMP = $testRoot
        $arguments = @(
            "/SP-",
            "/VERYSILENT",
            "/SUPPRESSMSGBOXES",
            "/NORESTART",
            "/LOG"
        )
        $process = Start-Process -FilePath $installerPath -ArgumentList $arguments -Wait -PassThru
        $exitCode = $process.ExitCode
        Write-Host "Inno Setup $Label process exited with code $exitCode (PID $($process.Id))."
    }
    finally {
        if ($null -eq $originalTemp) {
            Remove-Item Env:TEMP -ErrorAction SilentlyContinue
        }
        else {
            $env:TEMP = $originalTemp
        }
        if ($null -eq $originalTmp) {
            Remove-Item Env:TMP -ErrorAction SilentlyContinue
        }
        else {
            $env:TMP = $originalTmp
        }
    }

    $installerLogs = @(Get-ChildItem -LiteralPath $testRoot -Filter "Setup Log*.txt" -File -ErrorAction SilentlyContinue)
    foreach ($installerLog in $installerLogs) {
        Write-Host "Inno Setup log: $($installerLog.FullName)"
    }
    if ($exitCode -ne 0) {
        foreach ($installerLog in $installerLogs) {
            Get-Content -LiteralPath $installerLog.FullName -Tail 80 | Write-Host
        }
        throw "The $Label installer pass failed with exit code $exitCode."
    }
    if (!(Test-Path $appExecutable)) {
        Write-Host "Expected executable not found: $appExecutable"
        Write-Host "Expected install directory exists: $(Test-Path $installDirectory)"
        if (Test-Path $installDirectory) {
            Write-Host "Install directory contents:"
            Get-ChildItem -LiteralPath $installDirectory -Force -Recurse -Depth 3 |
                Select-Object -First 100 FullName, Length |
                Format-Table -AutoSize | Out-String | Write-Host
        }
        foreach ($installerLog in $installerLogs) {
            Write-Host "Inno Setup log tail: $($installerLog.FullName)"
            Get-Content -LiteralPath $installerLog.FullName -Tail 120 | Write-Host
        }
        if ($installerLogs.Count -eq 0) {
            Write-Host "Inno Setup did not create its requested TEMP log. TEMP was: $testRoot"
        }
        throw "The $Label installer pass did not create $appExecutable."
    }
}

New-Item -ItemType Directory -Path $testRoot -Force | Out-Null
try {
    if (!(Test-Path $installerPath)) {
        throw "Windows installer not found: $installerPath"
    }
    if (Test-Path $installDirectory) {
        throw "Refusing to overwrite an existing HookStorm installation at $installDirectory."
    }

    # The install directory was confirmed absent immediately above, so cleanup
    # is restricted to this workflow's newly-created app installation.
    $ownsInstallDirectory = $true

    Write-Host "Installing HookStorm $version into the isolated CI runner profile."
    Invoke-Installer -Label "first-install"
    Invoke-InstalledAppSmoke

    if (!(Test-Path (Join-Path $isolatedLocalAppData "HookStorm"))) {
        throw "The desktop smoke run did not create its isolated user-data directory."
    }
    New-Item -ItemType Directory -Path (Split-Path $markerPath -Parent) -Force | Out-Null
    Set-Content -Path $markerPath -Value "user-data-survives-upgrade-and-uninstall" -Encoding utf8

    Write-Host "Running an in-place installer upgrade over the existing installation."
    Invoke-Installer -Label "upgrade"
    Invoke-InstalledAppSmoke
    if (!(Test-Path $markerPath)) {
        throw "The in-place upgrade removed the isolated user-data marker."
    }

    $uninstaller = Join-Path $installDirectory "unins000.exe"
    if (!(Test-Path $uninstaller)) {
        throw "Inno Setup uninstaller was not created: $uninstaller"
    }

    $originalTemp = $env:TEMP
    $originalTmp = $env:TMP
    try {
        # Capture the uninstaller's own Inno Setup log in this isolated test directory.
        $env:TEMP = $testRoot
        $env:TMP = $testRoot
        $uninstallArguments = @(
            "/SP-",
            "/VERYSILENT",
            "/SUPPRESSMSGBOXES",
            "/NORESTART",
            "/LOG"
        )
        $uninstallProcess = Start-Process -FilePath $uninstaller -ArgumentList $uninstallArguments -Wait -PassThru
        $uninstallExitCode = $uninstallProcess.ExitCode
        Write-Host "Inno Setup uninstaller exited with code $uninstallExitCode (PID $($uninstallProcess.Id))."
    }
    finally {
        if ($null -eq $originalTemp) {
            Remove-Item Env:TEMP -ErrorAction SilentlyContinue
        }
        else {
            $env:TEMP = $originalTemp
        }
        if ($null -eq $originalTmp) {
            Remove-Item Env:TMP -ErrorAction SilentlyContinue
        }
        else {
            $env:TMP = $originalTmp
        }
    }

    $uninstallerLogs = @(Get-ChildItem -LiteralPath $testRoot -Filter "Setup Log*.txt" -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime)
    if ($uninstallerLogs.Count -gt 0) {
        $uninstallerLog = $uninstallerLogs[-1]
        Write-Host "Inno Setup uninstaller log: $($uninstallerLog.FullName)"
        Get-Content -LiteralPath $uninstallerLog.FullName -Tail 160 | Write-Host
    }
    if ($uninstallExitCode -ne 0) {
        throw "HookStorm uninstall failed with exit code $uninstallExitCode."
    }
    if (Test-Path $appExecutable) {
        Write-Host "The application executable remains after uninstall: $appExecutable"
        Write-Host "Remaining install directory contents:"
        Get-ChildItem -LiteralPath $installDirectory -Force -Recurse -Depth 4 |
            Select-Object -First 160 FullName, Length, Attributes |
            Format-Table -AutoSize | Out-String | Write-Host
        if (Test-Path $uninstallLog) {
            Write-Host "Inno Setup uninstaller log tail:"
            Get-Content -LiteralPath $uninstallLog -Tail 180 | Write-Host
        }
        Write-Host "Processes whose names may hold desktop files:"
        Get-Process -Name "HookStorm", "QtWebEngineProcess", "unins000" -ErrorAction SilentlyContinue |
            Select-Object Id, ProcessName, Path |
            Format-Table -AutoSize | Out-String | Write-Host
        throw "The application executable remains after uninstall."
    }
    if (!(Test-Path $markerPath)) {
        throw "Uninstall removed the isolated user-data marker."
    }

    Write-Host "PASS: install, in-place upgrade, app smoke, uninstall and user-data retention."
}
finally {
    Restore-LocalAppData

    if ($ownsInstallDirectory -and (Test-Path $installDirectory)) {
        $cleanupUninstaller = Join-Path $installDirectory "unins000.exe"
        if (Test-Path $cleanupUninstaller) {
            & $cleanupUninstaller "/VERYSILENT" "/SUPPRESSMSGBOXES" "/NORESTART" 2>&1 | Write-Host
        }
        if (Test-Path $installDirectory) {
            Remove-Item -LiteralPath $installDirectory -Recurse -Force -ErrorAction SilentlyContinue
        }
    }

    if (Test-Path $testRoot) {
        Remove-Item -LiteralPath $testRoot -Recurse -Force -ErrorAction SilentlyContinue
    }
}
