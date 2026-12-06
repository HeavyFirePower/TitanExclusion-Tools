#requires -Version 5.1
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$addon = 'te_blender_pipeline'
$source = Join-Path $PSScriptRoot $addon
$shared = Join-Path (Split-Path -Parent $PSScriptRoot) 'Shared'
$output = Join-Path $PSScriptRoot "$addon.zip"
$temp = Join-Path $PSScriptRoot ([IO.Path]::GetRandomFileName())
try {
    $archive = [IO.Compression.ZipFile]::Open($temp, [IO.Compression.ZipArchiveMode]::Create)
    try {
        $files = @(Get-ChildItem -LiteralPath $source -File | Where-Object {
            $_.Extension -eq '.py' -or $_.Name -eq 'blender_manifest.toml'
        } | Sort-Object Name)
        foreach ($file in $files) {
            [IO.Compression.ZipFileExtensions]::CreateEntryFromFile($archive, $file.FullName, "$addon/$($file.Name)") | Out-Null
        }
        foreach ($name in 'te_rules.py','te_rules_schema.json') {
            [IO.Compression.ZipFileExtensions]::CreateEntryFromFile($archive, (Join-Path $shared $name), "$addon/shared/$name") | Out-Null
        }
    } finally {
        $archive.Dispose()
    }
    $check = [IO.Compression.ZipFile]::OpenRead($temp)
    try {
        foreach ($name in '__init__.py','ui_panel.py','naming_validator.py','texel_density_tool.py','foliage_wind_baker.py',
                    'fbx_exporter.py','localization.py','rules.py','blender_manifest.toml','shared/te_rules_schema.json','shared/te_rules.py') {
            $entry = $check.GetEntry("$addon/$name")
            if (!$entry -or $entry.Length -eq 0) { throw "Missing archive member: $name" }
        }
    } finally {
        $check.Dispose()
    }
    if ([IO.File]::Exists($output)) {
        [IO.File]::Replace($temp, $output, [NullString]::Value)
    } else {
        [IO.File]::Move($temp, $output)
    }
    Write-Output "Built $output"
} finally {
    if ([IO.File]::Exists($temp)) { [IO.File]::Delete($temp) }
}
