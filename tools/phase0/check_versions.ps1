$ErrorActionPreference = "Stop"

function Get-ToolStatus {
    param(
        [string] $Name,
        [string[]] $Command,
        [bool] $RequiredNow = $true
    )

    $executable = Get-Command $Command[0] -ErrorAction SilentlyContinue
    if (-not $executable) {
        return [pscustomobject]@{
            Tool = $Name
            Status = if ($RequiredNow) { "missing" } else { "missing-deferred" }
            Detail = "$($Command[0]) not found on PATH"
        }
    }

    try {
        $oldErrorActionPreference = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        $output = & $Command[0] @($Command[1..($Command.Count - 1)]) 2>&1 | Select-Object -First 2
        $ErrorActionPreference = $oldErrorActionPreference
        return [pscustomobject]@{
            Tool = $Name
            Status = "ok"
            Detail = (($output | ForEach-Object { $_.ToString() }) -join " ")
        }
    }
    catch {
        return [pscustomobject]@{
            Tool = $Name
            Status = "error"
            Detail = $_.Exception.Message
        }
    }
}

$results = @(
    Get-ToolStatus "git" @("git", "--version") $true
    Get-ToolStatus "python" @("python", "--version") $true
    Get-ToolStatus "java" @("java", "-version") $true
    Get-ToolStatus "vivado" @("vivado", "-version") $false
    Get-ToolStatus "gradle" @("gradle", "--version") $false
    Get-ToolStatus "mvn" @("mvn", "--version") $false
)

$results | Format-Table -AutoSize

$requiredMissing = $results | Where-Object { $_.Status -in @("missing", "error") }
if ($requiredMissing) {
    exit 1
}

exit 0
