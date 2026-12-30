<p align="center">
  <img src="assets/logo.png" alt="Tin Trunk logo" width="160">
</p>

<h1 align="center">Tin Trunk</h1>

<p align="center">
  Put all your chats in one place and find any message fast,<br>
  in English, Indian languages and Hinglish.
</p>

<p align="center">
  <img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue.svg">
  <img alt="Platforms" src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux-lightgrey.svg">
  <img alt="Status: in development" src="https://img.shields.io/badge/status-in%20development-orange.svg">
</p>

<p align="center">
  <a href="https://discord.gg/VU8RUByEeG">Discord</a> ·
  <a href="docs/project-plan.md">Project plan</a> ·
  <a href="docs/add-an-importer.md">Add an app</a> ·
  <a href="docs/add-a-language.md">Add a language</a> ·
  <a href="CONTRIBUTING.md">Contributing</a>
</p>

---

## Why

You remember a message, but not the app. And you do not know how it was spelled: `kal milte hain`, `kal milthe hai` or `कल मिलते हैं`.

Many homes in India have a tin trunk full of old letters. Tin Trunk is the same thing for your chats.

## Features

- **One search for all chats.** Import the export files of your apps into one local database.
- **Finds other spellings.** A search for `milte` also finds `milthe` and `मिलते`. The exact word comes first.
- **Indian scripts.** Hindi and Kannada work today. More languages are open issues.
- **Filters.** Search by person, chat, app and date.
- **Safe to repeat.** Import a newer export of the same chat, and only the new messages are added.
- **Local only.** No account, no upload, no telemetry, and no dependency except Python.

| App | Export | Status |
| --- | --- | --- |
| WhatsApp | Text file or ZIP, with dates such as 14/03/25 (day first) | Works |
| Instagram | JSON | Works |
| Google Chat | Google Takeout ZIP | Works |
| Email | Mbox file, folder or ZIP | Works |
| Telegram | JSON file, folder or ZIP from Telegram Desktop | Works |
| SMS | XML file or ZIP from the Android app SMS Backup & Restore, without MMS | Works |
| Discord, Slack, Messenger | | Open issues. [You can add one](docs/add-an-importer.md). |

The importers follow public descriptions of the formats and are tested with fake chats. If your own export does not work, open an issue and describe the format with invented messages.

## How it works

```mermaid
flowchart LR
    A[Export file] --> B[Importer<br/>one message at a time]
    B --> C[Folding<br/>one key for many spellings]
    C --> D[(One SQLite file)]
    Q[Your search] --> E[Exact words first,<br/>then other spellings]
    D --> E
```

[`docs/how-it-works.md`](docs/how-it-works.md) explains the code in small steps.

## Install

