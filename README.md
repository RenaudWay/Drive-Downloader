# Drive Downloader

A small desktop app that downloads **every file in a Google Drive folder** to your computer, through the official Google Drive API.

Paste a folder link (or its ID), choose where to save, and press **Start Download**.

- Downloads **1 to 5 files at the same time**
- **Resumes** files that were interrupted, and skips files that are already complete
- **Retries** each file up to 3 times if the connection drops
- Shows total progress, speed, and which files are downloading right now
- Works with shared drives, and asks Google for **read-only** access

It downloads the files directly inside the chosen folder; it doesn't go into sub-folders.

## Setup

You need **Python 3.10 or later** (with Tk, which the python.org installer includes).

```bash
pip3 install -r requirements.txt
```

### Make your own `credentials.json`

The app signs in to Google with your own OAuth client. This file is private: keep it out of GitHub (the `.gitignore` already does).

1. Go to the [Google Cloud Console](https://console.cloud.google.com/) and create a project (or pick one).
2. **APIs & Services › Library**: find **Google Drive API** and press **Enable**.
3. **APIs & Services › OAuth consent screen**: choose **External**, fill in the app name and your email, and add yourself under **Test users**.
4. **APIs & Services › Credentials › Create credentials › OAuth client ID**, application type **Desktop app**.
5. Press **Download JSON**, rename the file to `credentials.json`, and put it in this folder, next to `drive_sync.py`.

The first time you press Start, your browser opens for you to sign in and allow read-only access. The app then saves `token.json` next to it so you don't have to sign in every time. Delete `token.json` to sign out.

## Run

```bash
python3 drive_sync.py
```

On a Mac you can also double-click `run.command`.

Run it from this folder: it looks for `credentials.json` and `token.json` in the current folder.

## Notes

- Google Docs, Sheets and Slides have no file size in Drive, so they are skipped. Ordinary files (video, audio, images, PDFs, zips…) are downloaded as they are.
- It asks Google to download files even if Google has flagged them as possibly harmful (`acknowledgeAbuse=true`), so only use it on folders you trust.

## Licence

Drive Downloader is free software: you can use, share and change it under the terms of the **GNU General Public License v3 or later**. See [LICENSE](LICENSE). If you share a changed version, you share its source code too.

It comes with **no warranty**, as the licence explains.

Made by RenaudWay Corp, with help from Gemini.
