# Download and verify modular Iron Skies world .pck packs into .\packs\ (ADR-0028).
# Pure PowerShell + .NET (no Python or third-party tools required on Windows 10/11).
param(
    [string]$Profile = "full",
    [string]$Manifest = "",
    [string]$PacksDir = "",
    [string]$SourceDir = "",
    [switch]$List,
    [switch]$Verify,
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$BaseDir = Split-Path -Parent $MyInvocation.MyCommand.Path
if ([string]::IsNullOrWhiteSpace($Manifest)) { $Manifest = Join-Path $BaseDir "world-packs.json" }
if ([string]::IsNullOrWhiteSpace($PacksDir)) { $PacksDir = Join-Path $BaseDir "packs" }
$UserAgent = "IronSkies-PackInstaller/1.0 (open-source flight sim; contact via repo)"

function Format-Size([long]$Bytes) {
    if ($Bytes -ge 1GB) { return ("{0:N2} GiB" -f ($Bytes / 1GB)) }
    return ("{0:N1} MiB" -f ($Bytes / 1MB))
}

function Get-Sha256Hex([string]$Path) {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $fs = [System.IO.File]::OpenRead($Path)
        try {
            $hash = $sha.ComputeHash($fs)
            return ([System.BitConverter]::ToString($hash).Replace("-", "").ToLowerInvariant())
        } finally { $fs.Dispose() }
    } finally { $sha.Dispose() }
}

function Download-Https([string]$Url, [string]$Dest, [long]$ExpectedSize) {
    [System.Net.ServicePointManager]::SecurityProtocol = [System.Net.SecurityProtocolType]::Tls12
    $existing = if (Test-Path -LiteralPath $Dest) { (Get-Item -LiteralPath $Dest).Length } else { 0 }
    if ($existing -gt $ExpectedSize) {
        Remove-Item -LiteralPath $Dest -Force
        $existing = 0
    }
    if ($existing -eq $ExpectedSize -and $ExpectedSize -gt 0) { return $true }

    Add-Type -AssemblyName System.Net.Http
    $handler = New-Object System.Net.Http.HttpClientHandler
    $handler.AllowAutoRedirect = $true
    $client = New-Object System.Net.Http.HttpClient($handler)
    $client.Timeout = [System.TimeSpan]::FromMinutes(60)
    $client.DefaultRequestHeaders.UserAgent.ParseAdd($UserAgent)
    try {
        $req = New-Object System.Net.Http.HttpRequestMessage([System.Net.Http.HttpMethod]::Get, $Url)
        if ($existing -gt 0) {
            $req.Headers.Range = New-Object System.Net.Http.Headers.RangeHeaderValue($existing, $null)
        }
        $resp = $client.SendAsync($req, [System.Net.Http.HttpCompletionOption]::ResponseHeadersRead).GetAwaiter().GetResult()
        if ($resp.StatusCode -in @([System.Net.HttpStatusCode]::Unauthorized, [System.Net.HttpStatusCode]::Forbidden, [System.Net.HttpStatusCode]::NotFound)) {
            return $false
        }
        $resp.EnsureSuccessStatusCode() | Out-Null

        $append = ($existing -gt 0 -and $resp.StatusCode -eq [System.Net.HttpStatusCode]::PartialContent)
        $mode = if ($append) { [System.IO.FileMode]::Append } else { [System.IO.FileMode]::Create }
        $done = if ($append) { $existing } else { 0L }

        $inStream = $resp.Content.ReadAsStreamAsync().GetAwaiter().GetResult()
        $outStream = [System.IO.File]::Open($Dest, $mode, [System.IO.FileAccess]::Write, [System.IO.FileShare]::None)
        $buf = New-Object byte[] (4 * 1024 * 1024)
        try {
            while (($read = $inStream.Read($buf, 0, $buf.Length)) -gt 0) {
                $outStream.Write($buf, 0, $read)
                $done += $read
                $pct = if ($ExpectedSize -gt 0) { ($done * 100.0 / $ExpectedSize) } else { 100.0 }
                Write-Host -NoNewline ("`r    downloading {0} / {1} ({2,5:N1}%)" -f (Format-Size $done), (Format-Size $ExpectedSize), $pct)
            }
            Write-Host ""
        } finally {
            $outStream.Dispose()
            $inStream.Dispose()
        }
        return $true
    } finally {
        $client.Dispose()
        $handler.Dispose()
    }
}

