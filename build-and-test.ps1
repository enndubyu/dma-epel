#Requires -Version 7.0
[CmdletBinding()]
param(
    [ValidateSet('amd64', 'arm64')]
    [string]$Architecture = 'amd64',
    [ValidateSet(8, 9, 10)]
    [int[]]$Versions = @(8, 9, 10)
)
$ErrorActionPreference = 'Stop'
# Native failures are checked explicitly after their output has been logged.
$PSNativeCommandUseErrorActionPreference = $false
$project = $PSScriptRoot
$rpmArch = if ($Architecture -eq 'amd64') { 'x86_64' } else { 'aarch64' }
$sourceDir = Join-Path $project "srpms/"
$resultDir = Join-Path $project "results/"
New-Item -ItemType Directory -Force -Path $sourceDir, $resultDir | Out-Null
$summary = [Collections.Generic.List[object]]::new()

function Invoke-Podman {
    param([string[]]$Arguments, [string]$Log)
    Write-Host "podman $($Arguments -join ' ')"
    & podman @Arguments 2>&1 | Tee-Object -FilePath $Log | Out-Host
    if ($LASTEXITCODE -ne 0) {
        throw "Podman exited with code $LASTEXITCODE. See $Log"
    }
}

function Build-Image {
    param([int]$Version)
    $image = "localhost/dma-epel-builder:ol${Version}-$Architecture"
    Invoke-Podman -Log (Join-Path $resultDir "image-ol$Version.log") -Arguments @(
        'build', '--arch', $Architecture, '--build-arg', "EL_VERSION=$Version",
        '--build-arg', 'ENABLE_EPEL=1', '-t', $image,
        '-f', (Join-Path $project 'builder/Containerfile'), (Join-Path $project 'builder')
    )
    return $image
}

try {
    Get-Command podman -ErrorAction Stop | Out-Null
    Invoke-Podman -Arguments @('info') -Log (Join-Path $resultDir 'podman-info.log')
    # OL10 generates the two distro-neutral source packages once for all targets.
    $sourceImage = Build-Image -Version 10
    Invoke-Podman -Log (Join-Path $resultDir 'build-srpms.log') -Arguments @(
        'run', '--rm', '--arch', $Architecture, '--entrypoint', '/bin/bash',
        '-v', "${project}:/packaging:ro,z", '-v', "${sourceDir}:/sources:rw,z",
        $sourceImage, '/packaging/build-srpms.sh', '/sources'
    )
    $stable = @(Get-ChildItem -LiteralPath $sourceDir -Filter 'dma-0*.src.rpm')
    $development = @(Get-ChildItem -LiteralPath $sourceDir -Filter 'dma-git-*.src.rpm')
    if ($stable.Count -ne 1 -or $development.Count -ne 1) {
        throw 'Expected exactly one stable and one git SRPM in this run.'
    }
    foreach ($version in ($Versions | Select-Object -Unique)) {
        $target = "el${version}-$rpmArch"
        $targetDir = Join-Path $resultDir $target
        New-Item -ItemType Directory -Force -Path $targetDir | Out-Null
        $stage = 'image'
        try {
            $image = if ($version -eq 10) { $sourceImage } else { Build-Image -Version $version }
            foreach ($series in @('stable', 'git')) {
                $stage = "build-$series"
                $package = if ($series -eq 'stable') { $stable[0] } else { $development[0] }
                $outputDir = Join-Path $targetDir $series
                New-Item -ItemType Directory -Force -Path $outputDir | Out-Null
                Invoke-Podman -Log (Join-Path $targetDir "$series-container.log") -Arguments @(
                    'run', '--rm', '--arch', $Architecture,
                    '-v', "${sourceDir}:/input:ro,z", '-v', "${outputDir}:/output:rw,z",
                    $image, "/input/$($package.Name)"
                )
            }
            $stage = 'integration-tests'
            # Fresh container: no packages installed by the RPM builds carry over.
            $checks = Join-Path $project 'tests'
            Invoke-Podman -Log (Join-Path $targetDir 'test-container.log') -Arguments @(
                'run', '--rm', '--arch', $Architecture, '--entrypoint', '/bin/bash',
                '-v', "${targetDir}:/results:rw,z", '-v', "${checks}:/checks:ro,z",
                $image, '/checks/test-target.sh'
            )
            $summary.Add([pscustomobject]@{ Target = $target; Status = 'PASS'; Stage = 'complete'; Error = $null })
        } catch {
            Write-Warning "${target}: $_"
            $summary.Add([pscustomobject]@{ Target = $target; Status = 'FAIL'; Stage = $stage; Error = "$_" })
        }
    }
} catch {
    $summary.Add([pscustomobject]@{ Target = 'source-generation'; Status = 'FAIL'; Stage = 'setup-or-srpms'; Error = "$_" })
    Write-Warning "$_"
} finally {
    ConvertTo-Json -InputObject @($summary.ToArray()) -Depth 4 |
        Set-Content -LiteralPath (Join-Path $resultDir 'summary.json') -Encoding utf8
    $summary | Format-Table Target, Status, Stage -AutoSize | Out-Host
    Write-Host "SRPMs:   $sourceDir"
    Write-Host "Results: $resultDir"
}
if (@($summary | Where-Object Status -eq 'FAIL').Count) { exit 1 }
