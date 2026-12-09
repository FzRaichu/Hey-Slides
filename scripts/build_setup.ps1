param(
    [string]$OutputRoot = "dist/release",
    [string]$Compiler
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$output = [IO.Path]::GetFullPath((Join-Path $root $OutputRoot))
$distRoot = [IO.Path]::GetFullPath((Join-Path $root "dist"))
if (-not $output.StartsWith($distRoot + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
    throw "OutputRoot must point to a subfolder of the repository's dist directory."
}
$bundle = Join-Path $output "HeySlides"
if (-not (Test-Path -LiteralPath (Join-Path $bundle "HeySlides.exe"))) {
    throw "No portable build found at $bundle. Run and verify scripts/build_exe.ps1 first."
}
if (-not $Compiler) {
    $command = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    $Compiler = $command.Source
    if (-not $Compiler) {
        $Compiler = "Inno Setup 7", "Inno Setup 6" | ForEach-Object {
            Join-Path ${env:ProgramFiles(x86)} "$_/ISCC.exe"
        } | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    }
}
if (-not $Compiler -or -not (Test-Path -LiteralPath $Compiler)) {
    throw "Inno Setup compiler not found. Supply -Compiler <path to ISCC.exe>."
}
& $Compiler ("/DBundleDir=$bundle") ("/DSetupDir=$output") (Join-Path $PSScriptRoot "HeySlides.iss")
if ($LASTEXITCODE) { throw "Inno Setup failed with exit code $LASTEXITCODE." }
Write-Host "Installer: $(Join-Path $output 'HeySlides-Setup.exe')"
