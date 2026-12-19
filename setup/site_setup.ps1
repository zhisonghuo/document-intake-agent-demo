<#
Builds the SharePoint side of the demo: site, columns, content types, libraries, lists, groups and
permissions. Safe to run again: everything is looked up by name before it is created.

  ./setup/site_setup.ps1           build, then check
  ./setup/site_setup.ps1 -Verify   only check: one line per item, OK or WRONG

Needs: PnP.PowerShell 2.12.0 and the sign-in made with "python tools/signin.py login".
All tenant values come from the private .env, none are in this file.
#>
param([switch]$Verify)
$ErrorActionPreference = 'Stop'
$env:PNPPOWERSHELL_UPDATECHECK = 'Off'
Import-Module PnP.PowerShell -RequiredVersion 2.12.0
$repo = Split-Path $PSScriptRoot
$python = "$env:LOCALAPPDATA\document-intake-demo\.venv\Scripts\python.exe"

# ---------------------------------------------------------------- settings and sign-in
$settings = @{}
Get-Content "$env:LOCALAPPDATA\document-intake-demo\.env" | Where-Object { $_ -match '^[A-Z_]+=.' } |
    ForEach-Object { $key, $value = $_ -split '=', 2; $settings[$key] = $value }
$siteUrl = $settings.SITE_URL
$tenantHost = ([uri]$siteUrl).Host
$adminUrl = "https://$($tenantHost -replace '^([^.]+)\.', '$1-admin.')"

function Get-Token([string]$Name) {
    Push-Location $repo
    try { $t = & $python -c "from tools.signin import token; print(token('$Name'))" } finally { Pop-Location }
    if (-not $t) { throw 'No sign-in. Run: python tools/signin.py login' }
    $t
}
$admin = Connect-PnPOnline -Url $adminUrl -AccessToken (Get-Token 'sharepoint-admin') -ReturnConnection
if ("$(Get-PnPTenantId -Connection $admin)" -ne $settings.TENANT_ID) { throw 'Signed in to the wrong tenant. Nothing was changed.' }

# ---------------------------------------------------------------- what the site must contain
$siteTitle = 'Document Hub (Demo)'
$owners = "$siteTitle Owners"
$groups = [ordered]@{
    'Document Hub Members' = @($settings.UPLOADER_UPN, $settings.REVIEWER_UPN)
    'Document Intake'      = @($settings.UPLOADER_UPN, $settings.REVIEWER_UPN)
    'Pricing Group'        = @($settings.REVIEWER_UPN)
}
$suppliers = [ordered]@{
    'Brightwell Fixings' = 'SUP-001'; 'Corran Timber Mills' = 'SUP-002'; 'Halden Upholstery Supplies' = 'SUP-003'
    'Norvane Castors' = 'SUP-004'; 'Pellworth Coatings' = 'SUP-005'; 'Tessaly Laminates' = 'SUP-006'
}
$docTypes = 'contract', 'price_list', 'technical_sheet'
$statuses = 'New', 'Waiting for uploader', 'In review', 'Waiting', 'Filing', 'Filed', 'Rejected', 'Manual filing', 'Failed'
$events = 'Proposed', 'Corrected', 'Approved', 'Sent to review', 'Rejected', 'Filed', 'Failed', 'Expired'
$libraries = [ordered]@{ 'Intake' = 'Intake'; 'Contracts' = 'Contracts'; 'Technical sheets' = 'TechnicalSheets'; 'Pricing' = 'Pricing'; 'Test samples' = 'TestSamples' }
$contentTypes = [ordered]@{
    'Supplier document' = 'DISupplier', 'DIStockNo', 'DIDocDate', 'DIStatus', 'DIConfidential'
    'Contract'          = 'DIEffective', 'DIEnd'
    'Price list'        = 'DIEffective', 'DIEnd', 'DICurrency'
    'Technical sheet'   = , 'DIRevision'
}
$columns = 'DISupplier', 'DIStockNo', 'DIDocDate', 'DIEffective', 'DIEnd', 'DICurrency', 'DIRevision', 'DIStatus', 'DIConfidential'
# Who may do what. Anyone not listed has no access. "site" also covers everything that inherits from it.
$access = [ordered]@{
    'site'                  = @{ 'Document Hub Members' = 'Read'; $owners = 'Full Control' }
    'Contracts'             = 'inherits'
    'Technical sheets'      = 'inherits'
    'Suppliers'             = 'inherits'
    'Document requirements' = 'inherits'
    'Intake'                = @{ 'Document Intake' = 'Contribute'; $owners = 'Full Control' }
    'Pricing'               = @{ 'Pricing Group' = 'Read'; $owners = 'Full Control' }
    'Test samples'          = @{ $owners = 'Full Control' }
    'Approval log'          = @{ $owners = 'Full Control' }
}
$rules = Get-Content "$PSScriptRoot\requirements.json" -Raw -Encoding utf8 | ConvertFrom-Json

