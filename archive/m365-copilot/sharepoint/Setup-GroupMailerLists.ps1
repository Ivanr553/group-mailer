#Requires -Version 7.4
#Requires -Modules PnP.PowerShell
<#
.SYNOPSIS
    Creates (or completes) the four Group Mailer SharePoint lists:
    GM_Groups, GM_Members, GM_Templates, GM_SendLog.

.DESCRIPTION
    Names, internal names, types, choices and defaults follow docs/contracts.md exactly.
    The script is idempotent: it only creates what is missing, so it is safe to run again
    (for example after a partial failure). It never deletes lists, columns or items.

    Every column is created with its internal name as the display name first, then renamed
    to the friendly display name. This guarantees the internal name is exactly what the
    contract says (SharePoint derives internal names from the first name a column gets).

.PARAMETER SiteUrl
    Full URL of the SharePoint site, e.g. https://contoso.sharepoint.com/sites/GroupMailer

.PARAMETER ClientId
    Application (client) ID of an Entra ID app registration that PnP.PowerShell signs in with.

    Modern PnP.PowerShell (2.x and later) no longer ships a shared multi-tenant app, so every
    tenant needs its own app registration for interactive login. Create one once (needs an
    account allowed to register apps and grant consent, often an IT admin):

        Register-PnPEntraIDAppForInteractiveLogin -ApplicationName "PnP PowerShell" `
            -Tenant contoso.onmicrosoft.com -Interactive

    It prints the new app's Client ID; pass that value as -ClientId. If you are not allowed
    to register apps, ask IT for the Client ID of an existing PnP app registration.

.PARAMETER SeedSampleData
    Also add one sample group ("Test Group") with two placeholder members at example.org,
    and one sample template ("Volunteer orientation"). Also idempotent.

.EXAMPLE
    ./Setup-GroupMailerLists.ps1 -SiteUrl https://contoso.sharepoint.com/sites/GroupMailer -ClientId 00000000-0000-0000-0000-000000000000

.EXAMPLE
    ./Setup-GroupMailerLists.ps1 -SiteUrl https://contoso.sharepoint.com/sites/GroupMailer -ClientId 00000000-0000-0000-0000-000000000000 -SeedSampleData
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$SiteUrl,

    [Parameter(Mandatory = $true)]
    [string]$ClientId,

    [switch]$SeedSampleData
)

$ErrorActionPreference = 'Stop'

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

function Write-Step([string]$Message) {
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Write-Done([string]$Message) {
    Write-Host "    $Message" -ForegroundColor Green
}

function Write-Skip([string]$Message) {
    Write-Host "    $Message (already there)" -ForegroundColor DarkGray
}

# Runs a "get" script block and returns $null instead of failing when the object is missing.
# (Some PnP cmdlets throw a terminating error for "not found", which -ErrorAction
# SilentlyContinue does not suppress, so a try/catch is the reliable way.)
function Get-OrNull([scriptblock]$Getter) {
    try { return (& $Getter) } catch { return $null }
}

# Creates a custom list if it does not exist. Returns the list.
function Add-GMListIfMissing([string]$Title) {
    $list = Get-OrNull { Get-PnPList -Identity $Title -ErrorAction Stop }
    if ($null -eq $list) {
        New-PnPList -Title $Title -Template GenericList -OnQuickLaunch | Out-Null
        # Version history is cheap and useful for auditing who changed a group or template.
        Set-PnPList -Identity $Title -EnableVersioning $true | Out-Null
        $list = Get-PnPList -Identity $Title
        Write-Done "Created list $Title"
    }
    else {
        Write-Skip "List $Title"
    }
    return $list
}

# Renames the built-in Title column (internal name stays "Title").
function Set-GMTitleDisplayName([string]$List, [string]$DisplayName) {
    $title = Get-PnPField -List $List -Identity 'Title'
    if ($title.Title -ne $DisplayName) {
        Set-PnPField -List $List -Identity 'Title' -Values @{ Title = $DisplayName } | Out-Null
        Write-Done "Title column shown as '$DisplayName'"
    }
}

# Adds a column from field XML if a column with that internal name does not exist yet.
# $InnerXml carries attributes / child elements specific to the column type.
# The column is created with DisplayName = InternalName, then renamed, so the internal
# name is guaranteed regardless of how SharePoint derives names.
function Add-GMFieldIfMissing {
    param(
        [Parameter(Mandatory = $true)][string]$List,
        [Parameter(Mandatory = $true)][string]$InternalName,
        [Parameter(Mandatory = $true)][string]$DisplayName,
        [Parameter(Mandatory = $true)][string]$Type,
        [string]$Attributes = '',
        [string]$ChildXml = '',
        [switch]$Indexed
    )

    $existing = Get-OrNull { Get-PnPField -List $List -Identity $InternalName -ErrorAction Stop }
    if ($null -ne $existing) {
        Write-Skip "$List.$InternalName"
        return
    }

    $id = [guid]::NewGuid().ToString('B')
    $xml = "<Field ID=`"$id`" Type=`"$Type`" Name=`"$InternalName`" StaticName=`"$InternalName`" DisplayName=`"$InternalName`" Required=`"FALSE`" $Attributes>$ChildXml</Field>"

    $field = Add-PnPFieldFromXml -List $List -FieldXml $xml
    if ($field.InternalName -ne $InternalName) {
        Write-Warning "$List : expected internal name '$InternalName' but SharePoint created '$($field.InternalName)'. Fix this before building the flows."
    }

    $values = @{ Title = $DisplayName }
    if ($Indexed) { $values['Indexed'] = $true }
    Set-PnPField -List $List -Identity $InternalName -Values $values | Out-Null

    Write-Done "Added column $List.$InternalName ('$DisplayName', $Type)"
}

# Choice child XML with an optional default.
function New-GMChoiceXml([string[]]$Choices, [string]$Default) {
    $choiceXml = ($Choices | ForEach-Object { "<CHOICE>$_</CHOICE>" }) -join ''
    $defaultXml = if ($Default) { "<Default>$Default</Default>" } else { '' }
    return "$defaultXml<CHOICES>$choiceXml</CHOICES>"
}

# Sets the fields of the list's default view (the "All Items" view).
function Set-GMDefaultViewFields([string]$List, [string[]]$Fields) {
    $view = Get-PnPView -List $List | Where-Object { $_.DefaultView } | Select-Object -First 1
    if ($null -ne $view) {
        Set-PnPView -List $List -Identity $view.Id -Fields $Fields | Out-Null
        Write-Done "Default view of $List shows: $($Fields -join ', ')"
    }
}

# Adds a view if no view with that title exists. $Query is the inner CAML of <Query>.
function Add-GMViewIfMissing {
    param(
        [Parameter(Mandatory = $true)][string]$List,
        [Parameter(Mandatory = $true)][string]$Title,
        [Parameter(Mandatory = $true)][string[]]$Fields,
        [string]$Query = ''
    )
    $existing = Get-OrNull { Get-PnPView -List $List -Identity $Title -ErrorAction Stop }
    if ($null -ne $existing) {
        Write-Skip "View '$Title' on $List"
        return
    }
    if ($Query) {
        Add-PnPView -List $List -Title $Title -Fields $Fields -Query $Query -Paged -RowLimit 100 | Out-Null
    }
    else {
        Add-PnPView -List $List -Title $Title -Fields $Fields -Paged -RowLimit 100 | Out-Null
    }
    Write-Done "Added view '$Title' on $List"
}

# Reusable CAML fragments
$camlMine = "<Where><Eq><FieldRef Name='GMOwner' /><Value Type='Integer'><UserID Type='Integer' /></Value></Eq></Where>"

# Common XML attributes per type
$attrSingleLine = 'MaxLength="255"'
$attrNotePlain  = 'NumLines="6" RichText="FALSE" RichTextMode="Compatible" AppendOnly="FALSE"'
$attrPerson     = 'UserSelectionMode="PeopleOnly" UserSelectionScope="0" Mult="FALSE" ShowField="ImnName"'
$attrDateTime   = 'Format="DateTime"'
$attrCount      = 'Decimals="0" Min="0"'
$attrChoice     = 'Format="Dropdown" FillInChoice="FALSE"'

# ---------------------------------------------------------------------------
# Connect
# ---------------------------------------------------------------------------

Write-Step "Connecting to $SiteUrl (a browser sign-in window will open)"
Connect-PnPOnline -Url $SiteUrl -Interactive -ClientId $ClientId
Write-Done "Connected"

# ---------------------------------------------------------------------------
# GM_Groups
# ---------------------------------------------------------------------------

Write-Step 'GM_Groups'
$groupsList = Add-GMListIfMissing 'GM_Groups'
Set-GMTitleDisplayName 'GM_Groups' 'Group name'

Add-GMFieldIfMissing -List 'GM_Groups' -InternalName 'GMDescription' -DisplayName 'Description' -Type 'Note' -Attributes $attrNotePlain
Add-GMFieldIfMissing -List 'GM_Groups' -InternalName 'GMOwner' -DisplayName 'Owner' -Type 'User' -Attributes $attrPerson -Indexed
Add-GMFieldIfMissing -List 'GM_Groups' -InternalName 'GMVisibility' -DisplayName 'Visibility' -Type 'Choice' -Attributes $attrChoice `
    -ChildXml (New-GMChoiceXml -Choices @('Shared', 'Personal') -Default 'Shared') -Indexed

