# Official, hash-pinned LibreOffice x64 administrative extraction.
# No global LibreOffice or Visual C++ redistributable installation; no PATH changes.
param([string] $Python = 'python')
$ErrorActionPreference = 'Stop'
$pinPath = Join-Path $PSScriptRoot 'office-pin.json'
$pin = Get-Content -LiteralPath $pinPath -Raw | ConvertFrom-Json
$runtime = Join-Path $PSScriptRoot 'office-runtime'
$work = Join-Path $PSScriptRoot ('office-extract-' + [Guid]::NewGuid().ToString('N'))
$msi = Join-Path $work $pin.installer
$admin = Join-Path $work 'admin'
$stage = Join-Path $work 'runtime'
$cabdir = Join-Path $work 'cab'
$crtdir = Join-Path $work 'crt'
$profile = Join-Path $work 'profile'
function Fetch-File([string] $url, [string] $destination) {
    & curl.exe --proto '=https' --proto-redir '=https' --fail --location --retry 3 --retry-all-errors --max-time 600 --retry-max-time 840 --output $destination $url
    if ($LASTEXITCODE -ne 0) { throw "Download failed: $url" }
}
function Digest([string] $path) { return (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() }
try {
    New-Item -ItemType Directory -Path $work,$admin,$stage,$cabdir,$crtdir | Out-Null
    Fetch-File $pin.url $msi
    if ((Get-Item -LiteralPath $msi).Length -ne $pin.size -or (Digest $msi) -ne $pin.sha256) {
        throw 'Official LibreOffice MSI size/SHA-256 mismatch.'
    }
    # Compare the officially published checksum too when accessible. The
    # immutable reviewed pin above is mandatory even if this endpoint fails.
    $published = Join-Path $work 'upstream.sha256'
    & curl.exe --proto '=https' --proto-redir '=https' --fail --location --max-time 30 --output $published ($pin.url + '.sha256')
    $checksumChecked = $false
    if ($LASTEXITCODE -eq 0) {
        $declared = ((Get-Content -LiteralPath $published -Raw).Trim() -split '\s+')[0].ToLowerInvariant()
        if ($declared -ne $pin.sha256) { throw 'Published LibreOffice SHA-256 differs from audited pin.' }
        $checksumChecked = $true
    } else { Write-Warning 'Upstream checksum endpoint unavailable; MSI still matched the reviewed pinned SHA-256.' }
    $sig = Get-AuthenticodeSignature -FilePath $msi
    # /a is an administrative image only and /qn applies no machine-wide install.
    $log = Join-Path $work 'admin.log'
    $args = "/a `"$msi`" /qn TARGETDIR=`"$admin`" /L*v `"$log`""
    $extract = Start-Process -FilePath "$env:SystemRoot\System32\msiexec.exe" -ArgumentList $args -PassThru -Wait
    if ($extract.ExitCode -ne 0) { throw "LibreOffice administrative extraction failed ($($extract.ExitCode)). Log: $log" }
    $candidates = @(Get-ChildItem -LiteralPath $admin -Recurse -File -Filter 'soffice.com' | Where-Object { $_.Directory.Name -eq 'program' })
    if ($candidates.Count -ne 1) { throw 'Expected one extracted LibreOffice program/soffice.com.' }
    $payload = $candidates[0].Directory.Parent.FullName
    if (-not (Test-Path -LiteralPath (Join-Path $payload 'share') -PathType Container)) {
        throw 'Extracted LibreOffice share directory missing.'
    }
    # Preserve entire application tree and all original licenses. An MSI
    # administrative image can contain a new MSI alongside the file tree;
    # that installer is not needed for conversion and is excluded.
    Get-ChildItem -LiteralPath $payload -Force | Where-Object { $_.Extension -ne '.msi' } | Copy-Item -Destination $stage -Recurse -Force
    $program = Join-Path $stage 'program'
    $soffice = Join-Path $program 'soffice.com'
    foreach ($required in @('soffice.exe','soffice.bin','soffice.com','bootstrap.ini','fundamental.ini')) {
        if (-not (Test-Path -LiteralPath (Join-Path $program $required) -PathType Leaf)) { throw "Office runtime missing $required" }
    }
    # The original MSI contains CRT merge modules intended for system
    # directories, some with ARM64/x86 variants. Extract its exact x64 CAB
    # members and verify their individual hashes before placing them beside
    # soffice. Do not use Windows' System32 or an unrelated installed runtime.
    $seven = Join-Path $env:ProgramFiles '7-Zip\7z.exe'
    if (-not (Test-Path -LiteralPath $seven)) { $seven = (Get-Command 7z.exe -ErrorAction Stop).Source }
    $cab = Join-Path $cabdir $pin.cabinet
    # 7-Zip may transparently open the MSI's inner cabinet rather than
    # the outer OLE compound file; read the exact pinned stream directly.
    & $Python (Join-Path $PSScriptRoot 'extract_msi_cab.py') --msi $msi --out $cab --pin $pinPath
    if ($LASTEXITCODE -ne 0) { throw 'Failed to extract original MSI cabinet.' }
    if (-not (Test-Path -LiteralPath $cab -PathType Leaf)) { throw 'Pinned MSI cabinet not found.' }
    $members = @($pin.crtSha256.PSObject.Properties | ForEach-Object { $_.Name + $pin.crtSuffix })
    & $seven e -y "-o$crtdir" $cab @members
    if ($LASTEXITCODE -ne 0) { throw 'Failed to extract pinned Visual C++ CRT members.' }
    foreach ($entry in $pin.crtSha256.PSObject.Properties) {
        $dll = Join-Path $crtdir ($entry.Name + $pin.crtSuffix)
        if (-not (Test-Path -LiteralPath $dll -PathType Leaf) -or (Digest $dll) -ne $entry.Value) { throw "CRT SHA-256 mismatch: $($entry.Name)" }
        Copy-Item -LiteralPath $dll -Destination (Join-Path $program $entry.Name) -Force
    }
    if (-not (@(Get-ChildItem -LiteralPath $stage -Recurse -File | Where-Object { $_.Name -in @('license.txt','LICENSE.html') -and $_.Length -gt 100000 }).Count)) {
        throw 'Full LibreOffice distribution license notices not found.'
    }
    $notes = @"
LibreOffice $($pin.version), unmodified official x64 application files.
Original MSI: $($pin.url)
Original published checksum: $($pin.url).sha256
SHA-256: $($pin.sha256)
Independently compared upstream checksum at preparation: $checksumChecked
MSI Authenticode status (informational): $($sig.Status)
Exact corresponding source archives: $($pin.source)
Licenses and attribution: $($pin.license) and all license/readme files in this directory.
The Document Foundation is not affiliated with Free Scribd Downloader.
The accompanying Microsoft Visual C++ CRT files were extracted from the exact same verified official
MSI cabinet and relocated app-locally, not copied from a machine installation. Individual identities
are recorded in OFFICE-PIN.json. CRT redistribution information: https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files
"@
    Set-Content -LiteralPath (Join-Path $stage 'OFFICE-PROVENANCE.txt') -Value $notes -Encoding utf8
    Copy-Item -LiteralPath $pinPath -Destination (Join-Path $stage 'OFFICE-PIN.json')
    # Probe the relocated runtime with no external executable PATH.
    $oldPath = $env:PATH
    try {
        $env:PATH = "$env:SystemRoot\System32;$env:SystemRoot"
        Push-Location $program
        try {
            $profileUri = ([System.Uri]::new($profile)).AbsoluteUri
            $version = & $soffice "-env:UserInstallation=$profileUri" --headless --version
            if ($LASTEXITCODE -ne 0 -or (($version -join ' ') -notmatch [regex]::Escape($pin.version))) { throw 'Relocated LibreOffice version probe failed.' }
        } finally { Pop-Location }
    } finally { $env:PATH = $oldPath }
    & $Python (Join-Path $PSScriptRoot 'office_manifest.py') --write $stage
    if ($LASTEXITCODE -ne 0) { throw 'Prepared LibreOffice file manifest failed.' }
    if (Test-Path -LiteralPath $runtime) { Remove-Item -LiteralPath $runtime -Recurse -Force }
    Move-Item -LiteralPath $stage -Destination $runtime
    Write-Host "Pinned offline LibreOffice prepared: $runtime"
} finally {
    if (Test-Path -LiteralPath $work) { Remove-Item -LiteralPath $work -Recurse -Force }
}
