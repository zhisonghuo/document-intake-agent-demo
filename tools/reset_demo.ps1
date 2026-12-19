<#
Puts the demo site back to its start: removes the test documents and their rows in the Approval log.

Only files named in test-set/expected.csv, their copies made on a name clash ("PL-014 (2026-12-18 10.30).pdf") and the
extra files of proof/manual-script.md ("X1-sheet.pdf") are removed, from Intake, Contracts, Technical sheets and Pricing.
Test samples is never touched. Everything goes to the recycle bin, so it can be restored.

  pwsh tools/reset_demo.ps1            lists what would be removed, changes nothing
  pwsh tools/reset_demo.ps1 -Delete    removes it

Refuses any site but SITE_URL in the private .env, and any tenant but TENANT_ID.
Needs: PnP.PowerShell 2.12.0 and the sign-in made with "python tools/signin.py login".
#>
param([string]$SiteUrl, [switch]$Delete)
$ErrorActionPreference = 'Stop'
$env:PNPPOWERSHELL_UPDATECHECK = 'Off'
Import-Module PnP.PowerShell -RequiredVersion 2.12.0
$repo = Split-Path $PSScriptRoot
$python = "$env:LOCALAPPDATA\document-intake-demo\.venv\Scripts\python.exe"

$settings = @{}
Get-Content "$env:LOCALAPPDATA\document-intake-demo\.env" | Where-Object { $_ -match '^[A-Z_]+=.' } |
    ForEach-Object { $key, $value = $_ -split '=', 2; $settings[$key] = $value }
if (-not $SiteUrl) { $SiteUrl = $settings.SITE_URL }
if ($SiteUrl.TrimEnd('/') -ne $settings.SITE_URL.TrimEnd('/')) { throw 'This script only resets the demo site in SITE_URL. Nothing was changed.' }

Push-Location $repo
try { $token = & $python -c "from tools.signin import token; print(token('sharepoint'))" } finally { Pop-Location }
if (-not $token) { throw 'No sign-in. Run: python tools/signin.py login' }
$site = Connect-PnPOnline -Url $SiteUrl -AccessToken $token -ReturnConnection
if ("$(Get-PnPTenantId -Connection $site)" -ne $settings.TENANT_ID) { throw 'Signed in to the wrong tenant. Nothing was changed.' }

$stems = Import-Csv (Join-Path $repo 'test-set/expected.csv') | ForEach-Object { [IO.Path]::GetFileNameWithoutExtension($_.file) }
function Test-DemoName([string]$Name) {
    $stem = [IO.Path]::GetFileNameWithoutExtension($Name) -replace ' \(\d{4}-\d\d-\d\d \d\d\.\d\d\)$', ''
    ($stems -contains $stem) -or ($stem -match '^[XR]\d+-')
}

$files = foreach ($library in 'Intake', 'Contracts', 'Technical sheets', 'Pricing') {
    Get-PnPListItem -List $library -PageSize 500 -Fields FileLeafRef, UniqueId -Connection $site |
        Where-Object { $_.FileSystemObjectType -eq 'File' -and (Test-DemoName $_['FileLeafRef']) } |
        ForEach-Object { [pscustomobject]@{ Library = $library; Name = $_['FileLeafRef']; Id = $_.Id; DocId = "$($_['UniqueId'])" } }
}
$docIds = @($files.DocId)
$logRows = Get-PnPListItem -List 'Approval log' -PageSize 500 -Fields Title, LogDocId -Connection $site |
    Where-Object { ($docIds -contains "$($_['LogDocId'])") -or (Test-DemoName "$($_['Title'])") }

$files | ForEach-Object { "file  $($_.Library) / $($_.Name)" }
"log rows: $(@($logRows).Count)"
if (-not $Delete) { "Nothing changed. Run again with -Delete to move these $(@($files).Count) files and $(@($logRows).Count) log rows to the recycle bin."; return }

foreach ($file in $files) { Move-PnPListItemToRecycleBin -List $file.Library -Identity $file.Id -Force -Connection $site | Out-Null }
foreach ($row in $logRows) { Move-PnPListItemToRecycleBin -List 'Approval log' -Identity $row.Id -Force -Connection $site | Out-Null }
"Moved $(@($files).Count) files and $(@($logRows).Count) log rows to the recycle bin."
