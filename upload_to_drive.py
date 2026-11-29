import os
import json
import base64
from pathlib import Path

SCOPES = ["https://www.googleapis.com/auth/drive.file"]

def upload_via_service_account(file_path: str, folder_id: str):
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    creds_json = os.environ.get("GDRIVE_SERVICE_ACCOUNT_JSON", "")
    service_account_info = json.loads(creds_json)
    creds = service_account.Credentials.from_service_account_info(
        service_account_info, scopes=SCOPES
    )
    service = build("drive", "v3", credentials=creds)

    file_metadata = {
        "name": os.path.basename(file_path),
        "parents": [folder_id],
    }
    media = MediaFileUpload(file_path, mimetype="video/mp4", resumable=True)
    uploaded = (
        service.files()
        .create(body=file_metadata, media_body=media, fields="id, name, webViewLink")
        .execute()
    )
    print(f"Uploaded via Service Account: {uploaded.get('name')} -> {uploaded.get('webViewLink')}")
    return uploaded

def upload_via_apps_script(file_path: str):
    import requests
    bridge_url = os.environ.get("DRIVE_BRIDGE_URL", "")
    if not bridge_url:
        raise ValueError("Neither GDRIVE_SERVICE_ACCOUNT_JSON nor DRIVE_BRIDGE_URL provided.")
    
    file_bytes = Path(file_path).read_bytes()
    b64 = base64.b64encode(file_bytes).decode("ascii")
    payload = {
        "action": "upload_file",
        "name": os.path.basename(file_path),
        "base64": b64
    }
    r = requests.post(bridge_url, json=payload, timeout=180)
    r.raise_for_status()
    res = r.json()
    print(f"Uploaded via Apps Script Bridge: {res}")
    return res

def upload_to_youtube(file_path: str):
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    client_id = os.environ.get("YT_CLIENT_ID") or os.environ.get("YT_CLIENT_ID_CH4")
    client_secret = os.environ.get("YT_CLIENT_SECRET") or os.environ.get("YT_CLIENT_SECRET_CH4")
    refresh_token = os.environ.get("YT_REFRESH_TOKEN") or os.environ.get("YT_REFRESH_TOKEN_CH4")

    if not (client_id and client_secret and refresh_token):
        print("[Stickman] YouTube API secrets not set for Channel 4; skipping YouTube upload.")
        return None

    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=["https://www.googleapis.com/auth/youtube.upload"],
    )
    yt = build("youtube", "v3", credentials=creds)

    title = "WHO SURVIVES THE CHALLENGE? #shorts #challenge #animation #stickman"
    body = {
        "snippet": {
            "title": title[:100],
            "description": "Daily 60FPS Stickman VS Comparison & Physics Challenge!\n\nSubscribe for daily challenges!\n\n#shorts #stickman #vs #comparison #challenge",
            "tags": ["shorts", "stickman", "vs", "comparison", "challenge", "animation", "60fps"],
            "categoryId": "1",
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(file_path, mimetype="video/mp4", resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    res = None
    while res is None:
        status, res = req.next_chunk()
    vid_id = res.get("id")
    print(f"[Stickman] YouTube Upload Successful: https://youtube.com/watch?v={vid_id}")
    return vid_id

def main():
    file_path = os.environ.get("OUTPUT_MP4", "")
    folder_id = os.environ.get("GDRIVE_FOLDER_ID", "")

    if not file_path or not os.path.exists(file_path):
        # Fallback: look for latest vs_*.mp4
        mp4s = list(Path(".").glob("vs_*_60fps.mp4"))
        if mp4s:
            file_path = str(sorted(mp4s)[-1])
        else:
            raise FileNotFoundError(f"Video file not found: {file_path}")

    print(f"Target file: {file_path}")
    if os.environ.get("GDRIVE_SERVICE_ACCOUNT_JSON"):
        upload_via_service_account(file_path, folder_id)
    elif os.environ.get("DRIVE_BRIDGE_URL"):
        upload_via_apps_script(file_path)

    # Auto Upload to YouTube and write link to history
    try:
        vid_id = upload_to_youtube(file_path)
        if vid_id:
            with open('youtube_latest_upload.json', 'w') as uf:
                json.dump({'video_id': vid_id, 'url': f'https://youtube.com/watch?v={vid_id}'}, uf)
            print(f"[SUCCESS] YouTube URL: https://youtube.com/watch?v={vid_id}")
    except Exception as yt_err:
        print(f"[Stickman] YouTube upload warning: {yt_err}")

if __name__ == "__main__":
    main()
