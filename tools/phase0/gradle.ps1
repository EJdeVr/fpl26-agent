$ErrorActionPreference = "Stop"

$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$gradleBat = "C:\THESIS\tools\gradle-9.5.0\bin\gradle.bat"

if (-not (Test-Path $gradleBat)) {
    throw "Gradle is not installed at $gradleBat"
}

$gradleHome = Join-Path $repoRoot ".gradle"
$tmpDir = Join-Path $repoRoot ".tmp"
New-Item -ItemType Directory -Force -Path $gradleHome, $tmpDir | Out-Null

$env:GRADLE_USER_HOME = $gradleHome
$env:GRADLE_OPTS = "-Djava.io.tmpdir=$tmpDir"

& $gradleBat @args
exit $LASTEXITCODE
