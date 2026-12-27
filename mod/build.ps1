param([string]$Game=$env:CITIES_SKYLINES_DIR,[switch]$Install)
$ErrorActionPreference='Stop'
if (!$Game) {throw "Specify -Game with your Cities_Skylines installation directory"}
$m=Join-Path $Game 'Cities_Data\Managed'
if (!(Test-Path -LiteralPath (Join-Path $m "ICities.dll"))) {throw "Game assemblies missing"}
$csc="$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$refs='mscorlib','System','System.Core','ICities','ColossalManaged','UnityEngine','Assembly-CSharp' | ForEach-Object {"/reference:$m\$_.dll"}
$out=Join-Path $PSScriptRoot 'RockCityBridge4.dll'
& $csc /nologo /noconfig /nostdlib+ /target:library /optimize+ "/out:$out" @refs "$PSScriptRoot\Bridge.cs" "$PSScriptRoot\Construction.cs" "$PSScriptRoot\Services.cs" "$PSScriptRoot\Operations.cs" "$PSScriptRoot\Transit.cs" "$PSScriptRoot\Fast.cs" "$PSScriptRoot\WasteWater.cs" "$PSScriptRoot\RoadEdit.cs" "$PSScriptRoot\Maintenance.cs" "$PSScriptRoot\Motion.cs"
if ($LASTEXITCODE) { throw 'Build failed' }
if ($Install) { & "$PSScriptRoot\deploy.ps1" }