# Index Title: the flows look groups up by name.
Set-PnPField -List 'GM_Groups' -Identity 'Title' -Values @{ Indexed = $true } | Out-Null

Set-GMDefaultViewFields 'GM_Groups' @('LinkTitle', 'GMVisibility', 'GMOwner', 'GMDescription', 'Modified')
Add-GMViewIfMissing -List 'GM_Groups' -Title 'My groups' -Fields @('LinkTitle', 'GMVisibility', 'GMDescription', 'Modified') `
    -Query "$camlMine<OrderBy><FieldRef Name='Title' /></OrderBy>"
Add-GMViewIfMissing -List 'GM_Groups' -Title 'Shared groups' -Fields @('LinkTitle', 'GMOwner', 'GMDescription', 'Modified') `
    -Query "<Where><Eq><FieldRef Name='GMVisibility' /><Value Type='Choice'>Shared</Value></Eq></Where><OrderBy><FieldRef Name='Title' /></OrderBy>"

# ---------------------------------------------------------------------------
# GM_Members (lookup to GM_Groups, which now exists)
# ---------------------------------------------------------------------------

Write-Step 'GM_Members'
$null = Add-GMListIfMissing 'GM_Members'
Set-GMTitleDisplayName 'GM_Members' 'Email'

$groupsListId = $groupsList.Id.ToString('B')
$attrGroupLookup = "List=`"$groupsListId`" ShowField=`"Title`""

