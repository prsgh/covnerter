param(
    [Parameter(Mandatory = $true)][string]$Docx,
    [string]$Pdf
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $Docx)) {
    Write-Error "فایل پیدا نشد: $Docx"
    exit 2
}

if (-not $Pdf) {
    $Pdf = [System.IO.Path]::ChangeExtension($Docx, ".pdf")
}

$word = $null
$document = $null
try {
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $document = $word.Documents.Open($Docx, $false, $true)
    $document.ExportAsFixedFormat($Pdf, 17)
}
finally {
    if ($document) { $document.Close($false) }
    if ($word) { $word.Quit() }
}

Write-Output $Pdf
