import os
import sys
import json
import re
import urllib.request
from pathlib import Path

STICKMAN_FOLDER_ID = os.environ.get("STICKMAN_FOLDER_ID", "1wl7lxIBlvI94cggPEoa_0bgXHdS_1LUK")
HISTORY_FILE = Path("history_stickman_uploads.json")

def load_history():
    if HISTORY_FILE.exists():
        try:
            return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        except Exception:
            return []
    return []

def record_history(file_id: str, file_name: str, yt_video_id: str):
    hist = load_history()
    hist.append({
        "drive_file_id": file_id,
        "file_name": file_name,
        "yt_video_id": yt_video_id
    })
    HISTORY_FILE.write_text(json.dumps(hist[-100:], indent=2), encoding="utf-8")

def list_drive_videos(folder_id: str):
    files = []

    # 1. Primary: embeddedfolderview lists ALL items (avoids the ~50-item cap on /drive/folders/)
    emb_url = f"https://drive.google.com/embeddedfolderview?id={folder_id}#list"
    print(f"[Stickman] Checking Drive folder (full list): {emb_url}", flush=True)
    try:
        req = urllib.request.Request(emb_url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
        html = urllib.request.urlopen(req, timeout=30).read().decode('utf-8', errors='ignore')
        entries = re.findall(
            r'href="https://drive\.google\.com/file/d/([a-zA-Z0-9_-]+)/[^"]*"[^>]*>.*?<div class="flip-entry-title">([^<]+)</div>',
            html,
            re.S,
        )
        for fid, raw_name in entries:
            name = raw_name.strip()
            if name.lower().endswith('.mp4') and not any(f['id'] == fid for f in files):
                files.append({'name': name, 'id': fid})
    except Exception as e:
        print(f"[Stickman] embeddedfolderview failed ({e}); trying standard folder page...", flush=True)

    # 2. Fallback: standard folder HTML
    if not files:
        url = f"https://drive.google.com/drive/folders/{folder_id}"
        print(f"[Stickman] Checking Drive folder: {url}", flush=True)
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
        try:
            html = urllib.request.urlopen(req, timeout=30).read().decode('utf-8', errors='ignore')
        except Exception as e:
            print(f"[Stickman] Failed to read Drive folder: {e}", flush=True)
            return []

        for item in re.finditer(r'aria-label="([^"]*\.mp4)[^"]*"', html):
            name = item.group(1).strip()
            snippet = html[item.start():item.start()+600]
            m_id = re.search(r'data-id="([a-zA-Z0-9_-]+)"', snippet)
            if m_id:
                fid = m_id.group(1)
                if not any(f['id'] == fid for f in files):
                    files.append({'name': name, 'id': fid})

    print(f"[Stickman] Found {len(files)} MP4 files in Drive folder:", flush=True)
    for f in files:
        print(f"   -> {f['name']} (ID: {f['id']})", flush=True)
    return files

def download_video(file_id: str, dest_path: Path):
    print(f"[Stickman] Downloading {dest_path.name} from Google Drive...", flush=True)
    url = f"https://drive.usercontent.google.com/download?id={file_id}&export=download&confirm=t"
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=120) as resp:
        with open(dest_path, "wb") as f_out:
            while True:
                chunk = resp.read(1024 * 1024)
                if not chunk:
                    break
                f_out.write(chunk)
    size_mb = dest_path.stat().st_size / (1024 * 1024)
    print(f"[Stickman] Download complete: {size_mb:.2f} MB", flush=True)

def format_clean_title(filename: str) -> str:
    stem = Path(filename).stem
    stem = re.sub(r'^\d{4}-\d{2}-\d{2}[-_]?', '', stem)
    # Strip trailing version / render tags like _v2, _v3, _v4, -final, _60fps, etc.
    while True:
        cleaned = re.sub(r'(?i)[-_ ]+(v\d+|final|demo|60fps|30fps|9x16|16x9|hd|4k)$', '', stem)
        if cleaned == stem:
            break
        stem = cleaned
    words = [w.capitalize() for w in re.split(r'[-_ ]+', stem) if w]
    title_text = " ".join(words)
    if "vs" in title_text.lower():
        title_text = re.sub(r'(?i)\bvs\b', 'VS', title_text)
    full_title = f"{title_text} #shorts #stickman #vs #challenge"
    return full_title[:100]

