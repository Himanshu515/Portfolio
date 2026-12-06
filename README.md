# Portfolio

Flask site for Himanshu Joshi. Runs on PythonAnywhere: `server.py` is the app, pages live in `templates/`, and the browser games are in `static/projects/` and `static/playables/`.

## Contact form and email

Messages from "Let's talk" are saved to `~/database.csv` (a plain backup), added to the admin inbox, and a heads-up email goes to the address in `MAIL_TO` (`mailer.py`). That email links straight to the conversation in the portal; you answer from the portal.

The mail login is kept out of the code, in `~/mail_secrets.json` on the server:

```json
{"user": "your.gmail.address@gmail.com", "app_password": "xxxx xxxx xxxx xxxx"}
```

- Use a Gmail **App Password** (Google Account > Security > 2-Step Verification > App passwords), never the normal password.
- Check sending works with `cd ~/himanshujoshi && python3 send_test_mail.py`.
- If email ever fails, the visitor still sees the thank-you page, the message is still saved, and the reason is written to `~/mail_errors.log`.

## Admin portal (private inbox)

`/admin` lets you read, reply to, search, star, archive and delete the conversations that come in through "Let's talk".

It is invisible to everyone else: until a browser has been **paired**, every `/admin` address (except the pairing page) answers with a plain "Not Found", exactly like any missing page.

First-time setup, in the PythonAnywhere Bash console:

```bash
cd ~/himanshujoshi && python3 admin_setup.py
```

It asks for a password (hidden), then prints a one-time pairing code. On your PC, open `https://himanshu515.pythonanywhere.com/admin/pair`, enter the code, then sign in with the password.

Other commands (all `python3 admin_setup.py ...`): no argument = new pairing code for another browser, `passwd` = change the password (unpairs everything), `devices` = list paired browsers, `revoke <id>` / `revoke-all` = lock browsers out. The same controls are on the Devices page in the portal.

### On your phone (Android app)