Add-GMFieldIfMissing -List 'GM_Members' -InternalName 'GMGroup' -DisplayName 'Group' -Type 'Lookup' -Attributes $attrGroupLookup -Indexed
Add-GMFieldIfMissing -List 'GM_Members' -InternalName 'GMFirstName' -DisplayName 'First name' -Type 'Text' -Attributes $attrSingleLine
Add-GMFieldIfMissing -List 'GM_Members' -InternalName 'GMLastName' -DisplayName 'Last name' -Type 'Text' -Attributes $attrSingleLine
Add-GMFieldIfMissing -List 'GM_Members' -InternalName 'GMFields' -DisplayName 'Extra fields' -Type 'Note' -Attributes $attrNotePlain
Add-GMFieldIfMissing -List 'GM_Members' -InternalName 'GMStatus' -DisplayName 'Status' -Type 'Choice' -Attributes $attrChoice `
    -ChildXml (New-GMChoiceXml -Choices @('Active', 'Removed') -Default 'Active') -Indexed

# Index Email: the flows check "is this email already in the group?".
Set-PnPField -List 'GM_Members' -Identity 'Title' -Values @{ Indexed = $true } | Out-Null

$memberFields = @('LinkTitle', 'GMFirstName', 'GMLastName', 'GMGroup', 'GMStatus', 'GMFields')
Set-GMDefaultViewFields 'GM_Members' $memberFields
Add-GMViewIfMissing -List 'GM_Members' -Title 'Active members by group' `
    -Fields @('LinkTitle', 'GMFirstName', 'GMLastName', 'GMFields') `
    -Query "<GroupBy Collapse='FALSE' GroupLimit='100'><FieldRef Name='GMGroup' /></GroupBy><OrderBy><FieldRef Name='Title' /></OrderBy><Where><Eq><FieldRef Name='GMStatus' /><Value Type='Choice'>Active</Value></Eq></Where>"
Add-GMViewIfMissing -List 'GM_Members' -Title 'Removed members' `
    -Fields @('LinkTitle', 'GMFirstName', 'GMLastName', 'GMGroup', 'Modified', 'Editor') `
    -Query "<Where><Eq><FieldRef Name='GMStatus' /><Value Type='Choice'>Removed</Value></Eq></Where><OrderBy><FieldRef Name='Modified' Ascending='FALSE' /></OrderBy>"

# ---------------------------------------------------------------------------
# GM_Templates
# ---------------------------------------------------------------------------

Write-Step 'GM_Templates'
$null = Add-GMListIfMissing 'GM_Templates'
Set-GMTitleDisplayName 'GM_Templates' 'Template name'

Add-GMFieldIfMissing -List 'GM_Templates' -InternalName 'GMSubject' -DisplayName 'Subject' -Type 'Text' -Attributes $attrSingleLine
Add-GMFieldIfMissing -List 'GM_Templates' -InternalName 'GMBody' -DisplayName 'Body' -Type 'Note' -Attributes $attrNotePlain
Add-GMFieldIfMissing -List 'GM_Templates' -InternalName 'GMVariables' -DisplayName 'Variables' -Type 'Text' -Attributes $attrSingleLine
Add-GMFieldIfMissing -List 'GM_Templates' -InternalName 'GMOwner' -DisplayName 'Owner' -Type 'User' -Attributes $attrPerson -Indexed

Set-GMDefaultViewFields 'GM_Templates' @('LinkTitle', 'GMSubject', 'GMVariables', 'GMOwner', 'Modified')
Add-GMViewIfMissing -List 'GM_Templates' -Title 'My templates' -Fields @('LinkTitle', 'GMSubject', 'GMVariables', 'Modified') `
    -Query "$camlMine<OrderBy><FieldRef Name='Title' /></OrderBy>"

