# video-sense setup for Windows: finds a system Python and runs setup.py
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
foreach ($p in @("py", "python3", "python")) {
    if (Get-Command $p -ErrorAction SilentlyContinue) {
        & $p "$here\setup.py" @args
        exit $LASTEXITCODE
    }
}
Write-Error "Python 3.9+ not found. Install it from python.org or: winget install Python.Python.3.12"
exit 1
