$ErrorActionPreference = "Stop"

$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $repoRoot

$blockingPatterns = @(
    @{
        Name = "likely real sk token"
        Regex = "\bsk-(?!(?:local|test|updated|env|secret-should-not-leak|\.{3})(?:\b|-))[A-Za-z0-9_-]{12,}\b"
    },
    @{
        Name = "non-empty env api key assignment"
        Regex = "^\s*(?:DEEPSEEK_API_KEY|[A-Z0-9_]*API_KEY)\s*=\s*(?!\s*(?:$|#|<|your[-_]|changeme|placeholder))\S+"
    },
    @{
        Name = "non-empty quoted api key field"
        Regex = "(?i)\b(?:api[_-]?key|apiKey)\s*:\s*['""](?!(?:sk-local|sk-test|sk-updated|sk-env-ignored|sk-secret-should-not-leak|<|your_|changeme|placeholder)(?:\b|-|$))[^'""]+['""]"
    },
    @{
        Name = "non-empty quoted api key argument"
        Regex = "(?i)\b(?:api[_-]?key|apiKey)\s*=\s*['""](?!(?:sk-local|sk-test|sk-updated|sk-env-ignored|sk-secret-should-not-leak|<|your[-_]|changeme|placeholder)(?:\b|-|$))[^'""]+['""]"
    },
    @{
        Name = "private key block"
        Regex = "-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"
    }
)

$systemPromptChinese = [string]::Concat([char]0x7CFB, [char]0x7EDF, [char]0x63D0, [char]0x793A, [char]0x8BCD)

$reviewPatterns = @(
    @{
        Name = "prompt marker"
        Regex = "(?i)$([regex]::Escape($systemPromptChinese))|system prompt|systemPrompt"
    },
    @{
        Name = "local absolute path"
        Regex = "(?i)\b[A-Z]:\\"
    }
)

$excludedPathPrefixes = @(
    ".git/",
    "node_modules/",
    "dist/",
    "dist-ssr/",
    "backend/.venv/",
    "backend/.pytest_cache/",
    ".pytest_cache/",
    "__pycache__/",
    ".playwright-cli/",
    ".codex/",
    ".claude/",
    "logs/",
    "work/",
    "output/",
    "outputs/",
    "private/",
    "secrets/"
)

function Test-IsGitRepository {
    try {
        $result = & git rev-parse --is-inside-work-tree 2>$null
        return $LASTEXITCODE -eq 0 -and $result -eq "true"
    }
    catch {
        return $false
    }
}

function Convert-ToRepoPath([string]$path) {
    return $path.Replace("\", "/").TrimStart("./")
}

function Test-IsExcluded([string]$repoPath) {
    $normalized = Convert-ToRepoPath $repoPath
    if ($normalized -match "(^|/)(__pycache__|\.pytest_cache|\.venv)(/|$)") {
        return $true
    }

    foreach ($prefix in $excludedPathPrefixes) {
        if ($normalized.StartsWith($prefix, [System.StringComparison]::OrdinalIgnoreCase)) {
            return $true
        }
    }
    return $false
}

function Get-ScanFiles {
    if ((Get-Command git -ErrorAction SilentlyContinue) -and (Test-IsGitRepository)) {
        $gitFiles = git ls-files --cached --others --exclude-standard
        return $gitFiles | Where-Object { $_ -and -not (Test-IsExcluded $_) }
    }

    return Get-ChildItem -File -Recurse -Force |
        ForEach-Object {
            $relativePath = Resolve-Path -LiteralPath $_.FullName -Relative
            Convert-ToRepoPath $relativePath
        } |
        Where-Object { $_ -and -not (Test-IsExcluded $_) }
}

function Add-MatchResult($results, [string]$kind, [string]$ruleName, [string]$filePath, [int]$lineNumber) {
    $results.Add([PSCustomObject]@{
        Kind = $kind
        Rule = $ruleName
        File = $filePath
        Line = $lineNumber
    }) | Out-Null
}

$blockingResults = [System.Collections.Generic.List[object]]::new()
$reviewResults = [System.Collections.Generic.List[object]]::new()
$files = @(Get-ScanFiles)

foreach ($file in $files) {
    $literalPath = Join-Path $repoRoot $file
    if (-not (Test-Path -LiteralPath $literalPath -PathType Leaf)) {
        continue
    }

    try {
        $lines = Get-Content -LiteralPath $literalPath -Encoding UTF8 -ErrorAction Stop
    }
    catch {
        Write-Warning "Skipped unreadable file: $file"
        continue
    }

    for ($i = 0; $i -lt $lines.Count; $i++) {
        $line = [string]$lines[$i]
        $lineNumber = $i + 1

        foreach ($pattern in $blockingPatterns) {
            if ([regex]::IsMatch($line, $pattern.Regex)) {
                Add-MatchResult $blockingResults "blocking" $pattern.Name $file $lineNumber
            }
        }

        foreach ($pattern in $reviewPatterns) {
            if ([regex]::IsMatch($line, $pattern.Regex)) {
                Add-MatchResult $reviewResults "review" $pattern.Name $file $lineNumber
            }
        }
    }
}

if ($blockingResults.Count -gt 0) {
    Write-Host "Blocking secret findings:" -ForegroundColor Red
    $blockingResults | Sort-Object File, Line, Rule | Format-Table Kind, Rule, File, Line -AutoSize
    Write-Host "Fix blocking findings before committing or pushing." -ForegroundColor Red
    exit 1
}

Write-Host "No blocking secret findings." -ForegroundColor Green

if ($reviewResults.Count -gt 0) {
    Write-Host ""
    Write-Host "Manual review markers:" -ForegroundColor Yellow
    $reviewResults |
        Group-Object File, Rule |
        Sort-Object Name |
        ForEach-Object {
            $firstLine = ($_.Group | Sort-Object Line | Select-Object -First 1).Line
            [PSCustomObject]@{
                Rule = $_.Group[0].Rule
                File = $_.Group[0].File
                Count = $_.Count
                FirstLine = $firstLine
            }
        } |
        Format-Table Rule, File, Count, FirstLine -AutoSize
    Write-Host "Review these markers manually before public upload." -ForegroundColor Yellow
}

exit 0
