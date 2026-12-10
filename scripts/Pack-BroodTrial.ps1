param(
    [Parameter(Mandatory)][string]$Source,
    [Parameter(Mandatory)][string]$Runtime,
    [Parameter(Mandatory)][string]$Isabel
)

$ErrorActionPreference = 'Stop'
$Source = (Resolve-Path -LiteralPath $Source).Path
$Isabel = (Resolve-Path -LiteralPath $Isabel).Path
$Runtime = (New-Item -ItemType Directory -Path $Runtime).FullName
$raw = Join-Path (Split-Path -Parent $Runtime) 'raw.pkg'
$package = Join-Path $Runtime 'tech-4-skirmish.pkg'
if ((Test-Path -LiteralPath $raw) -or (Test-Path -LiteralPath $package)) {
    throw 'Use a new trial directory.'
}
$process = Start-Process -FilePath $isabel -ArgumentList ('pack "{0}" "{1}"' -f $Source,$raw) -Wait -PassThru -WindowStyle Hidden
if ($process.ExitCode) { throw 'Isabel could not pack the trial.' }
& node (Join-Path $PSScriptRoot 'Normalize-Hw2PackagePaths.cjs') $raw $package
if ($LASTEXITCODE) { throw 'Could not normalize the archive paths.' }
$leaf = '1_11_2931_2_file_manifest.xml'
$manifest = Join-Path $Runtime $leaf
$stamp = [DateTimeOffset]::UtcNow
$description = $stamp.ToString("ddd MMM dd HH:mm:ss 'UTC' yyyy", [Globalization.CultureInfo]::InvariantCulture)
'<manifest published_utc="{0}" published_utc_str="{1}" />' -f $stamp.ToUnixTimeSeconds(),$description |
    Set-Content -LiteralPath $manifest -Encoding utf8
$process = Start-Process -FilePath $isabel -ArgumentList ('manifest "{0}"' -f $manifest) -Wait -PassThru -WindowStyle Hidden
if ($process.ExitCode) { throw 'Isabel could not generate the manifest.' }
Write-Output $Runtime
