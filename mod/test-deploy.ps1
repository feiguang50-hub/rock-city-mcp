# Run on Windows with Cities closed. Only disposable stub assemblies are installed.
$ErrorActionPreference = 'Stop'
$root = Join-Path ([IO.Path]::GetTempPath()) ('rockcity-test-' + [guid]::NewGuid().ToString('N'))
$mods = Join-Path $root 'Dummy Mods'
$previous = Join-Path $root 'backup-v46'
$name = 'RockCityBridge4.dll'
$deploy = Join-Path $root 'deploy.ps1'
$installed = Join-Path $mods "RockCityBridge4\$name"
$compiler = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (Get-Process Cities -ErrorAction SilentlyContinue) {throw 'Close Cities before running deployment tests'}
New-Item -ItemType Directory -Path $root -ErrorAction Stop | Out-Null
try {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'deploy.ps1') -Destination $deploy
    New-Item -ItemType Directory -Path $previous | Out-Null
    $src = Join-Path $root 'Stub.cs'
    foreach ($folder in @($root, $previous)) {
        $version = if ($folder -eq $root) { 7 } else { 6 }
        Set-Content -LiteralPath $src -Value "public class Stub { public const int Version = $version; }" -Encoding ASCII
        & $compiler /nologo /target:library "/out:$folder\$name" $src
        if ($LASTEXITCODE) { throw 'Stub compilation failed' }
    }
    & $deploy -ModsRoot $mods
    & $deploy -ModsRoot $mods -VerifyOnly
    & $deploy -ModsRoot $mods -Rollback
    if ((Get-FileHash -LiteralPath $installed).Hash -ne (Get-FileHash -LiteralPath (Join-Path $previous $name)).Hash) {
        throw 'Wrong rollback assembly'
    }
    & $deploy -ModsRoot $mods
    if (@(Get-ChildItem -LiteralPath (Split-Path $installed) -Filter '*.bak').Count -ne 2) {
        throw 'Missing backup'
    }
    Set-Content -LiteralPath $installed -Value 'unrecognized' -Encoding ASCII
    try {
        & $deploy -ModsRoot $mods
        throw 'Unknown file was accepted'
    } catch {
        if ($_.Exception.Message -notlike 'Installed DLL differs*') {throw}
    }
    if ((Get-Content -LiteralPath $installed -Raw).Trim() -ne 'unrecognized') {throw 'Unexpected overwrite'}
    Write-Output 'PASS | disposable install, verify, rollback, update, backup and refusal'
} finally {
    $resolved = (Resolve-Path -LiteralPath $root).Path
    if ((Split-Path $resolved) -eq (Resolve-Path -LiteralPath ([IO.Path]::GetTempPath())).Path.TrimEnd('\') -and
        (Split-Path $resolved -Leaf) -match '^rockcity-test-[0-9a-f]{32}$') {
        Remove-Item -LiteralPath $resolved -Recurse -Force
    }
}