# ---------------------------------------------------------------------------
# GM_SendLog (lookup to GM_Groups)
# ---------------------------------------------------------------------------

Write-Step 'GM_SendLog'
$null = Add-GMListIfMissing 'GM_SendLog'
Set-GMTitleDisplayName 'GM_SendLog' 'Subject'

Add-GMFieldIfMissing -List 'GM_SendLog' -InternalName 'GMGroup' -DisplayName 'Group' -Type 'Lookup' -Attributes $attrGroupLookup -Indexed
Add-GMFieldIfMissing -List 'GM_SendLog' -InternalName 'GMTemplateName' -DisplayName 'Template name' -Type 'Text' -Attributes $attrSingleLine
Add-GMFieldIfMissing -List 'GM_SendLog' -InternalName 'GMSentBy' -DisplayName 'Sent by' -Type 'User' -Attributes $attrPerson -Indexed
Add-GMFieldIfMissing -List 'GM_SendLog' -InternalName 'GMSentAt' -DisplayName 'Sent at' -Type 'DateTime' -Attributes $attrDateTime -Indexed
Add-GMFieldIfMissing -List 'GM_SendLog' -InternalName 'GMRecipientCount' -DisplayName 'Recipients' -Type 'Number' -Attributes $attrCount
Add-GMFieldIfMissing -List 'GM_SendLog' -InternalName 'GMSuccessCount' -DisplayName 'Succeeded' -Type 'Number' -Attributes $attrCount
Add-GMFieldIfMissing -List 'GM_SendLog' -InternalName 'GMFailedCount' -DisplayName 'Failed' -Type 'Number' -Attributes $attrCount
Add-GMFieldIfMissing -List 'GM_SendLog' -InternalName 'GMFailedRecipients' -DisplayName 'Failed recipients' -Type 'Note' -Attributes $attrNotePlain

$logFields = @('GMSentAt', 'LinkTitle', 'GMGroup', 'GMTemplateName', 'GMSentBy', 'GMRecipientCount', 'GMSuccessCount', 'GMFailedCount')
Set-GMDefaultViewFields 'GM_SendLog' $logFields
$newestFirst = "<OrderBy><FieldRef Name='GMSentAt' Ascending='FALSE' /></OrderBy>"
Add-GMViewIfMissing -List 'GM_SendLog' -Title 'Newest first' -Fields $logFields -Query $newestFirst
Add-GMViewIfMissing -List 'GM_SendLog' -Title 'Sent by me' `
    -Fields @('GMSentAt', 'LinkTitle', 'GMGroup', 'GMRecipientCount', 'GMSuccessCount', 'GMFailedCount') `
    -Query "<Where><Eq><FieldRef Name='GMSentBy' /><Value Type='Integer'><UserID Type='Integer' /></Value></Eq></Where>$newestFirst"
Add-GMViewIfMissing -List 'GM_SendLog' -Title 'Sends with failures' `
    -Fields @('GMSentAt', 'LinkTitle', 'GMGroup', 'GMSentBy', 'GMFailedCount', 'GMFailedRecipients') `
    -Query "<Where><Gt><FieldRef Name='GMFailedCount' /><Value Type='Number'>0</Value></Gt></Where>$newestFirst"

