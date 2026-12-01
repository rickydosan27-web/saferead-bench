$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$source = Join-Path $root 'submission\SafeRead Bench - Innodata.pptx'
$destination = Join-Path $root 'submission\SafeRead Bench - Innodata.pdf'
$powerpoint = New-Object -ComObject PowerPoint.Application
$deck = $powerpoint.Presentations.Open($source,-1,0,0)
try {
    $deck.SaveAs($destination,32)
    [pscustomobject]@{ Slides = $deck.Slides.Count; Bytes = (Get-Item -LiteralPath $destination).Length }
} finally {
    $deck.Close()
}

