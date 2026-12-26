param([switch]$Rollback,[switch]$VerifyOnly,[string]$ModsRoot="$env:LOCALAPPDATA\Colossal Order\Cities_Skylines\Addons\Mods")
$ErrorActionPreference='Stop'
$name='RockCityBridge4.dll'
$target=Join-Path (Join-Path $ModsRoot 'RockCityBridge4') $name
$old=Join-Path $PSScriptRoot "backup-v43\$name"
$new=Join-Path $PSScriptRoot $name
if ($Rollback) { $source=$old; $prior=$new } else { $source=$new; $prior=$old }
$wanted=(Get-FileHash -LiteralPath $source).Hash
if ([Reflection.AssemblyName]::GetAssemblyName($source).Name -ne 'RockCityBridge4'){throw 'Wrong DLL'}
$exists=Test-Path -LiteralPath $target
if ($exists){
    $installed=(Get-FileHash -LiteralPath $target).Hash
    if ($installed -eq $wanted){Write-Output "Verified $target $wanted";return}
    if ((!(Test-Path -LiteralPath $prior) -or $installed -ne (Get-FileHash -LiteralPath $prior).Hash) -and $installed -ne '9EA0B9BC14F437FF2C4FD896013FD0FE5E8C7EAE821A4DD8736A5B4B1EFF2BD6'){throw 'Installed DLL differs from known version. Preserve and inspect before replacing.'}
}
if ($VerifyOnly){throw 'Requested version is not installed'}
if (Get-Process Cities -ErrorAction SilentlyContinue){throw 'Close Cities before deployment'}
New-Item -ItemType Directory -Path (Split-Path $target) -Force | Out-Null
$tmp=$target+'.'+[guid]::NewGuid().ToString('N')+'.part'
try {
    Copy-Item -LiteralPath $source -Destination $tmp
    if ((Get-FileHash -LiteralPath $tmp).Hash -ne $wanted){throw 'Copy mismatch'}
    if (Get-Process Cities -ErrorAction SilentlyContinue){throw 'Game started; installation cancelled'}
    if ($exists){
        if ((Get-FileHash -LiteralPath $target).Hash -ne $installed){throw 'Another update occurred'}
        [IO.File]::Replace($tmp,$target,($target+'.'+[guid]::NewGuid().ToString('N')+'.bak'))
    }else{[IO.File]::Move($tmp,$target)}
}finally{
    if(Test-Path -LiteralPath $tmp){Remove-Item -LiteralPath $tmp}
}
if((Get-FileHash -LiteralPath $target).Hash -ne $wanted){throw 'Installed file hash mismatch'}
Write-Output "Verified $target $wanted"