function Download-Gh([string]$Repo, [string]$Tag, [string]$Asset, [string]$Dest) {
    $gh = Get-Command gh -ErrorAction SilentlyContinue
    if (-not $gh) { return $false }
    $tmpDir = Join-Path (Split-Path -Parent $Dest) (".gh-" + $Asset)
    if (Test-Path -LiteralPath $tmpDir) { Remove-Item -LiteralPath $tmpDir -Recurse -Force }
    New-Item -ItemType Directory -Path $tmpDir -Force | Out-Null
    try {
        & gh release download $Tag --repo $Repo --pattern $Asset --dir $tmpDir --clobber
        $dl = Join-Path $tmpDir $Asset
        if ($LASTEXITCODE -eq 0 -and (Test-Path -LiteralPath $dl)) {
            Move-Item -LiteralPath $dl -Destination $Dest -Force
            return $true
        }
        return $false
    } finally {
        if (Test-Path -LiteralPath $tmpDir) { Remove-Item -LiteralPath $tmpDir -Recurse -Force -ErrorAction SilentlyContinue }
    }
}

if (-not (Test-Path -LiteralPath $Manifest)) {
    throw "Manifest not found: $Manifest"
}
$doc = Get-Content -LiteralPath $Manifest -Raw -Encoding UTF8 | ConvertFrom-Json
$profObj = $doc.profiles.$Profile
if (-not $profObj) {
    throw "Unknown profile '$Profile'."
}
$roles = @($profObj.roles)
$selected = @($doc.packs | Where-Object { $roles -contains $_.role })
$dlTotal = ($selected | Measure-Object -Property downloadBytes -Sum).Sum
$pckTotal = ($selected | Measure-Object -Property pckBytes -Sum).Sum

if ($List) {
    Write-Host ("Profile '{0}': {1} pack(s), download {2}, installed {3}" -f $Profile, $selected.Count, (Format-Size $dlTotal), (Format-Size $pckTotal))
    foreach ($p in $selected) {
        Write-Host ("  {0,-42} role={1,-6} dl={2,9} pck={3,9}" -f $p.pckFile, $p.role, (Format-Size $p.downloadBytes), (Format-Size $p.pckBytes))
    }
    exit 0
}

if ($Verify) {
    $bad = 0
    foreach ($p in $selected) {
        $pckPath = Join-Path $PacksDir $p.pckFile
        if (-not (Test-Path -LiteralPath $pckPath)) {
            Write-Host ("  MISSING: {0}" -f $p.pckFile)
            $bad++
        } elseif ((Get-Item -LiteralPath $pckPath).Length -ne [long]$p.pckBytes -or (Get-Sha256Hex $pckPath) -ne $p.pckSha256) {
            Write-Host ("  CORRUPT: {0}" -f $p.pckFile)
            $bad++
        } else {
            Write-Host ("  OK: {0}" -f $p.pckFile)
        }
    }
    Write-Host ("Verified {0}/{1} pack(s)." -f ($selected.Count - $bad), $selected.Count)
    if ($bad -gt 0) { exit 1 }
    exit 0
}

New-Item -ItemType Directory -Path $PacksDir -Force | Out-Null
$repo = if ($doc.release.repo) { $doc.release.repo } else { "popicka70/iron-skies" }
Write-Host ("Installing Iron Skies world packs (profile={0}, {1} pack(s), download {2}, disk {3}) -> {4}" -f $Profile, $selected.Count, (Format-Size $dlTotal), (Format-Size $pckTotal), $PacksDir)

