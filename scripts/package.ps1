<#
.SYNOPSIS
    Builds a clean distribution zip archive of the Homingo backend.
.DESCRIPTION
    Packages all source files while excluding virtual environments (.venv),
    git repository (.git), SQLite databases (*.db), environment secrets (.env),
    bytecode/test caches (__pycache__, .pytest_cache, .ruff_cache), and previous zip files.
#>

[CmdletBinding()]
param(
    [string]$OutputFile = "Homingo_backend.zip"
)

$ErrorActionPreference = "Stop"

$RootDir = Resolve-Path "$PSScriptRoot\.."
$ZipPath = Join-Path $RootDir $OutputFile

if (Test-Path $ZipPath) {
    Remove-Item $ZipPath -Force
}

Write-Host "Creating archive at $ZipPath from $RootDir..." -ForegroundColor Cyan

# Gather all files excluding unwanted patterns
$AllFiles = Get-ChildItem -Path $RootDir -Recurse -File | Where-Object {
    $rel = $_.FullName.Substring($RootDir.Path.Length).TrimStart("\/")
    
    # Exclude directories
    if ($rel -match '^(?:\.venv|venv|ENV|env|\.git|\.pytest_cache|\.ruff_cache|__pycache__)[\\/]') { return $false }
    if ($rel -match '[\\/](?:__pycache__|\.pytest_cache|\.ruff_cache)[\\/]') { return $false }
    
    # Exclude file patterns
    if ($_.Name -match '\.(?:db|sqlite|sqlite3|pyc|pyo|zip)$') { return $false }
    if ($_.Name -eq ".env") { return $false }

    return $true
}

Write-Host "Found $($AllFiles.Count) files to package." -ForegroundColor Green

# Add assembly for zip compression
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

$ZipArchive = [System.IO.Compression.ZipFile]::Open($ZipPath, [System.IO.Compression.ZipArchiveMode]::Create)

try {
    foreach ($file in $AllFiles) {
        $relPath = $file.FullName.Substring($RootDir.Path.Length + 1).Replace("\", "/")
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

$ZipItem = Get-Item $ZipPath
$SizeMB = [math]::Round($ZipItem.Length / 1MB, 2)
$SizeKB = [math]::Round($ZipItem.Length / 1KB, 2)

Write-Host "Successfully built $OutputFile ($SizeMB MB / $SizeKB KB)" -ForegroundColor Green