# ---------------------------------------------------------------------------
# Optional sample data
# ---------------------------------------------------------------------------

if ($SeedSampleData) {
    Write-Step 'Sample data'

    $web = Get-PnPWeb -Includes CurrentUser
    $me = if ($web.CurrentUser.Email) { $web.CurrentUser.Email } else { $web.CurrentUser.LoginName }

    # Sample group
    $groupQuery = "<View><Query><Where><Eq><FieldRef Name='Title' /><Value Type='Text'>Test Group</Value></Eq></Where></Query></View>"
    $group = Get-PnPListItem -List 'GM_Groups' -Query $groupQuery | Select-Object -First 1
    if ($null -eq $group) {
        $group = Add-PnPListItem -List 'GM_Groups' -Values @{
            Title         = 'Test Group'
            GMDescription = 'Sample group created by the setup script. Safe to delete.'
            GMOwner       = $me
            GMVisibility  = 'Shared'
        }
        Write-Done "Added group 'Test Group'"
    }
    else {
        Write-Skip "Group 'Test Group'"
    }
    $groupId = $group.Id

    # Sample members (placeholder addresses at example.org, which never delivers mail)
    $sampleMembers = @(
        @{ Email = 'ana.sample@example.org'; First = 'Ana'; Last = 'Sample'; Fields = '{"shift":"9 AM"}' },
        @{ Email = 'ben.sample@example.org'; First = 'Ben'; Last = 'Sample'; Fields = '{"shift":"1 PM"}' }
    )
    foreach ($m in $sampleMembers) {
        $memberQuery = "<View><Query><Where><And>" +
            "<Eq><FieldRef Name='Title' /><Value Type='Text'>$($m.Email)</Value></Eq>" +
            "<Eq><FieldRef Name='GMGroup' LookupId='TRUE' /><Value Type='Lookup'>$groupId</Value></Eq>" +
            "</And></Where></Query></View>"
        $found = Get-PnPListItem -List 'GM_Members' -Query $memberQuery | Select-Object -First 1
        if ($null -eq $found) {
            Add-PnPListItem -List 'GM_Members' -Values @{
                Title       = $m.Email
                GMGroup     = $groupId
                GMFirstName = $m.First
                GMLastName  = $m.Last
                GMFields    = $m.Fields
                GMStatus    = 'Active'
            } | Out-Null
            Write-Done "Added member $($m.Email)"
        }
        else {
            Write-Skip "Member $($m.Email)"
        }
    }

    # Sample template (single-quoted here-strings so {{...}} is kept literally)
    $templateQuery = "<View><Query><Where><Eq><FieldRef Name='Title' /><Value Type='Text'>Volunteer orientation</Value></Eq></Where></Query></View>"
    $template = Get-PnPListItem -List 'GM_Templates' -Query $templateQuery | Select-Object -First 1
    if ($null -eq $template) {
        $subject = 'Volunteer orientation on {{date}}'
        $body = @'
Hi {{first_name}},

Thank you for volunteering with us! Our volunteer orientation is on {{date}} at {{location}}.

Please arrive 10 minutes early so we can get you checked in.

See you there!
'@
        Add-PnPListItem -List 'GM_Templates' -Values @{
            Title       = 'Volunteer orientation'
            GMSubject   = $subject
            GMBody      = $body
            GMVariables = 'first_name,date,location'
            GMOwner     = $me
        } | Out-Null
        Write-Done "Added template 'Volunteer orientation'"
    }
    else {
        Write-Skip "Template 'Volunteer orientation'"
    }
}

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------

Write-Step 'Summary of Group Mailer columns'
foreach ($listName in @('GM_Groups', 'GM_Members', 'GM_Templates', 'GM_SendLog')) {
    Write-Host ""
    Write-Host $listName -ForegroundColor Yellow
    Get-PnPField -List $listName |
        Where-Object { $_.InternalName -eq 'Title' -or $_.InternalName -like 'GM*' } |
        Select-Object @{ n = 'Display name'; e = { $_.Title } },
                      @{ n = 'Internal name'; e = { $_.InternalName } },
                      @{ n = 'Type'; e = { $_.TypeAsString } },
                      @{ n = 'Default'; e = { $_.DefaultValue } } |
        Format-Table -AutoSize | Out-Host
}

Write-Host "Done. Open $SiteUrl/_layouts/15/viewlsts.aspx to see the lists." -ForegroundColor Green
