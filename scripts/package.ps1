<#
.SYNOPSIS
    Builds a clean distribution zip archive of the Homingo backend in the PARENT directory.
.DESCRIPTION
    Packages all source files into the parent directory (never inside the project root)
    while excluding virtual environments (.venv), git repository (.git), SQLite databases (*.db),
    environment secrets (.env), audio files (*.wav), bytecode/test caches
    (__pycache__, .pytest_cache, .ruff_cache), and previous zip files.
    Verifies archive entries and alerts if size exceeds 20 MB or if any .env is included.
#>

[CmdletBinding()]
param(
    [string]$OutputFile = "Homingo_backend.zip"
)

$ErrorActionPreference = "Stop"

$RootDir = (Resolve-Path "$PSScriptRoot\..").Path
$ParentDir = (Resolve-Path "$RootDir\..").Path
$ZipPath = Join-Path $ParentDir $OutputFile

if (Test-Path $ZipPath) {
    Remove-Item $ZipPath -Force
}

Write-Host "Creating distribution archive at $ZipPath (parent directory)..." -ForegroundColor Cyan
Write-Host "Source directory: $RootDir" -ForegroundColor Gray

# Gather all files excluding unwanted patterns
$AllFiles = Get-ChildItem -Path $RootDir -Recurse -File | Where-Object {
    $rel = $_.FullName.Substring($RootDir.Length).TrimStart("\/")
    
    # Exclude directories (.venv, .git, caches)
    if ($rel -match '^(?:\.venv|venv|ENV|env|\.git|\.pytest_cache|\.ruff_cache|__pycache__)[\\/]') { return $false }
    if ($rel -match '[\\/](?:__pycache__|\.pytest_cache|\.ruff_cache)[\\/]') { return $false }
    
    # Exclude file patterns (*.db, *.wav, *.zip, .env, bytecode)
    if ($_.Name -match '\.(?:db|sqlite|sqlite3|pyc|pyo|zip|wav|mp3|m4a)$') { return $false }
    if ($_.Name -eq ".env" -or $_.Name -match '^\.env(?:\..*)?$') { return $false }

    return $true
}

Write-Host "Found $($AllFiles.Count) files to package." -ForegroundColor Green

# Add assembly for zip compression
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

$ZipArchive = [System.IO.Compression.ZipFile]::Open($ZipPath, [System.IO.Compression.ZipArchiveMode]::Create)

try {
    foreach ($file in $AllFiles) {
        $relPath = $file.FullName.Substring($RootDir.Length + 1).Replace("\", "/")
        [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
            $ZipArchive,
            $file.FullName,
            $relPath,
            [System.IO.Compression.CompressionLevel]::Optimal
        ) | Out-Null
    }
}
finally {
    $ZipArchive.Dispose()
}

# Inspect archive entries to verify no .env file was included
$ReadArchive = [System.IO.Compression.ZipFile]::OpenRead($ZipPath)
$hasEnv = $false
$envEntries = @()
try {
    foreach ($entry in $ReadArchive.Entries) {
        if ($entry.Name -eq ".env" -or $entry.FullName -match '(?i)(?:^|[\\/])\.env$') {
            $hasEnv = $true
            $envEntries += $entry.FullName
        }
    }
}
finally {
    $ReadArchive.Dispose()
}

$ZipItem = Get-Item $ZipPath
$SizeMB = [math]::Round($ZipItem.Length / 1MB, 2)
$SizeKB = [math]::Round($ZipItem.Length / 1KB, 2)

Write-Host "Archive location: $ZipPath" -ForegroundColor Cyan
Write-Host "Successfully built $OutputFile ($SizeMB MB / $SizeKB KB)" -ForegroundColor Green

if ($hasEnv) {
    Write-Host "WARNING: Archive contains forbidden .env file(s): $($envEntries -join ', ')!" -ForegroundColor Red
} else {
    Write-Host "Verified: Archive contains zero .env secret files." -ForegroundColor Green
}

if ($SizeMB -gt 20) {
    Write-Host "WARNING: Archive size ($SizeMB MB) exceeds 20 MB threshold!" -ForegroundColor Yellow
} else {
    Write-Host "Verified: Archive size ($SizeMB MB) is well within 20 MB threshold." -ForegroundColor Green
}
