param(
    [Parameter(Mandatory = $true)][string]$Docx,
    [string]$Pdf,
    [switch]$Quiet
)

# مرجع حقیقت با Word: زبانی که Word برای هر پاراگراف تشخیص می‌دهد
# (LanguageID = 1065 یعنی فارسی) و ساخت PDF برای بازرسی چشمی.
# جهت RTL در XML با verify.py سنجیده می‌شود؛ Range.ReadingOrder در همهٔ
# نسخه‌های Word وجود ندارد و WordOpenXML کل بسته را برمی‌گرداند.
$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $Docx)) {
    Write-Error "file not found: $Docx"
    exit 2
}

$FARSI = 1065
$total = 0
$persianOnly = 0
$persianWrong = @()
$mixed = 0
$alignment = @{}
$tables = 0

$word = $null
$document = $null

try {
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $document = $word.Documents.Open($Docx, $false, $true)

    foreach ($paragraph in $document.Paragraphs) {
        $range = $paragraph.Range
        $text = $range.Text
        if ([string]::IsNullOrWhiteSpace($text)) { continue }
        $total++

        $lang = $range.LanguageID
        $hasLatin = $text -match '[A-Za-z]'
        if ($hasLatin) {
            $mixed++
        }
        else {
            $persianOnly++
            if ($lang -ne $FARSI) {
                $persianWrong += ("{0} (lang={1})" -f $text.Trim(), $lang)
            }
        }

        $key = [string]$paragraph.Format.Alignment
        if (-not $alignment.ContainsKey($key)) { $alignment[$key] = 0 }
        $alignment[$key]++
    }

    $tables = $document.Tables.Count

    if ($Pdf) {
        $document.ExportAsFixedFormat($Pdf, 17)
    }
}
finally {
    if ($document) { $document.Close($false) }
    if ($word) { $word.Quit() }
}

$result = [ordered]@{
    file              = (Resolve-Path -LiteralPath $Docx).Path
    paragraphs        = $total
    persian_paragraphs = $persianOnly
    mixed_paragraphs  = $mixed
    tables            = $tables
    alignment         = $alignment
    wrong_language    = @($persianWrong | Select-Object -First 10)
    ok                = ($total -gt 0 -and $persianOnly -gt 0 -and $persianWrong.Count -eq 0)
}

if ($Pdf) { $result["pdf"] = $Pdf }

if (-not $Quiet) {
    $result | ConvertTo-Json -Depth 4
}

if (-not $result.ok) { exit 1 }
exit 0
