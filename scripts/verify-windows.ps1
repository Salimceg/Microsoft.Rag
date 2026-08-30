[CmdletBinding()]
param(
    [switch]$SkipInstall,
    [string]$ArtifactRoot = "evaluation/windows"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$isWindowsHost = [System.Environment]::OSVersion.Platform -eq [System.PlatformID]::Win32NT
if (-not $isWindowsHost) {
    throw "This verification must run on Windows. macOS/Linux results do not validate WinML."
}

Set-Location $projectRoot
$timestamp = (Get-Date).ToUniversalTime().ToString("yyyyMMdd-HHmmssZ")
$artifactBase = Join-Path $projectRoot $ArtifactRoot
$artifactDir = Join-Path $artifactBase $timestamp
New-Item -ItemType Directory -Path $artifactDir -Force | Out-Null

$venvDir = Join-Path $projectRoot ".venv-winml"
$venvPython = Join-Path $venvDir "Scripts\python.exe"
$databasePath = Join-Path $artifactDir "rag-windows.db"
$summaryPath = Join-Path $artifactDir "summary.json"
$reportPath = Join-Path $artifactDir "report.md"
$script:stepResults = @()
$environmentInfo = $null
$databaseInfo = $null
$failureMessage = $null

function Invoke-RagStep {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $true)][string[]]$Arguments,
        [Parameter(Mandatory = $true)][string[]]$ExpectedPatterns
    )

    $started = Get-Date
    $logPath = Join-Path $artifactDir ("{0}.log" -f $Name)
    $status = "passed"
    $errorText = $null
    $exitCode = -1

    Write-Host ""
    Write-Host ("=== {0} ===" -f $Name.ToUpperInvariant())
    try {
        $commandOutput = @()
        & $venvPython @Arguments 2>&1 |
            Tee-Object -Variable commandOutput |
            Out-Host
        $exitCode = $LASTEXITCODE
        $output = ($commandOutput | Out-String)
        [System.IO.File]::WriteAllText(
            $logPath,
            $output,
            (New-Object System.Text.UTF8Encoding($true))
        )

        if ($exitCode -ne 0) {
            throw ("Command exited with code {0}." -f $exitCode)
        }
        foreach ($pattern in $ExpectedPatterns) {
            if ($output -notmatch [regex]::Escape($pattern)) {
                throw ("Expected evidence was not found in output: {0}" -f $pattern)
            }
        }
    }
    catch {
        $status = "failed"
        $errorText = $_.Exception.Message
        throw
    }
    finally {
        $duration = ((Get-Date) - $started).TotalSeconds
        $script:stepResults += [ordered]@{
            name = $Name
            status = $status
            exit_code = $exitCode
            duration_seconds = [math]::Round($duration, 3)
            log = (Split-Path -Leaf $logPath)
            error = $errorText
        }
    }
}

