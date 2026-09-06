# build-tour.ps1 -- assemble docs/tour/tour.html from tour.template.html
#
# Reads the template, loads each source asset from the toybox repo, downscales
# it with System.Drawing, base64-encodes it, substitutes a data: URI for each
# @@TOKEN@@, and writes tour.html with no BOM.
#
# Re-runnable and idempotent: the template is never modified, tour.html is
# always rewritten from scratch. Fails loudly if any source asset is missing
# or if any @@TOKEN@@ is left unsubstituted.
#
# ASCII ONLY. PowerShell 5.1 decodes a no-BOM .ps1 as cp1252; any non-ASCII
# byte here can silently corrupt parsing.
#
# Usage: powershell -ExecutionPolicy Bypass -File docs/tour/build-tour.ps1

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

Add-Type -AssemblyName System.Drawing

$TourDir  = $PSScriptRoot
$RepoRoot = Split-Path -Parent (Split-Path -Parent $TourDir)
$Template = Join-Path $TourDir 'tour.template.html'
$OutFile  = Join-Path $TourDir 'tour.html'

# token -> @{ path; width; format; quality }
# format: 'jpeg' for photographic / painted art, 'png' for flat art.
$Assets = @(
    @{ Token = 'KIOSK';      Path = 'documentation/images/kiosk-persona.png';            Width = 880; Format = 'jpeg'; Quality = 82 },
    @{ Token = 'ELEM_H';     Path = 'data/images/elements/h-1.png';                      Width = 380; Format = 'jpeg'; Quality = 82 },
    @{ Token = 'ELEM_C';     Path = 'data/images/elements/c-6.png';                      Width = 380; Format = 'jpeg'; Quality = 82 },
    @{ Token = 'ELEM_FE';    Path = 'data/images/elements/fe-26.png';                    Width = 380; Format = 'jpeg'; Quality = 82 },
    @{ Token = 'ELEM_AU';    Path = 'data/images/elements/au-79.png';                    Width = 380; Format = 'jpeg'; Quality = 82 },
    @{ Token = 'PERSONAS';   Path = 'documentation/images/personas-grid.png';            Width = 640; Format = 'jpeg'; Quality = 82 },
    @{ Token = 'VRAM_PROBE'; Path = 'documentation/runs/2026-05-06-vram-probe-output.png'; Width = 430; Format = 'jpeg'; Quality = 82 }
)

function Get-EncoderByMime {
    param([string]$Mime)
    $enc = [System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() |
        Where-Object { $_.MimeType -eq $Mime } | Select-Object -First 1
    if ($null -eq $enc) { throw "No image encoder registered for MIME type '$Mime'." }
    return $enc
}

function Convert-AssetToDataUri {
    param(
        [string]$SourcePath,
        [int]$TargetWidth,
        [string]$Format,
        [int]$Quality
    )

    if (-not (Test-Path -LiteralPath $SourcePath)) {
        throw "MISSING SOURCE ASSET: $SourcePath"
    }

    $src = $null; $dst = $null; $gfx = $null; $ms = $null
    try {
        $src = [System.Drawing.Image]::FromFile($SourcePath)

        $w = $src.Width
        $h = $src.Height
        if ($w -gt $TargetWidth) {
            $scale = $TargetWidth / [double]$w
            $w = $TargetWidth
            $h = [int][math]::Max(1, [math]::Round($src.Height * $scale))
        }

        $dst = New-Object System.Drawing.Bitmap($w, $h, [System.Drawing.Imaging.PixelFormat]::Format24bppRgb)
        $dst.SetResolution(96, 96)
        $gfx = [System.Drawing.Graphics]::FromImage($dst)
        $gfx.CompositingMode    = [System.Drawing.Drawing2D.CompositingMode]::SourceOver
        $gfx.CompositingQuality = [System.Drawing.Drawing2D.CompositingQuality]::HighQuality
        $gfx.InterpolationMode  = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
        $gfx.SmoothingMode      = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality
        $gfx.PixelOffsetMode    = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
        # Flatten onto white so JPEG never inherits an undefined alpha ground.
        $gfx.Clear([System.Drawing.Color]::White)
        $gfx.DrawImage($src, 0, 0, $w, $h)

        $ms = New-Object System.IO.MemoryStream

        if ($Format -eq 'jpeg') {
            $encoder = Get-EncoderByMime 'image/jpeg'
            $params  = New-Object System.Drawing.Imaging.EncoderParameters(1)
            $params.Param[0] = New-Object System.Drawing.Imaging.EncoderParameter(
                [System.Drawing.Imaging.Encoder]::Quality, [int64]$Quality)
            $dst.Save($ms, $encoder, $params)
            $params.Dispose()
            $mime = 'image/jpeg'
        }
        else {
            $dst.Save($ms, [System.Drawing.Imaging.ImageFormat]::Png)
            $mime = 'image/png'
        }

        $bytes = $ms.ToArray()
        $b64   = [System.Convert]::ToBase64String($bytes)

        return [pscustomobject]@{
            DataUri     = "data:$mime;base64,$b64"
            EncodedSize = $bytes.Length
            Width       = $w
            Height      = $h
        }
    }
    finally {
        if ($null -ne $ms)  { $ms.Dispose() }
        if ($null -ne $gfx) { $gfx.Dispose() }
        if ($null -ne $dst) { $dst.Dispose() }
        if ($null -ne $src) { $src.Dispose() }
    }
}

if (-not (Test-Path -LiteralPath $Template)) {
    throw "MISSING TEMPLATE: $Template"
}

$html = [System.IO.File]::ReadAllText($Template, [System.Text.Encoding]::UTF8)

Write-Host ("build-tour: repo root = " + (Split-Path $RepoRoot -Leaf))
Write-Host "build-tour: template  = $Template"
Write-Host ''

$totalEncoded = 0
foreach ($a in $Assets) {
    $token  = '@@' + $a.Token + '@@'
    if ($html.IndexOf($token) -lt 0) {
        throw "TOKEN NOT PRESENT IN TEMPLATE: $token"
    }

    $abs = Join-Path $RepoRoot $a.Path
    $res = Convert-AssetToDataUri -SourcePath $abs -TargetWidth $a.Width -Format $a.Format -Quality $a.Quality

    $html = $html.Replace($token, $res.DataUri)
    $totalEncoded += $res.EncodedSize

    $kb = [math]::Round($res.EncodedSize / 1KB, 1)
    Write-Host ("  {0,-12} {1,4}x{2,-4} {3,7} KB  <- {4}" -f $a.Token, $res.Width, $res.Height, $kb, $a.Path)
}

# Fail loudly if any placeholder survived.
$leftover = [regex]::Matches($html, '@@[A-Z0-9_]+@@')
if ($leftover.Count -gt 0) {
    $names = ($leftover | ForEach-Object { $_.Value } | Sort-Object -Unique) -join ', '
    throw "UNSUBSTITUTED TOKENS REMAIN: $names"
}

$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($OutFile, $html, $utf8NoBom)

$final = (Get-Item -LiteralPath $OutFile).Length
$budget = 1000000

Write-Host ''
Write-Host ("build-tour: encoded assets total {0:N0} bytes" -f $totalEncoded)
Write-Host ("build-tour: wrote " + (Split-Path $OutFile -Leaf))
Write-Host ("build-tour: FINAL SIZE {0:N0} bytes (budget {1:N0})" -f $final, $budget)

if ($final -gt $budget) {
    throw "OVER BUDGET: tour.html is $final bytes, budget is $budget bytes. Lower Width/Quality in the asset table."
}

Write-Host 'build-tour: OK'