# ---------------------------------------------------------------- helpers
function Write-Step([string]$Text) { Write-Host "  $Text" }
function Test-List([string]$Name) { [bool](Get-PnPList -Connection $site | Where-Object Title -eq $Name) }
function Get-ChoiceXml([string[]]$Choices) { '<CHOICES>' + (($Choices | ForEach-Object { "<CHOICE>$_</CHOICE>" }) -join '') + '</CHOICES>' }
function Add-SiteColumn([string]$Name, [string]$Title, [string]$Type, [string]$Attributes = '', [string]$Inner = '') {
    if (Get-PnPField -Identity $Name -Connection $site -ErrorAction SilentlyContinue) { return }
    Add-PnPFieldFromXml -Connection $site -FieldXml "<Field Type='$Type' ID='{$([guid]::NewGuid())}' Name='$Name' StaticName='$Name' DisplayName='$Title' Group='Document intake' $Attributes>$Inner</Field>" | Out-Null
    Write-Step "column $Name"
}
function Add-ListColumn([string]$List, [string]$Name, [string]$Title, [string]$Type, [string]$Attributes = '', [string]$Inner = '') {
    if (Get-PnPField -List $List -Identity $Name -Connection $site -ErrorAction SilentlyContinue) { return }
    Add-PnPFieldFromXml -Connection $site -List $List -FieldXml "<Field Type='$Type' ID='{$([guid]::NewGuid())}' Name='$Name' StaticName='$Name' DisplayName='$Title' $Attributes>$Inner</Field>" | Out-Null
    # Show it in the default view as well.
    $view = Get-PnPView -List $List -Connection $site | Where-Object DefaultView
    Set-PnPView -List $List -Identity $view.Id -Fields (@($view.ViewFields) + $Name) -Connection $site | Out-Null
}
function Get-Access([string]$Path) {
    # Member name -> roles, read from the server. 'Limited Access' only lets people pass through, so it is left out.
    $reply = Invoke-PnPSPRestMethod -Connection $site -Url "/_api/web$Path/roleassignments?`$expand=Member,RoleDefinitionBindings"
    $found = @{}
    foreach ($entry in $reply.value) {
        $roles = @($entry.RoleDefinitionBindings.Name | Where-Object { $_ -ne 'Limited Access' })
        if ($roles) { $found[$entry.Member.Title] = $roles -join '+' }
    }
    $found
}
function Get-TypeColumns([string]$Path) {
    # Document type -> its own intake columns, read from the server.
    $reply = Invoke-PnPSPRestMethod -Connection $site -Url "/_api/web$Path/contenttypes?`$select=Name,Fields/InternalName&`$expand=Fields"
    $found = @{}
    foreach ($type in $reply.value) { $found[$type.Name] = @($type.Fields.InternalName | Where-Object { $_ -like 'DI*' }) }
    $found
}
function Get-ListPath([string]$Name) { "/lists/getbytitle('$Name')" }