def upload_to_youtube(file_path: str, custom_title: str = None):
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    client_id = os.environ.get("YT_CLIENT_ID_CH4") or os.environ.get("YT_CLIENT_ID")
    client_secret = os.environ.get("YT_CLIENT_SECRET_CH4") or os.environ.get("YT_CLIENT_SECRET")
    refresh_token = os.environ.get("YT_REFRESH_TOKEN_CH4") or os.environ.get("YT_REFRESH_TOKEN")

    if not (client_id and client_secret and refresh_token):
        print("[Stickman] YouTube API secrets not set for Channel 4; skipping upload.")
        return None

    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
    )
    yt = build("youtube", "v3", credentials=creds)

    upload_mode = os.environ.get("UPLOAD_MODE", "auto").strip().lower()
    title = custom_title or "WHO SURVIVES THE CHALLENGE? #shorts #challenge #animation #stickman"
    body = {
        "snippet": {
            "title": title[:100],
            "description": f"{title}\n\nDaily 60FPS Stickman VS Comparison & Physics Challenge!\n\nSubscribe for daily challenges!\n\n#shorts #stickman #vs #comparison #challenge",
            "tags": ["shorts", "stickman", "vs", "comparison", "challenge", "animation", "60fps"],
            "categoryId": "1",
        },
        "status": {
            "privacyStatus": "unlisted" if upload_mode == "upload_unlisted" else "public",
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(file_path, mimetype="video/mp4", resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    res = None
    while res is None:
        status, res = req.next_chunk()
    vid_id = res.get("id")
    print(f"[Stickman] YouTube Upload Successful ({upload_mode}): https://youtube.com/watch?v={vid_id}")
    if upload_mode == "upload_unlisted" and vid_id:
        Path("history_stickman_unlisted.json").write_text(json.dumps({"video_id": vid_id, "published": False}), encoding="utf-8")
    return vid_id

def publish_unlisted_stickman():
    p = Path("history_stickman_unlisted.json")
    if not p.exists():
        print("[Stickman] No unlisted video pending publish.")
        return
    st = json.loads(p.read_text(encoding="utf-8"))
    if st.get("published") or not st.get("video_id"):
        print("[Stickman] Already published.")
        return
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    client_id = os.environ.get("YT_CLIENT_ID_CH4") or os.environ.get("YT_CLIENT_ID")
    client_secret = os.environ.get("YT_CLIENT_SECRET_CH4") or os.environ.get("YT_CLIENT_SECRET")
    refresh_token = os.environ.get("YT_REFRESH_TOKEN_CH4") or os.environ.get("YT_REFRESH_TOKEN")
    creds = Credentials(token=None, refresh_token=refresh_token, token_uri="https://oauth2.googleapis.com/token", client_id=client_id, client_secret=client_secret)
    yt = build("youtube", "v3", credentials=creds)
    yt.videos().update(part="status", body={"id": st["video_id"], "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}}).execute()
    st["published"] = True
    p.write_text(json.dumps(st), encoding="utf-8")
    print(f"[Stickman] LIVE PUBLIC: https://youtube.com/watch?v={st['video_id']}")

def main():
    if os.environ.get("UPLOAD_MODE", "auto").strip().lower() == "make_public":
        publish_unlisted_stickman()
        return
    print("======================================================================")
    print("  CHANNEL 4: STICK CLASH ARENA (GOOGLE DRIVE -> YOUTUBE)             ")
    print("======================================================================")

    # 1. First, check if Faraz Sir uploaded a video to Drive folder
    folder_id = os.environ.get("STICKMAN_FOLDER_ID", STICKMAN_FOLDER_ID)
    drive_files = list_drive_videos(folder_id)
    history = load_history()
    uploaded_ids = {h.get("drive_file_id") for h in history}

    unseen = [f for f in drive_files if f['id'] not in uploaded_ids]

    if unseen:
        chosen = unseen[0]
        print(f"[Stickman] Found new Drive video: {chosen['name']} (ID: {chosen['id']})", flush=True)
        local_path = Path(chosen['name'])
        download_video(chosen['id'], local_path)
        title = format_clean_title(chosen['name'])
        print(f"[Stickman] Title: {title}", flush=True)
        vid_id = upload_to_youtube(str(local_path), custom_title=title)
        if vid_id:
            record_history(chosen['id'], chosen['name'], vid_id)
        return

    # 2. Fallback: if no new video on Drive, upload newly rendered local video
    file_path = os.environ.get("OUTPUT_MP4", "")
    if not file_path or not os.path.exists(file_path):
        mp4s = list(Path(".").glob("vs_*_60fps.mp4"))
        if mp4s:
            file_path = str(max(mp4s, key=lambda p: p.stat().st_mtime))

    if file_path and os.path.exists(file_path):
        print(f"[Stickman] Uploading newly rendered video: {file_path}", flush=True)
        upload_to_youtube(file_path)
        return

    print("[Stickman] No video available to upload today.", flush=True)

if __name__ == "__main__":
    main()