There is no release yet. Install it from source with Git and [Python](https://www.python.org/downloads/) 3.11 or later.

Windows (PowerShell):

```powershell
git clone https://github.com/The-Pulse-Engine/Tin-Trunk.git
cd Tin-Trunk
python -m venv .venv
.venv\Scripts\python -m pip install -e .
.venv\Scripts\tintrunk --version
```

Linux:

```sh
git clone https://github.com/The-Pulse-Engine/Tin-Trunk.git
cd Tin-Trunk
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/tintrunk --version
```

To type only `tintrunk`, activate the environment: `.venv\Scripts\Activate.ps1` on Windows, `source .venv/bin/activate` on Linux. The examples below assume that you did this.

## Quick start

Make some fake chats and import one. `--home` keeps this test apart from your real data:

```sh
python tools/trunkgen.py samples
tintrunk --home samples/home add "samples/WhatsApp Chat with Asha.zip"
tintrunk --home samples/home find "kal milte"
```

```text
2025-03-14 21:05  whatsapp  Asha  Asha: kal milte hain?

Other spellings

2025-03-14 21:07  whatsapp  Asha  Asha: कल मिलते हैं
2025-03-14 21:06  whatsapp  Asha  Ravi: haan, kal milthe hai
```

For your own chats, leave `--home` out. To get an export in WhatsApp, open a chat and choose **Export chat** in its menu. On Instagram, choose **Download your information** in the settings, with the format JSON. In Telegram Desktop, open a chat and choose **Export chat history**, or choose **Export Telegram data** in the settings for all chats. Select the format JSON. For SMS, use the Android app SMS Backup & Restore, turn on **Add contact names** and make a backup without a password. For Google Chat, download a Google Takeout archive with Google Chat in it. The other products in the archive are ignored. To import its mail too, unpack the archive and add the `.mbox` file.

### Import email

```sh
tintrunk add mail.mbox
tintrunk find "meeting" --app email
```

Mbox imports the subject and the text of emails, groups replies by their message
IDs and includes a short thread ID in the chat title. Plain text takes priority
over HTML; common quoted replies and attachments are omitted, and no remote
images or links are loaded. Unknown character sets fall back to UTF-8 or Windows-1252.

An mbox may contain many emails, but each record is limited to 16 MiB and 300,000
lines. Larger records are reported as skipped. Quoted-text removal relies on
common markers; unusual reply layouts may retain some old text. Tests use
synthetic mbox files, not a live Gmail or Thunderbird export.

## Commands

| Command | What it does |
| --- | --- |
| `tintrunk add <file or folder>` | Import an export. `--tz +05:30` sets the time zone of the phone, if it is not the one of your computer. |
| `tintrunk find <words>` | Search. Filters: `--from`, `--chat`, `--app`, `--after`, `--before`. `--exact` shows only exact whole words. |
| `tintrunk substring status` | Check whether part-of-word search is on. It starts off. |
| `tintrunk substring on` | Estimate the extra space and ask before indexing existing and future messages. |
| `tintrunk substring off` | Remove the extra index and compact the database. |
| `tintrunk find rent --csv rent.csv` | Save up to 50 hits for a spreadsheet. Change the count with `--limit`. Add `--force` to replace an existing file. |
| `tintrunk open` | Search in your browser. Press `?` there to see the keyboard shortcuts. Click a result to see up to ten messages on each side in the same chat. Select Show more to expand both sides again. |
| `tintrunk list` | Show the imported chats |
| `tintrunk people merge "Asha" "asha.r"` | Join two full names. If a name matches several people, choose by app. |
| `tintrunk people split` | Undo the most recent merge. Repeat to undo earlier merges in reverse order. |
| `tintrunk forget <chat>` | Delete a chat from the database. `--person` deletes a person. |
| `tintrunk importers` | List the supported apps |

With part-of-word search on, `tintrunk find estau` finds `restaurant` too.
The command line and web page show these matches after whole words and other
spellings. One- and two-character terms still need a whole word. The extra
index needs SQLite 3.34 or later and can make searches slower.

After a merge, `tintrunk find meeting --from Asha` searches both names, including later
imports. Messages keep their original sender names. Forgetting a person deletes messages
under all their joined names. Split cannot recover deleted messages.

The database is in `%LOCALAPPDATA%\TinTrunk` on Windows and in `~/.local/share/tintrunk` on Linux.

## What it does not do

- It does not log in to an app, and it cannot send a message.
- It does not import photos, videos or locations.
- It does not encrypt the database. Read [`docs/threat-model.md`](docs/threat-model.md) for what this means.

To report a vulnerability, read [`SECURITY.md`](SECURITY.md).

## Contributing

There are open issues for each level: [easy](https://github.com/The-Pulse-Engine/Tin-Trunk/issues?q=is%3Aopen+label%3Aeasy), [medium](https://github.com/The-Pulse-Engine/Tin-Trunk/issues?q=is%3Aopen+label%3Amedium) and [hard](https://github.com/The-Pulse-Engine/Tin-Trunk/issues?q=is%3Aopen+label%3Ahard). If you know an Indian language, you can help with very little code. Read [`CONTRIBUTING.md`](CONTRIBUTING.md) for the setup. To claim an issue or ask a question, comment on it or join the [PulseEngine Discord](https://discord.gg/VU8RUByEeG).

## License

[MIT](LICENSE) © 2026 PulseEngine
