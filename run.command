#!/bin/bash
# Double-click to start Drive Downloader (keep credentials.json in this same folder)
cd "$(dirname "$0")"
python3 drive_sync.py
