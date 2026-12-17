# Installing Group Mailer on Windows

Group Mailer is a single file, `GroupMailer.exe`. There is no installer: you download it, put it somewhere handy, and double-click it.

You need:

- A Windows 10 or Windows 11 PC.
- OneDrive running on the PC and signed in to the family Microsoft account (the one everyone shares). That's how every computer sees the same groups and templates.
- A GitHub account that has been given access to the Group Mailer project (ask whoever set it up if you don't have one).
- To actually send email (not just practise): the classic desktop Outlook app, signed in to the account you want to send from. More on this below.

## 1. Download GroupMailer.exe

1. Open your web browser and go to <https://github.com>. Click **Sign in** and sign in with your GitHub account. The project is private, so you must sign in first, or the next page will say "404 This is not the web page you are looking for".
2. Go to the project's Releases page: <https://github.com/Ivanr553/group-mailer/releases>
3. Find the entry called **Latest build** (it has an orange "Pre-release" label; that just means it's the newest version, built automatically). If you see an entry with a version number like **v1.0.0** marked **Latest**, you can use that one instead.
4. Under **Assets**, click **GroupMailer.exe**. Your browser downloads it.

   Shortcut, once you're signed in: <https://github.com/Ivanr553/group-mailer/releases/download/latest/GroupMailer.exe> downloads the newest build directly.

5. If the browser warns that the file "isn't commonly downloaded" (Microsoft Edge does this), click the **...** next to the warning, then **Keep**. If it asks again, click **Show more**, then **Keep anyway**.

## 2. Put it somewhere handy

Open your **Downloads** folder, and move `GroupMailer.exe` to a place you'll remember, for example your **Desktop** or a folder called **Apps** in your Documents.

Don't put the app itself inside the OneDrive GroupMailer folder; that folder is for the app's data.

Optional: right-click `GroupMailer.exe` and choose **Show more options**, then **Send to**, then **Desktop (create shortcut)** to get a shortcut on your desktop. You can also right-click it and choose **Pin to Start**.

## 3. First launch: "Windows protected your PC"

Double-click `GroupMailer.exe`. The first time, Windows shows a blue box saying **Windows protected your PC**. This is normal for small apps that aren't registered with Microsoft (it doesn't mean anything is wrong).

1. Click **More info** (small text under the message).
2. Click **Run anyway**.

Windows remembers your choice, so you only do this once per download. When you download a newer version, you may see it once more.

The app can take a few seconds to open, especially the first time. Don't double-click it again while you wait.

### If the window is blank or the app says it needs WebView2

Group Mailer draws its window with Microsoft Edge WebView2, which comes with Windows 10 and 11 and is kept up to date by Windows. If it's missing on your PC:

1. Go to <https://developer.microsoft.com/microsoft-edge/webview2/>.
2. Under **Evergreen Bootstrapper**, click **Download**, then run the file you downloaded (`MicrosoftEdgeWebview2Setup.exe`).
3. Open Group Mailer again.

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

There's no automatic update. To get a newer version, close Group Mailer, download `GroupMailer.exe` again (step 1), and replace the old file with the new one. Your groups and templates live in OneDrive, not in the app, so nothing is lost.

## For AI tools (optional)

Most people can skip this. To let an AI app (Claude Desktop, LM Studio, VS Code and others) use your groups and templates, also download **GroupMailerAgent.exe** from the same release (under **Assets**, next to GroupMailer.exe; shortcut: <https://github.com/Ivanr553/group-mailer/releases/download/latest/GroupMailerAgent.exe>).

- Put it in the same folder as `GroupMailer.exe` (for example `C:\Users\<you>\Apps\`), not in the OneDrive GroupMailer data folder.
- Don't double-click it: it has no window. The AI app starts it by itself when it needs it.
- It uses the same data folder and the same Practice or Outlook mode as the app.
- When you update Group Mailer, download both files again.

How to connect each AI app: [docs/agents/README.md](agents/README.md).

## 7. If something goes wrong

Group Mailer writes a log file on each PC:

```
%APPDATA%\GroupMailer\groupmailer.log
```

To open it: press **Windows key + R**, paste `%APPDATA%\GroupMailer`, and press **Enter**. The folder also holds `local.json`, which remembers this PC's data folder choice. When asking for help, send `groupmailer.log` and say what you clicked and what message you saw.

Common fixes:

- **The app doesn't open, or Windows deleted the file**: some antivirus programs are suspicious of new, unsigned apps. Download it again and, if your antivirus blocks it, choose to allow it.
- **Other PCs don't see my new group**: check OneDrive is running and signed in to the family account on both PCs, and that both point at the same data folder (step 4). Give OneDrive a minute to sync.
- **"Can't reach Outlook"**: see step 5; switch Outlook off "New Outlook", or use Practice mode.