$idx = 0
foreach ($pack in $selected) {
    $idx++
    Write-Host ("[{0}/{1}] {2}" -f $idx, $selected.Count, $pack.id)
    $pckPath = Join-Path $PacksDir $pack.pckFile
    if (-not $Force -and (Test-Path -LiteralPath $pckPath) -and (Get-Item -LiteralPath $pckPath).Length -eq [long]$pack.pckBytes) {
        if ((Get-Sha256Hex $pckPath) -eq $pack.pckSha256) {
            Write-Host ("  OK (already installed): {0} ({1})" -f $pack.pckFile, (Format-Size $pack.pckBytes))
            continue
        }
    }

    $compression = if ($pack.compression) { $pack.compression } else { "none" }
    $asset = $pack.asset
    $dlBytes = [long]$pack.downloadBytes
    $dlSha = $pack.downloadSha256
    $partPath = Join-Path $PacksDir (".$asset.part")

    if (-not [string]::IsNullOrWhiteSpace($SourceDir)) {
        $srcAsset = Join-Path $SourceDir $asset
        $srcPck = Join-Path $SourceDir $pack.pckFile
        if (Test-Path -LiteralPath $srcAsset) {
            Copy-Item -LiteralPath $srcAsset -Destination $partPath -Force
        } elseif (Test-Path -LiteralPath $srcPck) {
            Copy-Item -LiteralPath $srcPck -Destination $partPath -Force
            $compression = "none"
            $dlBytes = [long]$pack.pckBytes
            $dlSha = $pack.pckSha256
        } else {
            throw "Pack asset not found in ${SourceDir}: $asset"
        }
    } else {
        $havePart = (Test-Path -LiteralPath $partPath) -and ((Get-Item -LiteralPath $partPath).Length -eq $dlBytes) -and ((Get-Sha256Hex $partPath) -eq $dlSha)
        if (-not $havePart) {
            $ok = Download-Https $pack.url $partPath $dlBytes
            if (-not $ok) {
                Write-Host "    direct HTTPS unavailable (private release?); trying 'gh release download'..."
                $ok = Download-Gh $repo $pack.tag $asset $partPath
            }
            if (-not $ok) {
                throw "Failed to download $asset from $($pack.url). If the repository is private, run 'gh auth login' and retry."
            }
        }
    }

    $gotDl = Get-Sha256Hex $partPath
    if ($gotDl -ne $dlSha) {
        Remove-Item -LiteralPath $partPath -Force -ErrorAction SilentlyContinue
        throw "SHA-256 mismatch for ${asset}: expected $dlSha, got $gotDl"
    }

    $tmpPck = Join-Path $PacksDir (".$($pack.pckFile).tmp")
    try {
        if ($compression -eq "gzip") {
            Write-Host ("    decompressing {0} -> {1}..." -f $asset, $pack.pckFile)
            $inFs = [System.IO.File]::OpenRead($partPath)
            $gz = New-Object System.IO.Compression.GZipStream($inFs, [System.IO.Compression.CompressionMode]::Decompress)
            $outFs = [System.IO.File]::Create($tmpPck)
            $buf = New-Object byte[] (4 * 1024 * 1024)
            try {
                while (($read = $gz.Read($buf, 0, $buf.Length)) -gt 0) {
                    $outFs.Write($buf, 0, $read)
                }
            } finally {
                $outFs.Dispose()
                $gz.Dispose()
                $inFs.Dispose()
            }
            Remove-Item -LiteralPath $partPath -Force -ErrorAction SilentlyContinue
            $gotPck = Get-Sha256Hex $tmpPck
        } elseif ($compression -eq "none") {
            Move-Item -LiteralPath $partPath -Destination $tmpPck -Force
            $gotPck = $gotDl
        } else {
            throw "Unsupported compression: $compression"
        }

        if ($gotPck -ne $pack.pckSha256) {
            throw "Unpacked SHA-256 mismatch for $($pack.pckFile): expected $($pack.pckSha256), got $gotPck"
        }
        Move-Item -LiteralPath $tmpPck -Destination $pckPath -Force
        Write-Host ("  INSTALLED: {0} ({1})" -f $pack.pckFile, (Format-Size $pack.pckBytes))
    } finally {
        if (Test-Path -LiteralPath $tmpPck) { Remove-Item -LiteralPath $tmpPck -Force -ErrorAction SilentlyContinue }
    }
}

Write-Host "All world packs installed and verified. Launch Iron Skies with iron-skies.cmd."
