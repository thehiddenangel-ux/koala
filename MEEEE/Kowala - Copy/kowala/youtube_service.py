from pathlib import Path
from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

ROOT = Path(__file__).resolve().parent.parent
SECRET, TOKEN = ROOT / "client_secret.json", ROOT / "token.json"
SCOPES = ["https://www.googleapis.com/auth/youtube.force-ssl"]


class YouTube:
    api = None

    def connect(self):
        creds = None
        if TOKEN.exists():
            creds = Credentials.from_authorized_user_file(str(TOKEN), SCOPES)
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except RefreshError:
                creds = None
        if not creds or not creds.valid:
            if not SECRET.exists():
                raise FileNotFoundError(f"client_secret.json is missing. Put it in {ROOT}")
            flow = InstalledAppFlow.from_client_secrets_file(str(SECRET), SCOPES)
            creds = flow.run_local_server(port=0, timeout_seconds=300)
        TOKEN.write_text(creds.to_json())
        self.api = build("youtube", "v3", credentials=creds)

    def disconnect(self):
        TOKEN.unlink(missing_ok=True)
        self.api = None

    def load(self):
        """Return (channel name, every uploaded video)."""
        items = self.api.channels().list(part="snippet,contentDetails", mine=True).execute().get("items")
        if not items:
            raise RuntimeError("This Google account has no YouTube channel.")
        playlist = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
        videos, page = [], None
        while True:
            res = self.api.playlistItems().list(
                part="contentDetails", playlistId=playlist,
                maxResults=50, pageToken=page).execute()
            ids = [i["contentDetails"]["videoId"] for i in res.get("items", [])]
            if ids:
                videos += self.api.videos().list(
                    part="snippet,status,contentDetails,statistics", id=",".join(ids)).execute()["items"]
            page = res.get("nextPageToken")
            if not page:
                return items[0]["snippet"]["title"], videos

    def set_title(self, video_id, title):
        """Change only the title. Returns the snippet YouTube confirms."""
        items = self.api.videos().list(part="snippet", id=video_id).execute()["items"]
        if not items:
            raise RuntimeError("Video not found. Press Refresh.")
        old = items[0]["snippet"]
        keep = ("categoryId", "description", "tags", "defaultLanguage", "defaultAudioLanguage")
        snippet = {k: old[k] for k in keep if k in old}
        snippet["title"] = title
        res = self.api.videos().update(
            part="snippet", body={"id": video_id, "snippet": snippet}).execute()
        return res["snippet"]

    def set_thumbnail(self, video_id, path):
        media = MediaFileUpload(path)
        return self.api.thumbnails().set(videoId=video_id, media_body=media).execute()

    def set_schedule(self, video_id, publish_at):
        """publish_at is a UTC string, or None to cancel a schedule."""
        items = self.api.videos().list(part="status", id=video_id).execute()["items"]
        if not items or items[0]["status"]["privacyStatus"] != "private":
            raise RuntimeError("Only Private videos can be scheduled.")
        old = items[0]["status"]
        keep = ("embeddable", "license", "publicStatsViewable",
                "selfDeclaredMadeForKids", "containsSyntheticMedia")
        status = {k: old[k] for k in keep if k in old}
        status["privacyStatus"] = "private"
        if publish_at:
            status["publishAt"] = publish_at
        res = self.api.videos().update(
            part="status", body={"id": video_id, "status": status}).execute()
        return res["status"]
