# Kowala (stage 1)

## Install (Windows 10/11)
1. Install Python 3 from python.org. Tick "Add python.exe to PATH".
2. Open the Kowala folder, click the address bar, type `cmd`, press Enter.
3. `py -m pip install -r requirements.txt`
4. `py main.py`

## Google sign-in setup
1. At console.cloud.google.com create a project.
2. Enable "YouTube Data API v3".
3. Set up the OAuth consent screen (External) and add your email as a test user.
4. Create an OAuth client ID of type "Desktop app" and download the JSON.
5. Rename it to `client_secret.json` and put it next to `main.py`.

Permission requested: youtube.force-ssl. It lets the app read and edit your videos.
It is broad, so Google's screen will mention more than title editing.
Never share `client_secret.json` or `token.json`.

## Troubleshooting
- Errors are saved in `kowala.log`.
- While the Google project is in "Testing", you may need to sign in again every 7 days.
- "quotaExceeded": wait until the daily quota resets.
