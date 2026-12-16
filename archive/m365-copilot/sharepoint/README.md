# SharePoint lists for Group Mailer

Group Mailer keeps its data in four SharePoint lists on one site:

| List | What it holds |
| --- | --- |
| `GM_Groups` | One row per email group |
| `GM_Members` | One row per person in a group (email, name, extra info) |
| `GM_Templates` | Reusable emails |
| `GM_SendLog` | One row per send: who sent what to which group, and what failed |

The exact columns are defined in [`../docs/contracts.md`](../docs/contracts.md). The flows and the agent depend on those exact internal names, so don't rename or retype columns by hand later. Changing a column's display name is fine. Its internal name never changes.

There are two ways to create the lists:

- **A. Run the script** (recommended, about 10 minutes). See below.
- **B. Create them by hand** in the browser, if IT blocks scripts. See [Manual fallback](#manual-fallback-create-the-lists-by-hand).

---

## A. Run the script

### 1. Install PowerShell 7

The script needs PowerShell 7.4 or newer. This is not the blue "Windows PowerShell" that comes with Windows.

1. Open the Start menu, type **Terminal** and open it.
2. Run:
   ```
   winget install --id Microsoft.PowerShell --source winget
   ```
   If `winget` isn't available, download the `.msi` installer for Windows x64 from https://aka.ms/powershell-release?tag=stable and run it.
3. Close Terminal. From the Start menu, open **PowerShell 7** (also called `pwsh`). Use this window for every step below.

### 2. Install PnP.PowerShell

In the PowerShell 7 window, run:

```powershell
Install-Module PnP.PowerShell -Scope CurrentUser
```

Answer **Y** (or **A**) if it asks whether to trust the PowerShell Gallery. You don't need admin rights for this.

### 3. Get a Client ID (one time, may need IT)

Recent versions of PnP.PowerShell need your organisation's own "app registration" in Microsoft Entra ID before they can sign you in. Ask IT whether one already exists. If it does, ask them for its **Application (client) ID**, which looks like `1a2b3c4d-....`

If you're allowed to create one yourself (or IT runs this for you):

```powershell
Register-PnPEntraIDAppForInteractiveLogin -ApplicationName "PnP PowerShell" -Tenant yourcompany.onmicrosoft.com -Interactive
```

Replace `yourcompany.onmicrosoft.com` with your tenant name. A sign-in window opens, and you may be asked to grant consent. When it finishes, it prints a **Client ID**. Copy it somewhere safe.

### 4. Create the SharePoint site

1. Go to https://www.office.com, open **SharePoint**, and click **+ Create site**.
2. Choose **Team site** or **Communication site**. Either works. A communication site is simpler because it doesn't create a Microsoft 365 group.
3. Name it **Group Mailer**. The address will be something like `https://yourcompany.sharepoint.com/sites/GroupMailer`.
4. Finish the wizard and copy the site's address from the browser.

You need to be an owner of this site to run the script.

### 5. Run the script

1. Download or copy this `sharepoint` folder to your PC, for example `C:\GroupMailer\sharepoint`.
2. In PowerShell 7:
   ```powershell
   cd C:\GroupMailer\sharepoint
   Unblock-File .\Setup-GroupMailerLists.ps1
   .\Setup-GroupMailerLists.ps1 -SiteUrl "https://yourcompany.sharepoint.com/sites/GroupMailer" -ClientId "YOUR-CLIENT-ID"
   ```
3. A browser window opens for you to sign in. After that, the script prints each list and column as it creates them.

To also add a sample group (two fake members at example.org) and a sample "Volunteer orientation" template, add `-SeedSampleData`:

```powershell
.\Setup-GroupMailerLists.ps1 -SiteUrl "https://yourcompany.sharepoint.com/sites/GroupMailer" -ClientId "YOUR-CLIENT-ID" -SeedSampleData
```

**Safe to run again.** The script only adds what's missing. If it stops halfway, fix the problem and run it again.

**If you see "running scripts is disabled on this system":** run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, answer Y, and try again. If your organisation blocks that setting, use the manual fallback.

### 6. Check it worked

- At the end, the script prints a table for each list showing the display name, internal name, type and default value. Compare it with `docs/contracts.md`.
- In the browser, open the site and go to **Settings (gear) > Site contents**. You should see the four lists: GM_Groups, GM_Members, GM_Templates, GM_SendLog.
- Open **GM_Groups** and click **+ New**. The Visibility field should already say **Shared**. Close without saving, or save a test row and delete it afterwards.
- Open **GM_Members** and click **+ New**. Status should default to **Active**, and the Group field should offer the groups from GM_Groups.

### Views the script adds

| List | Views |
| --- | --- |
| GM_Groups | All Items, My groups, Shared groups |
| GM_Members | All Items, Active members by group, Removed members |
| GM_Templates | All Items, My templates |
| GM_SendLog | All Items, Newest first, Sent by me, Sends with failures |

The views only make the lists easier to browse in SharePoint. The agent doesn't use them.

---

## Manual fallback: create the lists by hand

Use this if scripts are blocked. It takes about 30–45 minutes.

**One rule matters most.** SharePoint fixes a column's internal name the first time you save it. So create each column with its **internal name** (for example `GMDescription`), save it, then edit the column and rename it to the **display name** (`Description`). If you type "Description" first, the internal name becomes `Description` and the flows won't find it. The built-in **Title** column already has the right internal name, so just rename it.

### Creating a list

1. On the site, click **+ New > List > Blank list**.
2. Name it exactly as shown (for example `GM_Groups`) and click **Create**.
3. To rename Title: click the **Title** column header, choose **Column settings > Edit**, change the name, and click **Save**.
4. To add each column: click **+ Add column**. For types not shown in the short menu, choose **See all column types**. Enter the internal name, set the options in the table, and click **Save**. Then rename it with **Column settings > Edit**.
5. For **Multiple lines of text** columns: open **More options** and turn **off** "Use enhanced rich text" so the column holds plain text.

Create the lists in this order. GM_Groups must exist before you can add the Group lookup columns.

### GM_Groups

| Create as (internal name) | Rename to | Type | Options |
| --- | --- | --- | --- |
| Title (built-in) | Group name | Single line of text | Already exists, just rename |
| GMDescription | Description | Multiple lines of text | Enhanced rich text **off** |
| GMOwner | Owner | Person | Allow multiple selections **off**, Show photo off |
| GMVisibility | Visibility | Choice | Choices: `Shared`, `Personal` (one per line). Default value: **Shared**. Manual values off |

### GM_Members

| Create as (internal name) | Rename to | Type | Options |
| --- | --- | --- | --- |
| Title (built-in) | Email | Single line of text | Already exists, just rename |
| GMGroup | Group | Lookup | Source list **GM_Groups**, column **Title** (shown as "Group name") |
| GMFirstName | First name | Single line of text | |
| GMLastName | Last name | Single line of text | |
| GMFields | Extra fields | Multiple lines of text | Enhanced rich text **off** |
| GMStatus | Status | Choice | Choices: `Active`, `Removed`. Default value: **Active** |

### GM_Templates

| Create as (internal name) | Rename to | Type | Options |
| --- | --- | --- | --- |
| Title (built-in) | Template name | Single line of text | Already exists, just rename |
| GMSubject | Subject | Single line of text | |
| GMBody | Body | Multiple lines of text | Enhanced rich text **off** |
| GMVariables | Variables | Single line of text | |
| GMOwner | Owner | Person | Allow multiple selections **off** |

### GM_SendLog

| Create as (internal name) | Rename to | Type | Options |
| --- | --- | --- | --- |
| Title (built-in) | Subject | Single line of text | Already exists, just rename |
| GMGroup | Group | Lookup | Source list **GM_Groups**, column **Title** |
| GMTemplateName | Template name | Single line of text | |
| GMSentBy | Sent by | Person | Allow multiple selections **off** |
| GMSentAt | Sent at | Date and time | **Include time: on** |
| GMRecipientCount | Recipients | Number | 0 decimal places, minimum 0 |
| GMSuccessCount | Succeeded | Number | 0 decimal places, minimum 0 |
| GMFailedCount | Failed | Number | 0 decimal places, minimum 0 |
| GMFailedRecipients | Failed recipients | Multiple lines of text | Enhanced rich text **off** |

**Check the internal names.** Go to **Settings (gear) > List settings** and click a column name. The end of the page address shows `Field=GMDescription`, which is the internal name. If one is wrong, delete that column and create it again. Do this before any data or flows depend on it.

**Optional but recommended:** in **List settings > Indexed columns**, add indexes on GM_Members: Title (Email), GMGroup, GMStatus; GM_Groups: Title, GMOwner; GM_SendLog: GMSentAt. Indexes keep the flows working once a list grows past 5,000 rows.

---

## Permissions and visibility (read this)

- **Shared vs Personal is not a SharePoint permission in v1.** A group marked *Personal* is still stored as a normal list item. It is hidden from other people only because the agent and flows filter by **GMOwner**: they show a Personal group only to its owner. The same applies to "My templates". There are no item-level permissions.
- This means **anyone who can open the site can see every group, member and template in SharePoint itself**, including Personal ones. Treat Personal as "kept out of other people's way", not as "private".
- Keep the site's membership small: owners who maintain it, plus whatever account the flows' SharePoint connection uses. Whoever's connection the flows run under needs **Edit** access to all four lists.
- If real privacy is needed later, options include item-level permissions set by the flow when a Personal group is created, or a separate list or site per user. Both add complexity and are out of scope for v1.
- Member emails and names are personal data. Follow your organisation's data-handling rules when deciding who can access this site.

## Things SharePoint does not enforce (the flows do)

- Group name being unique per owner.
- Each email appearing only once per group.
- Emails being lowercased and trimmed.
- `Extra fields` (GMFields) holding valid JSON.