# ---------------------------------------------------------------- build
function Build-Site {
    Write-Host 'Site'
    if (-not (Get-PnPTenantSite -Connection $admin | Where-Object Url -eq $siteUrl)) {
        New-PnPSite -Type CommunicationSite -Title $siteTitle -Url $siteUrl -Owner $settings.OWNER_UPN -TimeZone UTC_COORDINATED_UNIVERSAL_TIME -Wait -Connection $admin | Out-Null
        Write-Step 'created'
    }
    Set-PnPTenantSite -Identity $siteUrl -SharingCapability Disabled -Connection $admin
    $script:site = Connect-PnPOnline -Url $siteUrl -AccessToken (Get-Token 'sharepoint') -ReturnConnection
    Set-PnPSite -DisableSharingForNonOwners -Connection $site

    Write-Host 'Lists'
    foreach ($list in @(@('Suppliers', 'Lists/Suppliers'), @('Document requirements', 'Lists/DocumentRequirements'), @('Approval log', 'Lists/ApprovalLog'))) {
        if (-not (Test-List $list[0])) {
            New-PnPList -Title $list[0] -Url $list[1] -Template GenericList -OnQuickLaunch -Connection $site | Out-Null
            Write-Step $list[0]
        }
    }
    Set-PnPList -Identity 'Approval log' -EnableVersioning $true -Connection $site | Out-Null

    Add-ListColumn 'Suppliers' 'SupplierCode' 'Supplier code' 'Text'
    Add-ListColumn 'Document requirements' 'ReqDocType' 'Document type' 'Choice' '' (Get-ChoiceXml $docTypes)
    Add-ListColumn 'Document requirements' 'ReqCheck' 'Check' 'Choice' '' (Get-ChoiceXml 'Field present', 'Date', 'AI')
    Add-ListColumn 'Document requirements' 'ReqField' 'Field' 'Choice' '' (Get-ChoiceXml 'supplier', 'stockNumber', 'documentDate', 'effectiveDate', 'endDate', 'currency', 'revision')
    Add-ListColumn 'Document requirements' 'ReqRule' 'Rule' 'Note' "RichText='FALSE' NumLines='3'"
    Add-ListColumn 'Document requirements' 'ReqMandatory' 'Mandatory' 'Boolean' '' '<Default>1</Default>'
    Add-ListColumn 'Document requirements' 'ReqCanSupply' 'Uploader can supply it' 'Boolean' '' '<Default>0</Default>'
    Add-ListColumn 'Document requirements' 'ReqActive' 'Active' 'Boolean' '' '<Default>1</Default>'
    Add-ListColumn 'Approval log' 'LogDocId' 'Document ID' 'Text' "Indexed='TRUE'"
    Add-ListColumn 'Approval log' 'LogEvent' 'Event' 'Choice' '' (Get-ChoiceXml $events)
    Add-ListColumn 'Approval log' 'LogType' 'Document type' 'Choice' '' (Get-ChoiceXml ($docTypes + 'none'))
    Add-ListColumn 'Approval log' 'LogProposedLibrary' 'Proposed library' 'Text'
    Add-ListColumn 'Approval log' 'LogFinalLibrary' 'Final library' 'Text'
    Add-ListColumn 'Approval log' 'LogProposed' 'Proposed details' 'Note' "RichText='FALSE' NumLines='4'"
    Add-ListColumn 'Approval log' 'LogFinal' 'Final details' 'Note' "RichText='FALSE' NumLines='4'"
    Add-ListColumn 'Approval log' 'LogChanged' 'Changed by a person' 'Text'
    Add-ListColumn 'Approval log' 'LogRules' 'Rule results' 'Note' "RichText='FALSE' NumLines='4'"
    Add-ListColumn 'Approval log' 'LogActor' 'Who' 'User' "UserSelectionMode='PeopleOnly'"
    Add-ListColumn 'Approval log' 'LogComment' 'Comment' 'Note' "RichText='FALSE' NumLines='3'"
    Add-ListColumn 'Approval log' 'LogWhen' 'When' 'DateTime' "Format='DateTime'"
    Add-ListColumn 'Approval log' 'LogRun' 'Flow run' 'URL' "Format='Hyperlink'"

    Write-Host 'List content'
    $have = (Get-PnPListItem -List 'Suppliers' -Connection $site).FieldValues.Title
    foreach ($name in $suppliers.Keys | Where-Object { $_ -notin $have }) {
        Add-PnPListItem -List 'Suppliers' -Values @{ Title = $name; SupplierCode = $suppliers[$name] } -Connection $site | Out-Null; Write-Step $name
    }
    $have = (Get-PnPListItem -List 'Document requirements' -Connection $site).FieldValues.Title
    foreach ($rule in $rules | Where-Object title -NotIn $have) {
        $values = @{ Title = $rule.title; ReqDocType = $rule.docType; ReqCheck = $rule.check; ReqRule = $rule.rule; ReqMandatory = $rule.mandatory; ReqCanSupply = $rule.canSupply; ReqActive = $rule.active }
        if ($rule.field) { $values.ReqField = $rule.field }
        Add-PnPListItem -List 'Document requirements' -Values $values -Connection $site | Out-Null; Write-Step $rule.title
    }

    Write-Host 'Columns'
    $supplierList = (Get-PnPList -Identity 'Suppliers' -Connection $site).Id
    Add-SiteColumn 'DISupplier' 'Supplier' 'Lookup' "List='{$supplierList}' ShowField='Title'"
    Add-SiteColumn 'DIStockNo' 'Stock number' 'Text'
    Add-SiteColumn 'DIDocDate' 'Document date' 'DateTime' "Format='DateOnly'"
    Add-SiteColumn 'DIEffective' 'Effective date' 'DateTime' "Format='DateOnly'"
    Add-SiteColumn 'DIEnd' 'End date' 'DateTime' "Format='DateOnly'"
    Add-SiteColumn 'DICurrency' 'Currency' 'Choice' '' (Get-ChoiceXml 'USD', 'EUR', 'GBP', 'SGD', 'AUD')
    Add-SiteColumn 'DIRevision' 'Revision' 'Text'
    Add-SiteColumn 'DIStatus' 'Intake status' 'Choice' '' (Get-ChoiceXml $statuses)
    Add-SiteColumn 'DIConfidential' 'Confidentiality' 'Choice' '' (Get-ChoiceXml 'Internal', 'Confidential')

    Write-Host 'Content types'
    foreach ($name in $contentTypes.Keys) {
        if (-not (Get-PnPContentType -Identity $name -Connection $site -ErrorAction SilentlyContinue)) {
            $parent = Get-PnPContentType -Identity ($name -eq 'Supplier document' ? 'Document' : 'Supplier document') -Connection $site
            Add-PnPContentType -Name $name -Group 'Document intake' -ParentContentType $parent -Connection $site | Out-Null; Write-Step $name
        }
        $linked = (Get-TypeColumns '')[$name]
        foreach ($column in $contentTypes[$name] | Where-Object { $_ -notin $linked }) { Add-PnPFieldToContentType -Field $column -ContentType $name -Connection $site }
    }

    Write-Host 'Libraries'
    foreach ($name in $libraries.Keys) {
        if (-not (Test-List $name)) {
            New-PnPList -Title $name -Url $libraries[$name] -Template DocumentLibrary -OnQuickLaunch -Connection $site | Out-Null; Write-Step $name
        }
        Set-PnPList -Identity $name -EnableContentTypes $true -EnableVersioning $true -MajorVersions 50 -Connection $site | Out-Null
        $present = (Get-PnPContentType -List $name -Connection $site).Name
        foreach ($type in $contentTypes.Keys | Where-Object { $_ -notin $present }) { Add-PnPContentTypeToList -List $name -ContentType $type -Connection $site | Out-Null }
        Set-PnPDefaultContentTypeToList -List $name -ContentType 'Supplier document' -Connection $site
        if ('Document' -in $present) { Remove-PnPContentTypeFromList -List $name -ContentType 'Document' -Connection $site }
        $view = Get-PnPView -List $name -Connection $site | Where-Object DefaultView
        Set-PnPView -List $name -Identity $view.Id -Connection $site -Fields (@('DocIcon', 'LinkFilename', 'ContentType') + $columns + 'Modified') | Out-Null
    }

    Add-ListColumn 'Intake' 'ReviewReason' 'Reason of the reviewer' 'Note' "RichText='FALSE' NumLines='3'"
    if (-not (Get-PnPView -List 'Intake' -Connection $site | Where-Object Title -eq 'Rejected')) {
        Add-PnPView -List 'Intake' -Title 'Rejected' -Fields 'DocIcon', 'LinkFilename', 'ContentType', 'DISupplier', 'ReviewReason', 'Author', 'Modified' -Connection $site `
            -Query "<Where><Eq><FieldRef Name='DIStatus'/><Value Type='Choice'>Rejected</Value></Eq></Where><OrderBy><FieldRef Name='Modified' Ascending='FALSE'/></OrderBy>" | Out-Null
        Write-Step 'view Rejected'
    }

    Write-Host 'People and permissions'
    foreach ($name in $groups.Keys) {
        if (-not (Get-PnPGroup -Identity $name -Connection $site -ErrorAction SilentlyContinue)) { New-PnPGroup -Title $name -Owner $owners -Connection $site | Out-Null; Write-Step $name }
        $inside = (Get-PnPGroupMember -Group $name -Connection $site).LoginName
        foreach ($upn in $groups[$name]) { if (-not ($inside -like "*|$upn")) { Add-PnPGroupMember -LoginName $upn -Group $name -Connection $site } }
    }
    if (-not ((Get-PnPGroupMember -Group $owners -Connection $site).LoginName -like "*|$($settings.OWNER_UPN)")) { Add-PnPGroupMember -LoginName $settings.OWNER_UPN -Group $owners -Connection $site }
    Set-PnPGroupPermissions -Identity 'Document Hub Members' -AddRole 'Read' -Connection $site
    foreach ($place in $access.Keys | Where-Object { $access[$_] -isnot [string] -and $_ -ne 'site' }) {
        Set-PnPList -Identity $place -BreakRoleInheritance -Connection $site | Out-Null
        foreach ($who in $access[$place].Keys) { Set-PnPListPermission -Identity $place -Group $who -AddRole $access[$place][$who] -Connection $site }
        # SharePoint gives the person who breaks inheritance their own entry: the owners group covers that.
        foreach ($extra in (Get-Access (Get-ListPath $place)).Keys | Where-Object { $_ -notin $access[$place].Keys }) {
            $login = (Get-PnPUser -Connection $site | Where-Object Title -eq $extra | Select-Object -First 1).LoginName
            if ($login) { Set-PnPListPermission -Identity $place -User $login -RemoveRole 'Full Control' -Connection $site }
        }
    }
}

# ---------------------------------------------------------------- check
$script:wrong = 0
function Test-Item([string]$What, [bool]$Good, [string]$Detail = '') {
    if ($Good) { Write-Host "OK     $What" } else { $script:wrong++; Write-Host "WRONG  $What  $Detail" -ForegroundColor Red }
}
function Test-Site {
    $tenantSite = Get-PnPTenantSite -Identity $siteUrl -Detailed -Connection $admin
    Test-Item 'site: sharing outside the company is off' ("$($tenantSite.SharingCapability)" -eq 'Disabled') "$($tenantSite.SharingCapability)"
    $web = Invoke-PnPSPRestMethod -Connection $site -Url '/_api/web?$select=MembersCanShare'
    Test-Item 'site: only owners can share' (-not $web.MembersCanShare)
    foreach ($name in $libraries.Keys) {
        $types = (Get-PnPContentType -List $name -Connection $site).Name
        $missing = @($contentTypes.Keys | Where-Object { $_ -notin $types })
        Test-Item "$name`: document types" ($missing.Count -eq 0 -and 'Document' -notin $types) "missing: $missing"
        $found = Get-TypeColumns (Get-ListPath $name)
        $bad = foreach ($type in $contentTypes.Keys) {
            $want = @($contentTypes['Supplier document']) + @($contentTypes[$type]) | Sort-Object -Unique
            if ((@($found[$type] | Sort-Object) -join ',') -ne ($want -join ',')) { $type }
        }
        Test-Item "$name`: each document type has its own columns" (-not $bad) "differs: $bad"
        $present = (Get-PnPField -List $name -Connection $site).InternalName
        $missing = @($columns | Where-Object { $_ -notin $present })
        Test-Item "$name`: all $($columns.Count) columns" ($missing.Count -eq 0) "missing: $missing"
        Test-Item "$name`: version history on" (Get-PnPList -Identity $name -Connection $site).EnableVersioning
    }
    $view = Get-PnPView -List 'Intake' -Connection $site | Where-Object Title -eq 'Rejected'
    Test-Item 'Intake: view Rejected with the reason' ($view.ViewQuery -like '*Rejected*' -and 'ReviewReason' -in $view.ViewFields)
    Test-Item 'Approval log: version history on' (Get-PnPList -Identity 'Approval log' -Connection $site).EnableVersioning
    $found = Get-PnPListItem -List 'Suppliers' -Connection $site
    Test-Item "Suppliers: $($suppliers.Count)" ($found.Count -eq $suppliers.Count) "found $($found.Count)"
    $found = Get-PnPListItem -List 'Document requirements' -Connection $site
    $active = @($found | Where-Object { $_.FieldValues.ReqActive }).Count
    Test-Item "Document requirements: $($rules.Count) rules, $(@($rules | Where-Object active).Count) active" ($found.Count -eq $rules.Count -and $active -eq @($rules | Where-Object active).Count) "found $($found.Count), active $active"
    foreach ($name in $groups.Keys) {
        $inside = @((Get-PnPGroupMember -Group $name -Connection $site).LoginName | ForEach-Object { ($_ -split '\|')[-1].ToLower() } | Sort-Object)
        $want = @($groups[$name] | ForEach-Object { $_.ToLower() } | Sort-Object)
        Test-Item "group $name`: $($want.Count) member(s)" (($inside -join ';') -eq ($want -join ';')) "found $($inside.Count)"
    }
    foreach ($name in "$siteTitle Members", "$siteTitle Visitors") {
        $inside = @(Get-PnPGroupMember -Group $name -Connection $site)
        Test-Item "built-in group '$name' is empty" ($inside.Count -eq 0) "found $($inside.Count)"
    }
    foreach ($place in $access.Keys) {
        $path = $place -eq 'site' ? '' : (Get-ListPath $place)
        $own = (Invoke-PnPSPRestMethod -Connection $site -Url "/_api/web$path`?`$select=HasUniqueRoleAssignments").HasUniqueRoleAssignments
        if ($access[$place] -is [string]) { Test-Item "access $place`: same as the site" (-not $own); continue }
        $real = Get-Access $path
        if ($place -eq 'site') { $real.Remove("$siteTitle Members"); $real.Remove("$siteTitle Visitors") }  # checked above: empty
        $asText = { param($t) ($t.Keys | Sort-Object | ForEach-Object { "$_=$($t[$_])" }) -join '; ' }
        Test-Item "access $place`: $(& $asText $access[$place])" ((& $asText $real) -eq (& $asText $access[$place])) "found: $(& $asText $real)"
    }
}

if ($Verify) { $script:site = Connect-PnPOnline -Url $siteUrl -AccessToken (Get-Token 'sharepoint') -ReturnConnection } else { Build-Site; Write-Host "`nCheck" }
Test-Site
if ($wrong) { Write-Host "`n$wrong item(s) WRONG"; exit 1 }
Write-Host "`nAll items OK"
