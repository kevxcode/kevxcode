# Dynamic launcher for daily_refresh.py (finds Python 3 at runtime).
# Used by OpenCode automation so Python upgrades/paths do not break the job.

$scriptPath = Join-Path $PSScriptRoot 'daily_refresh.py'
if (-not (Test-Path -LiteralPath $scriptPath)) {
    [Console]::Error.WriteLine("ERROR: daily_refresh.py not found next to this script: $scriptPath")
    exit 1
}

$env:PYTHONIOENCODING = 'utf-8'

function Test-PythonCandidate {
    param(
        [string]$Exe,
        [string[]]$Prefix = @()
    )
    try {
        $output = & $Exe @Prefix -c "import sys; print(sys.version_info[0])" 2>$null
        if ($LASTEXITCODE -ne 0) { return $false }
        return ((($output | Out-String).Trim()) -eq '3')
    } catch {
        return $false
    }
}

$candidates = @()

if ($env:PYTHON_EXE) {
    $candidates += @{ Exe = $env:PYTHON_EXE; Prefix = @() }
}

foreach ($name in @('python.exe', 'python')) {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($cmd) {
        $exe = $cmd.Source
        if (-not $exe) { $exe = $cmd.Path }
        if ($exe) { $candidates += @{ Exe = $exe; Prefix = @() } }
    }
}

foreach ($name in @('py.exe', 'py')) {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($cmd) {
        $exe = $cmd.Source
        if (-not $exe) { $exe = $cmd.Path }
        if ($exe) { $candidates += @{ Exe = $exe; Prefix = @('-3') } }
    }
}

$roots = @()
if ($env:LOCALAPPDATA) { $roots += (Join-Path $env:LOCALAPPDATA 'Programs\Python') }
if ($env:ProgramFiles) { $roots += (Join-Path $env:ProgramFiles 'Python') }
if (${env:ProgramFiles(x86)}) { $roots += (Join-Path ${env:ProgramFiles(x86)} 'Python') }

foreach ($root in $roots) {
    if (Test-Path -LiteralPath $root) {
        $dirs = @(Get-ChildItem -LiteralPath $root -Directory -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -like 'Python*' } |
            Sort-Object Name -Descending)
        foreach ($dir in $dirs) {
            $exe = Join-Path $dir.FullName 'python.exe'
            if (Test-Path -LiteralPath $exe) {
                $candidates += @{ Exe = $exe; Prefix = @() }
            }
        }
    }
}

foreach ($candidate in $candidates) {
    $exe = $candidate.Exe
    [string[]]$prefix = $candidate.Prefix
    if (Test-PythonCandidate -Exe $exe -Prefix $prefix) {
        Write-Host "Python interpreter: $exe"
        & $exe @prefix $scriptPath
        exit $LASTEXITCODE
    }
}

[Console]::Error.WriteLine("ERROR: no working Python 3 interpreter found. Install Python 3 or set PYTHON_EXE.")
exit 1
