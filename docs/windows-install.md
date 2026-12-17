# Installing Group Mailer on Windows

Group Mailer comes as an installer, `GroupMailer-Setup.exe`. You download it, run it, and Group Mailer appears in your Start menu. No administrator password is needed.

You need:

- A Windows 10 or Windows 11 PC.
- OneDrive running on the PC and signed in to the family Microsoft account (the one everyone shares). That's how every computer sees the same groups and templates.
- To actually send email (not just practise): the classic desktop Outlook app, signed in to the account you want to send from. More on this below.

## 1. Download GroupMailer-Setup.exe

1. Open your web browser and go to the project's Releases page: <https://github.com/Ivanr553/group-mailer/releases>
2. Find the entry called **Latest build** (it has an orange "Pre-release" label; that just means it's the newest version, built automatically). If you see an entry with a version number like **v1.0.0** marked **Latest**, you can use that one instead.
3. Under **Assets**, click **GroupMailer-Setup.exe**. Your browser downloads it.

   Shortcut: <https://github.com/Ivanr553/group-mailer/releases/download/latest/GroupMailer-Setup.exe> downloads the newest build directly.

4. If the browser warns that the file "isn't commonly downloaded" (Microsoft Edge does this), click the **...** next to the warning, then **Keep**. If it asks again, click **Show more**, then **Keep anyway**.

## 2. Run the installer

1. Open your **Downloads** folder and double-click `GroupMailer-Setup.exe`.
2. The first time, Windows may show a blue box saying **Windows protected your PC**. This is normal for small apps that aren't registered (signed) with Microsoft; it doesn't mean anything is wrong. Click **More info** (small text under the message), then **Run anyway**.
3. The installer asks two things, both ticked already. Leave them ticked unless you have a reason not to:
   - **Put a Group Mailer shortcut on the desktop**.
   - **Let Group Mailer save to your OneDrive folder (needed if Windows ransomware protection is on)**. If ransomware protection is on, Windows then asks "Do you want to allow this app to make changes to your device?" once: click **Yes**. If it's off (the usual case), nothing else happens. See [If Windows blocks Group Mailer from saving to OneDrive](#if-windows-blocks-group-mailer-from-saving-to-onedrive) for what this is.
4. Click **Next**, then **Install**. At the end, leave **Open Group Mailer now** ticked and click **Finish**.

There's no administrator password to type: Group Mailer installs for your Windows account only, into

```
C:\Users\<you>\AppData\Local\Programs\Group Mailer
```

(`%LOCALAPPDATA%\Programs\Group Mailer`). Each person who uses Group Mailer under their own Windows account on the same PC runs the installer once.

From now on, open Group Mailer from the **Start menu** (type "Group Mailer") or the desktop shortcut. You can delete `GroupMailer-Setup.exe` from Downloads afterwards.

The app can take a few seconds to open the first time. Don't click it again while you wait.

### If the window is blank or the app says it needs WebView2

Group Mailer draws its window with Microsoft Edge WebView2, which comes with Windows 10 and 11 and is kept up to date by Windows. If it's missing on your PC:

1. Go to <https://developer.microsoft.com/microsoft-edge/webview2/>.
2. Under **Evergreen Bootstrapper**, click **Download**, then run the file you downloaded (`MicrosoftEdgeWebview2Setup.exe`).
3. Open Group Mailer again.

## 3. If Windows Security says it's a virus

Group Mailer isn't signed with a paid certificate, so Microsoft Defender occasionally mistakes a new version for a threat (a "false positive"). If Windows Security says it found a threat in `GroupMailer-Setup.exe` or `GroupMailer.exe`, or the file disappears:

1. Open **Windows Security** (search for it in the Start menu), then **Virus & threat protection**, then **Protection history**.
2. Click the entry for Group Mailer, check it names `GroupMailer-Setup.exe`, `GroupMailer.exe` or `GroupMailerAgent.exe`, then choose **Actions**, **Allow on device** (or **Restore**).
3. Download or run the installer again.

Please also report it to Microsoft so the next version isn't flagged: go to <https://www.microsoft.com/en-us/wdsi/filesubmission>, choose **Home customer**, upload the file, and say it's an incorrectly detected file (false positive) for the app "Group Mailer".

## 4. Check the data folder (first run on each PC)

Group Mailer keeps all groups, templates and send history in one folder. By default this is the **GroupMailer** folder inside the shared OneDrive (for example `C:\Users\<you>\OneDrive\GroupMailer`). Because OneDrive syncs it, every PC signed in to the family account sees the same data.

On each PC, the first time you open the app:

1. Click **Settings** in the left sidebar.
2. Look at **Data folder**. It should be the GroupMailer folder in OneDrive, and the app shows that it found OneDrive.
3. If it shows some other folder (for example because OneDrive wasn't running yet), click to choose a different folder, open your **OneDrive** folder, select the **GroupMailer** folder inside it (create it if this is the very first PC), and confirm.

Every PC must point at the same OneDrive GroupMailer folder, or they won't see each other's groups.

Tips:

- Keep OneDrive running (the cloud icon near the clock). If it's paused or signed out, changes won't reach the other PCs.
- If two people change the same group at the same moment on different PCs, Group Mailer tells you and reloads the latest version instead of overwriting it. If OneDrive ever creates a duplicate copy of a file, Settings lists it under conflicts.

## 5. Practice mode and Outlook mode

Group Mailer has two sending modes, chosen in **Settings** under **Sending mode**:

- **Practice** (the starting setting): nothing is actually sent. Each email is saved as a file in the `outbox` folder inside the GroupMailer data folder, and the app shows "Practice mode: emails are saved, not sent." Use it to try everything safely. After a practice send, **Open outbox folder** shows the saved emails; double-click one to see it as the recipient would.
- **Outlook on this PC**: emails are really sent, through the classic desktop **Outlook** app on this computer, from whatever account Outlook is signed in to. Outlook must be installed and set up on this PC first.

  This works only with **classic Outlook**. The **new Outlook** (and the Mail app or Outlook on the web) can't be used. If Group Mailer says it can't reach Outlook, open Outlook and check for a **New Outlook** switch in the top-right corner: if it's turned on, turn it off to go back to classic Outlook, then try again.

The sending mode is shared through OneDrive, so switching to Outlook mode on one PC affects the others too. A PC without classic Outlook can't send in Outlook mode.

Nothing is ever sent from a single click: every send shows a "Ready to send" preview first and needs you to press **Send to N people**.

## 6. Updating

There's no automatic update. To get a newer version, close Group Mailer, download the newest `GroupMailer-Setup.exe` (step 1) and run it. It replaces the old version in place. Your groups and templates live in OneDrive, not in the app, so nothing is lost.

## Uninstalling

Open **Settings**, then **Apps**, then **Installed apps** (on Windows 10: **Apps & features**), find **Group Mailer**, click **...** (or click it) and choose **Uninstall**. This removes the app and its shortcuts. Your groups, templates and history in the OneDrive GroupMailer folder are left alone, and so are this PC's settings in `%APPDATA%\GroupMailer`.

If you'd allowed Group Mailer through ransomware protection, Windows may ask "Do you want to allow this app to make changes to your device?" once while uninstalling, to remove that permission again. Click **Yes** (or **No**; the uninstall finishes either way).

## For AI tools (optional)

Most people can skip this. The installer also puts **GroupMailerAgent.exe** next to the app, for AI apps (Claude Desktop, LM Studio, VS Code and others) that want to use your groups and templates:

```
C:\Users\<you>\AppData\Local\Programs\Group Mailer\GroupMailerAgent.exe
```

- There's nothing else to download, and it has no Start menu shortcut.
- Don't double-click it: it has no window. The AI app starts it by itself when it needs it.
- It uses the same data folder and the same Practice or Outlook mode as the app.
- Updating Group Mailer updates it too.

How to connect each AI app: [docs/agents/README.md](agents/README.md).

## 7. If something goes wrong

Group Mailer writes a log file on each PC:

```
%APPDATA%\GroupMailer\groupmailer.log
```

To open it: press **Windows key + R**, paste `%APPDATA%\GroupMailer`, and press **Enter**. The folder also holds `local.json`, which remembers this PC's data folder choice. When asking for help, send `groupmailer.log` and say what you clicked and what message you saw.

Common fixes:

- **The app doesn't open, or Windows deleted the file**: see [step 3](#3-if-windows-security-says-its-a-virus). Other antivirus programs may need the same: allow Group Mailer, then run the installer again.
- **The app can't create or save its folder in OneDrive** ("access denied", or Windows shows "Unauthorized changes blocked"): see below.
- **Other PCs don't see my new group**: check OneDrive is running and signed in to the family account on both PCs, and that both point at the same data folder (step 4). Give OneDrive a minute to sync.
- **"Can't reach Outlook"**: see step 5; switch Outlook off "New Outlook", or use Practice mode.

### If Windows blocks Group Mailer from saving to OneDrive

Windows has a ransomware protection called **Controlled folder access**. When it's on, it stops apps it doesn't know from changing files in protected folders: Documents, Pictures, Desktop and, on many PCs, OneDrive. You'll see a notice like "Unauthorized changes blocked" naming `GroupMailer.exe`, and Group Mailer can't create or save its GroupMailer folder.

The installer's **Let Group Mailer save to your OneDrive folder** option allows Group Mailer automatically. If you unticked it, clicked **No** when Windows asked for permission, or the installer said it couldn't do it, allow it by hand:

1. Open **Windows Security** (search for it in the Start menu).
2. Click **Virus & threat protection**.
3. Under **Ransomware protection**, click **Manage ransomware protection**.
4. Click **Allow an app through Controlled folder access** (click **Yes** if Windows asks for permission).
5. Click **Add an allowed app**, then **Recently blocked apps**, and click the **+** next to `GroupMailer.exe`.

   If it isn't listed, choose **Browse all apps** instead and pick `GroupMailer.exe` in `C:\Users\<you>\AppData\Local\Programs\Group Mailer` (paste `%LOCALAPPDATA%\Programs\Group Mailer` into the address bar). If you use AI tools, add `GroupMailerAgent.exe` from the same folder too.

6. Open Group Mailer again.

If these settings are greyed out, your PC's Windows Security is managed by an organisation (or another antivirus program); ask whoever manages it.