try {
    $launcher = Get-Command py -ErrorAction SilentlyContinue
    if ($null -ne $launcher) {
        $basePython = $launcher.Source
        $basePythonArgs = @("-3.11")
    }
    else {
        $launcher = Get-Command python -ErrorAction SilentlyContinue
        if ($null -eq $launcher) {
            throw "Python 3.11+ was not found. Install it and rerun this script."
        }
        $basePython = $launcher.Source
        $basePythonArgs = @()
    }

    & $basePython @basePythonArgs -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)"
    if ($LASTEXITCODE -ne 0) {
        throw "Python 3.11 or newer is required."
    }

    if (-not (Test-Path $venvPython)) {
        Write-Host "Creating isolated Windows environment: $venvDir"
        & $basePython @basePythonArgs -m venv $venvDir
        if ($LASTEXITCODE -ne 0) {
            throw "Could not create the Windows virtual environment."
        }
    }

    if (-not $SkipInstall) {
        Write-Host "Installing Windows dependencies from requirements.txt..."
        & $venvPython -m pip install --upgrade pip
        if ($LASTEXITCODE -ne 0) {
            throw "pip upgrade failed."
        }
        & $venvPython -m pip install -r (Join-Path $projectRoot "requirements.txt")
        if ($LASTEXITCODE -ne 0) {
            throw "Dependency installation failed."
        }
    }

    $packageProbe = "import importlib.metadata as m,json,platform; p={d.metadata['Name'].lower().replace('_','-'):d.version for d in m.distributions() if d.metadata['Name']}; print(json.dumps({'os':platform.platform(),'python':platform.python_version(),'winml':p.get('foundry-local-sdk-winml'),'standard':p.get('foundry-local-sdk')}))"
    $pythonEnvironment = (& $venvPython -c $packageProbe | Out-String).Trim() | ConvertFrom-Json
    if ([string]::IsNullOrWhiteSpace($pythonEnvironment.winml)) {
        throw "foundry-local-sdk-winml is not installed in .venv-winml."
    }
    if (-not [string]::IsNullOrWhiteSpace($pythonEnvironment.standard)) {
        throw "foundry-local-sdk and foundry-local-sdk-winml are both installed. Remove the standard package from .venv-winml."
    }

    $windowsOs = Get-CimInstance Win32_OperatingSystem
    $gpuNames = @(Get-CimInstance Win32_VideoController | ForEach-Object { $_.Name })
    $environmentInfo = [ordered]@{
        os = $pythonEnvironment.os
        computer_name = $env:COMPUTERNAME
        windows_edition = $windowsOs.Caption
        windows_version = $windowsOs.Version
        windows_build = $windowsOs.BuildNumber
        gpu = $gpuNames
        python = $pythonEnvironment.python
        winml = $pythonEnvironment.winml
        standard_sdk = $pythonEnvironment.standard
    }

    Write-Host ("Windows: {0}" -f $environmentInfo.os)
    Write-Host ("Python: {0}" -f $environmentInfo.python)
    Write-Host ("foundry-local-sdk-winml: {0}" -f $environmentInfo.winml)

    $question = "What action is required when a gas leak reading exceeds 20% LEL?"
    Invoke-RagStep -Name "ingest" -Arguments @(
        "main.py", "--db", $databasePath,
        "ingest", "--docs", (Join-Path $projectRoot "local-rag\docs")
    ) -ExpectedPatterns @("SQLite:")

    $dbProbe = "import json,sqlite3,sys; c=sqlite3.connect(sys.argv[1]); print(json.dumps({'documents':c.execute('select count(distinct source) from chunks').fetchone()[0],'chunks':c.execute('select count(*) from chunks').fetchone()[0],'dimensions':c.execute('select max(embedding_dimensions) from chunks').fetchone()[0]}))"
    $databaseInfo = (& $venvPython -c $dbProbe $databasePath | Out-String).Trim() | ConvertFrom-Json
    if ($databaseInfo.documents -lt 1 -or $databaseInfo.chunks -lt 1 -or $databaseInfo.dimensions -lt 1) {
        throw "Ingest completed without a populated vector database."
    }

    Invoke-RagStep -Name "search" -Arguments @(
        "main.py", "--db", $databasePath,
        "search", $question, "--top-k", "3"
    ) -ExpectedPatterns @("01-gas-leak-detection.md")

    Invoke-RagStep -Name "chat" -Arguments @(
        "main.py", "--db", $databasePath,
        "chat", "--question", $question, "--top-k", "3"
    ) -ExpectedPatterns @("01-gas-leak-detection.md", "Getirilen kaynaklar:")
}
catch {
    $failureMessage = $_.Exception.Message
    Write-Host ("Verification error: {0}" -f $failureMessage) -ForegroundColor Red
}
finally {
    $failedStepCount = @(
        $script:stepResults | Where-Object { $_.status -ne "passed" }
    ).Count
    $passed = (
        ($null -eq $failureMessage) -and
        ($script:stepResults.Count -eq 3) -and
        ($failedStepCount -eq 0)
    )

    $summary = [ordered]@{
        schema_version = 1
        verified_at_utc = (Get-Date).ToUniversalTime().ToString("o")
        passed = $passed
        host = $environmentInfo
        database = $databaseInfo
        steps = $script:stepResults
        failure = $failureMessage
    }
    $summary | ConvertTo-Json -Depth 8 | Set-Content -Path $summaryPath -Encoding UTF8

    $statusText = if ($passed) { "PASS" } else { "FAIL" }
    $hostOs = if ($null -ne $environmentInfo) { $environmentInfo.os } else { "unavailable" }
    $pythonVersion = if ($null -ne $environmentInfo) { $environmentInfo.python } else { "unavailable" }
    $winmlVersion = if ($null -ne $environmentInfo) { $environmentInfo.winml } else { "unavailable" }
    $documentCount = if ($null -ne $databaseInfo) { $databaseInfo.documents } else { 0 }
    $chunkCount = if ($null -ne $databaseInfo) { $databaseInfo.chunks } else { 0 }
    $dimensions = if ($null -ne $databaseInfo) { $databaseInfo.dimensions } else { 0 }
    $reportLines = @(
        "# Windows / WinML Verification",
        "",
        "- Result: **$statusText**",
        "- Verified at (UTC): $($summary.verified_at_utc)",
        "- Host: $hostOs",
        "- Python: $pythonVersion",
        "- WinML SDK: $winmlVersion",
        "- Documents: $documentCount",
        "- Chunks: $chunkCount",
        "- Embedding dimensions: $dimensions",
        "",
        "| Test | Result | Exit code | Seconds | Evidence |",
        "|---|---:|---:|---:|---|"
    )
    foreach ($step in $script:stepResults) {
        $reportLines += "| $($step.name) | $($step.status) | $($step.exit_code) | $($step.duration_seconds) | $($step.log) |"
    }
    if ($null -ne $failureMessage) {
        $reportLines += ""
        $reportLines += "Failure: $failureMessage"
    }
    $reportLines | Set-Content -Path $reportPath -Encoding UTF8

    Write-Host ""
    Write-Host ("Verification result: {0}" -f $statusText)
    Write-Host ("Report: {0}" -f $reportPath)
    Write-Host ("JSON: {0}" -f $summaryPath)
}

if ($null -ne $failureMessage) {
    exit 1
}
exit 0
