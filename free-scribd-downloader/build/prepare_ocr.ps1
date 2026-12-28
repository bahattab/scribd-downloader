# Prepare a reproducible, adjacent Tesseract runtime for the Windows release.
# Run from the repository root or any directory, on a disposable build host.
$ErrorActionPreference = 'Stop'
$runtime = Join-Path $PSScriptRoot 'ocr-runtime'
$extracted = Join-Path $PSScriptRoot 'ocr-extract'
$installer = Join-Path $env:TEMP 'fsd-tesseract-5.5.0.20241111.exe'
$installerUrl = 'https://github.com/tesseract-ocr/tesseract/releases/download/5.5.0/tesseract-ocr-w64-setup-5.5.0.20241111.exe'
# Public checksum in pinned Chocolatey package's legal/VERIFICATION.txt.
$installerSha = 'F3FC4236425B690C8BE756F35793F77394EE004BE0A6460A440C754D892F68BC'
$dataCommit = '65727574dfcd264acbb0c3e07860e4e9e9b22185'
$blobHashes = @{
    'eng.traineddata' = 'bbef4675053b5b468cdb477053e28b1c698ba08e'
    'ara.traineddata' = 'c8d129c67821c1592cac46836686b057ecc203dc'
    'LICENSE' = 'd645695673349e3947e8e5ae42332d0ac3164cd7'
}
function Fetch-File([string] $url, [string] $destination) {
    & curl.exe --fail --location --retry 4 --retry-all-errors --max-time 120 --retry-max-time 240 --output $destination $url
    if ($LASTEXITCODE -ne 0) { throw "Download failed: $url" }
}
# Extract the checksum-verified NSIS payload instead of invoking its
# multi-user setup, which can override /D or reuse a machine installation.
# This avoids registry and PATH changes on the build host.
foreach ($dir in @($runtime, $extracted)) {
    if (Test-Path -LiteralPath $dir) { Remove-Item -LiteralPath $dir -Recurse -Force }
}
try {
    Fetch-File $installerUrl $installer
    if ((Get-FileHash -LiteralPath $installer -Algorithm SHA256).Hash -ne $installerSha) {
        throw 'Pinned Tesseract installer SHA-256 mismatch.'
    }
    $sevenZip = Join-Path $env:ProgramFiles '7-Zip\7z.exe'
    if (-not (Test-Path -LiteralPath $sevenZip)) {
        $sevenZip = (Get-Command 7z.exe -ErrorAction Stop).Source
    }
    & $sevenZip x -y "-o$extracted" $installer
    if ($LASTEXITCODE -ne 0) { throw 'Failed to extract verified upstream NSIS runtime.' }
    $candidates = @(Get-ChildItem -LiteralPath $extracted -Recurse -File -Filter 'tesseract.exe')
    if ($candidates.Count -ne 1) { throw 'Expected exactly one Tesseract executable in extracted payload.' }
    $payload = $candidates[0].Directory.FullName
    New-Item -ItemType Directory -Path $runtime | Out-Null
    Get-ChildItem -LiteralPath $payload -Force |
        Where-Object { $_.Name -notin @('$PLUGINSDIR','[NSIS].nsi') } |
        Copy-Item -Destination $runtime -Recurse -Force
    $tesseract = Join-Path $runtime 'tesseract.exe'
    $tessdata = Join-Path $runtime 'tessdata'
    if (-not (Test-Path -LiteralPath $tesseract) -or -not (Test-Path -LiteralPath $tessdata)) {
        throw 'Pinned Tesseract runtime or tessdata folder is absent from the extracted payload.'
    }
    $dataSource = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/$dataCommit"
    foreach ($entry in $blobHashes.GetEnumerator()) {
        $name = $entry.Key
        $out = if ($name -eq 'LICENSE') { Join-Path $runtime 'LICENSE-tessdata_fast.txt' } else { Join-Path $tessdata $name }
        Fetch-File "$dataSource/$name" $out
        $blob = (& git hash-object $out).Trim()
        if ($LASTEXITCODE -ne 0 -or $blob -ne $entry.Value) {
            throw "Git blob identity mismatch for pinned $name"
        }
    }
    Fetch-File 'https://raw.githubusercontent.com/tesseract-ocr/tesseract/5.5.0/LICENSE' (Join-Path $runtime 'LICENSE-tesseract.txt')
    # Keep upstream notices, support files, DLLs and PDF renderer resources.
    # Remove executable tools other than OCR itself and the NSIS uninstaller.
    Get-ChildItem -LiteralPath $runtime -Recurse -File -Filter '*.exe' |
        Where-Object { $_.FullName -ne $tesseract } | Remove-Item -Force
    Get-ChildItem -LiteralPath $tessdata -Recurse -File -Filter '*.traineddata' |
        Where-Object { $_.Name -notin @('eng.traineddata','ara.traineddata') } | Remove-Item -Force
    $notes = @"
Tesseract OCR 5.5.0 Windows x64 (UB Mannheim binary)
Installer: $installerUrl
SHA-256: $installerSha
Checksum reference: https://community.chocolatey.org/packages/tesseract/5.5.0.20241111
Source: https://github.com/tesseract-ocr/tesseract/tree/5.5.0
Language data: https://github.com/tesseract-ocr/tessdata_fast/tree/$dataCommit
Models: English and Arabic (Apache-2.0; original licenses included)
Bundled Windows dependencies and their notices are retained from the upstream installation.
"@
    Set-Content -LiteralPath (Join-Path $runtime 'OCR-PROVENANCE.txt') -Value $notes -Encoding utf8
    & $tesseract --version
    if ($LASTEXITCODE -ne 0) { throw 'Tesseract version command failed.' }
    $languages = & $tesseract --list-langs --tessdata-dir $tessdata
    if ($LASTEXITCODE -ne 0 -or 'ara' -notin $languages -or 'eng' -notin $languages) {
        throw 'Bundled OCR runtime does not support both Arabic and English.'
    }
    Write-Host "OCR runtime prepared: $runtime"
} finally {
    if (Test-Path -LiteralPath $installer) { Remove-Item -LiteralPath $installer -Force }
    if (Test-Path -LiteralPath $extracted) { Remove-Item -LiteralPath $extracted -Recurse -Force }
}
