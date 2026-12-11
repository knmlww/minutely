# docx -> PDF (Word) -> page-N.png (Windows built-in PDF renderer)
# Exit code: 0 ok, 2 Word not installed, 1 other failure.
# Messages are ASCII on purpose: Windows PowerShell 5.1 misreads UTF-8 scripts that have no BOM.
param(
    [Parameter(Mandatory = $true)][string]$Docx,
    [Parameter(Mandatory = $true)][string]$OutDir,
    [int]$Width = 1240
)
$ErrorActionPreference = "Stop"

# Build paths with [IO.Path]::Combine, NOT Join-Path: a cmdlet result is a wrapped object, and
# Word's ExportAsFixedFormat hangs forever when it is handed one instead of a plain string.
$pdf = [IO.Path]::Combine($OutDir, ([IO.Path]::GetFileNameWithoutExtension($Docx)) + ".pdf")
$pidFile = [IO.Path]::Combine($OutDir, "word.pid")

$before = @(Get-Process WINWORD -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
try { $word = New-Object -ComObject Word.Application }
catch { Write-Host "WORD_NOT_FOUND"; exit 2 }
# Remember which Word is ours so the caller can end it (and only it) if we get stuck.
$mine = @(Get-Process WINWORD -ErrorAction SilentlyContinue | ForEach-Object { $_.Id } | Where-Object { $before -notcontains $_ })
[IO.File]::WriteAllText($pidFile, ($mine -join "`n"))

try {
    $word.Visible = $false
    $word.DisplayAlerts = 0
    # Open(FileName, ConfirmConversions, ReadOnly, AddToRecentFiles)
    $doc = $word.Documents.Open($Docx, $false, $true, $false)
    $doc.ExportAsFixedFormat($pdf, 17)   # 17 = wdExportFormatPDF
    $pages = $doc.ComputeStatistics(2)   # 2 = wdStatisticPages
    $doc.Close($false)
    Write-Host "PDF $pdf ($pages pages)"
}
finally {
    $word.Quit()
    [void][Runtime.InteropServices.Marshal]::ReleaseComObject($word)
    [IO.File]::Delete($pidFile)
}

# PDF -> PNG with Windows.Data.Pdf (no extra tools)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Data.Pdf.PdfDocument, Windows.Data.Pdf, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.InMemoryRandomAccessStream, Windows.Storage.Streams, ContentType = WindowsRuntime]

$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq "AsTask" -and $_.GetParameters().Count -eq 1
}
function Await($op, [Type]$resultType) {
    $m = $asTask | Where-Object { $_.IsGenericMethod -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' }
    $task = $m.MakeGenericMethod($resultType).Invoke($null, @($op))
    $task.Wait()
    $task.Result
}
function AwaitAction($op) {
    $m = $asTask | Where-Object { -not $_.IsGenericMethod -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction' }
    $m.Invoke($null, @($op)).Wait()
}

$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($pdf)) ([Windows.Storage.StorageFile])
$pdfDoc = Await ([Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($file)) ([Windows.Data.Pdf.PdfDocument])
for ($i = 0; $i -lt $pdfDoc.PageCount; $i++) {
    $page = $pdfDoc.GetPage($i)
    $stream = New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
    $opt = New-Object Windows.Data.Pdf.PdfPageRenderOptions
    $opt.DestinationWidth = $Width
    AwaitAction ($page.RenderToStreamAsync($stream, $opt))
    $net = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($stream.GetInputStreamAt(0))
    $png = [IO.Path]::Combine($OutDir, ("page-{0}.png" -f ($i + 1)))
    $fs = [IO.File]::Create($png)
    $net.CopyTo($fs)
    $fs.Close()
    $page.Dispose()
}
Write-Host "PNG $($pdfDoc.PageCount) pages -> $OutDir"
exit 0