The portal has a phone layout (bottom folder bar, avatar rows, a reply box pinned above the keyboard). The Android app `HJ Inbox` (project and build script in `Portfolio\android-app\`, installable file `HJ-Inbox.apk`) is a thin window onto exactly this `/admin` area. It stores no password and no messages, it is simply one more paired browser: pair it once with a code from `python3 admin_setup.py`, then sign in. It shows up on the Devices page as "My phone" and can be revoked there like any other browser. In the app, the sign-in survives closing the app (up to 12 hours; idle sign-out after 2 hours still applies) and "Export CSV" is hidden.

**Notifications:** even with the app closed, the phone asks the portal about every 15 minutes (Android's shortest background interval) whether a new message arrived (`POST /admin/notify`). It needs only the phone's pairing, not your sign-in, so it never keeps your sign-in alive, and the answer holds counts and the sender's name, never message text. The same call also checks Gmail for visitors' email answers. Tapping the notification opens that conversation (after the password, if you were signed out). Nothing is sent to Google or any third party.

**Good-morning message:** every day at about 8:00 (phone time) the app shows one motivational sentence, chosen from a list of 60 inside the app (`Morning.java`), so no server is involved. It is sent once a day, never after midday, and can be switched off with the "Morning motivation" category in the phone's notification settings for HJ Inbox.

**If the app ever closes unexpectedly:** the next time it opens it shows what happened, with a "Copy details" button.

### Editing the website from the app

In the app (or any paired browser) the **Website** area lets you change the site without touching files: add, edit, reorder, hide and delete **mini projects** and **apps** (cover picture, screenshots, videos, description, even a playable web version), manage the **playables**, and edit the **page texts** (About, home roles, introductions, phone, email, LinkedIn, Instagram, your photo). Changes are live straight away.

- Where it is stored: `content.py` keeps the lists in the database (`meta` keys `content_*`). Until something is changed, the built-in lists in `site_defaults.py` are used, and if the stored copy is ever unreadable the site falls back to them, so public pages cannot break.
- Uploads: pictures and videos go to `static/assets/images/u-<random>.<ext>` (the type is decided by the file's first bytes). A playable's page goes to `~/hj_playables/<name>.html` and a mini project's web version to `~/hj_demos/<name>.html`, both outside the web folder.
- Playables are shown through `/play/<name>`, which adds a browser **sandbox** (no access to this site's cookies or pages). Web versions of mini projects are served at `/demo/<name>`.

### Playframe Interactive sync

Playables published on Playframe's showcase page (`https://playframeinteractive.vercel.app/work`, one `<iframe src="/demos/<name>.html">` each) are copied to the Playables page automatically. Because a free PythonAnywhere account may only visit a short list of websites (Playframe is not on it), **the app on your phone does the fetching**: about every 30 minutes (with the new-message check), when you open the inbox, and when you tap **Sync now** (Website -> Playables). It only downloads what changed (ETags), keeps your own playables untouched, hides (never deletes) playables that Playframe removes, and hides the older copy of a playable that Playframe renamed. The server can also do it itself if the account ever gets open internet access (**Try a sync from the server**, or `python3 sync_playframe.py`). Playframe's address and page name can be changed in Playables -> Playframe settings.

### GitHub

The whole site is in the GitHub repository **Himanshu515/Portfolio**. It is kept up to date in two ways:

- **From this PC** (code, templates, pictures you change in this folder): a Windows scheduled task, "Portfolio GitHub Auto-Sync", runs `tools/auto_sync.ps1` at sign-in and every 15 minutes. It commits whatever changed and pushes it (`.gitignore` keeps secrets, databases, the visitor messages and update zips out). Its log is `%LOCALAPPDATA%\PortfolioAutoSync\sync.log`. Remove it with `powershell -ExecutionPolicy Bypass -File tools\install_auto_sync.ps1 -Remove`.
- **From the app** (everything you change in the Website editor): `github_backup.py` copies it to the same repository a few seconds after each change: `site-data/site.json` (projects, apps, playables list, texts), `site-data/playables/`, `site-data/demos/` and the uploaded pictures and videos in `static/assets/images/u-*` (files over 25 MB are left out). It needs a GitHub token that can only write the contents of that one repository: make it on GitHub (Settings -> Developer settings -> Fine-grained tokens -> only the `Portfolio` repository -> Contents: Read and write), then run `python3 github_setup.py` in the PythonAnywhere console and paste it (hidden). The token is saved only in `~/github_secrets.json`.

To restore the app-edited content from GitHub: clone the repository, then `python3 restore_content.py <the cloned folder>`.

### Whole conversations in the portal

Replies are sent from the portal (from your Gmail address). Each one carries a secret tagged address in its Reply-To, like `you+hjc12ab34cd56@gmail.com`; Gmail delivers it to your normal inbox. When the person answers, the portal finds that answer in Gmail and files it into the same conversation. The answer also stays in your Gmail.

- **Only answers to your portal replies are imported.** An email counts if it points at an email the portal sent (reply headers) or was sent to the secret tagged address. The rest of your Gmail is never imported or read beyond headers, nothing is marked as read, moved or deleted.
- **When it checks:** by itself once a minute while the portal is open, and whenever you press **Check mail**. Nothing is lost while the portal is closed: the answers wait in Gmail and are filed at the next check. `python3 sync_mail.py` checks right now from the console; it can also be set as a daily task on the PythonAnywhere Tasks tab.
- `python3 sync_mail.py --check` only tests the Gmail login (read-only, reads no emails).
- If checking fails (for example the app password changed), the Devices page says why in plain words, and the site keeps working.

Where things live (all outside the website folder, so they can never be downloaded): `~/messages.db` (the inbox), `~/admin_secrets.json` (password hash and signing key), `~/mail_secrets.json` (Gmail login), `~/database.csv` and `~/mail_errors.log`.
