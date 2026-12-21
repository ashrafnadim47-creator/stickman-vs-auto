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

def _strip_drive_label(raw_name: str) -> str:
    return re.sub(
        r'\s+(Shared folder|Video Shared|Unknown Shared|Image Shared|Text Shared|Compressed archive Shared|Audio Shared|PDF Shared|Shared)\s*$',
        '',
        str(raw_name),
        flags=re.IGNORECASE,
    ).strip()

def list_drive_items(folder_id: str):
    url = f"https://drive.google.com/drive/folders/{folder_id}"
    print(f"[Stickman] Checking Drive folder: {url}", flush=True)
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
    try:
        html = urllib.request.urlopen(req, timeout=30).read().decode('utf-8', errors='ignore')
    except Exception as e:
        print(f"[Stickman] Failed to read Drive folder: {e}", flush=True)
        return [], []

    mp4_files = []
    json_files = []
    seen = set()
    for item in re.finditer(r'aria-label="([^"]+)"', html):
        raw_name = item.group(1).strip()
        clean_name = _strip_drive_label(raw_name)
        snippet = html[item.start():item.start()+700]
        m_id = re.search(r'data-id="([a-zA-Z0-9_-]{15,})"', snippet)
        if not m_id:
            continue
        fid = m_id.group(1)
        if fid in seen:
            continue
        seen.add(fid)
        low = clean_name.lower()
        if low.endswith(".mp4"):
            mp4_files.append({'name': clean_name, 'id': fid})
        elif low.endswith(".json"):
            json_files.append({'name': clean_name, 'id': fid})

    print(f"[Stickman] Found {len(mp4_files)} MP4 files and {len(json_files)} JSON metadata files.", flush=True)
    return mp4_files, json_files

def find_matching_metadata(video_name: str, json_files: list) -> dict:
    stem = Path(video_name).stem.lower()
    exact_names = {
        f"{stem}_metadata.json",
        f"{stem}-metadata.json",
        f"{stem}_meta.json",
        f"{stem}.json",
    }
    matched = next((j for j in json_files if j['name'].lower() in exact_names), None)
    if not matched:
        prefix_matches = []
        for j in json_files:
            j_stem = re.sub(r'[-_](meta|metadata)$', '', Path(j['name']).stem.lower()).strip(' _-')
            if j_stem and (stem == j_stem or stem.startswith(j_stem + "_") or stem.startswith(j_stem + "-")):
                prefix_matches.append((len(j_stem), j))
        if prefix_matches:
            prefix_matches.sort(key=lambda pair: pair[0], reverse=True)
            matched = prefix_matches[0][1]

    if not matched:
        return {}

    print(f"[Stickman] Loading metadata JSON: {matched['name']} (ID: {matched['id']})", flush=True)
    url = f"https://drive.usercontent.google.com/download?id={matched['id']}&export=download&confirm=t"
    try:
        raw = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30).read().decode('utf-8', errors='replace')
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception as e:
        print(f"[Stickman] Metadata JSON load warning: {e}", flush=True)
        return {}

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
    words = [w.capitalize() for w in re.split(r'[-_ ]+', stem) if w]
    title_text = " ".join(words)
    if "vs" in title_text.lower():
        title_text = re.sub(r'(?i)\bvs\b', 'VS', title_text)
    full_title = f"{title_text} #shorts #stickman #vs #challenge"
    return full_title[:100]

def upload_to_youtube(file_path: str, custom_title: str = None, custom_desc: str = None, custom_tags: list = None):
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
    title = (custom_title or "WHO SURVIVES THE CHALLENGE? #shorts #challenge #animation #stickman").strip()[:100]
    description = (custom_desc or f"{title}\n\nDaily 60FPS Stickman VS Comparison & Physics Challenge!\n\nSubscribe for daily challenges!\n\n#shorts #stickman #vs #comparison #challenge").strip()
    tags = custom_tags if isinstance(custom_tags, list) and custom_tags else ["shorts", "stickman", "vs", "comparison", "challenge", "animation", "60fps"]
    clean_tags = [re.sub(r'[<>]', '', str(t)).strip() for t in tags if str(t).strip()][:25]

    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": clean_tags,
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

    folder_id = os.environ.get("STICKMAN_FOLDER_ID", STICKMAN_FOLDER_ID)
    drive_files, json_files = list_drive_items(folder_id)
    history = load_history()
    uploaded_ids = {h.get("drive_file_id") for h in history}

    unseen = [f for f in drive_files if f['id'] not in uploaded_ids]

    chosen = None
    meta = {}
    for candidate in unseen:
        cand_meta = find_matching_metadata(candidate['name'], json_files)
        name_low = candidate['name'].lower()
        if not cand_meta and re.search(r'(^|[-_ ])(demo|test|sample)([-_ .]|$)', name_low):
            print(f"[Stickman] Skipping demo/test file without metadata: {candidate['name']}", flush=True)
            continue
        chosen = candidate
        meta = cand_meta
        break

    if chosen:
        print(f"[Stickman] Found new Drive video: {chosen['name']} (ID: {chosen['id']})", flush=True)
        local_path = Path(chosen['name'])
        download_video(chosen['id'], local_path)
        title = meta.get("title") or format_clean_title(chosen['name'])
        desc = meta.get("description")
        tags = meta.get("tags")
        print(f"[Stickman] Title: {title}", flush=True)
        print(f"[Stickman] Metadata loaded: {bool(meta)}", flush=True)
        vid_id = upload_to_youtube(str(local_path), custom_title=title, custom_desc=desc, custom_tags=tags)
        if vid_id:
            record_history(chosen['id'], chosen['name'], vid_id)
        return

    print("[Stickman] No new Drive video found. Checking local rendered video...", flush=True)
    file_path = os.environ.get("OUTPUT_MP4", "")
    if not file_path or not os.path.exists(file_path):
        mp4s = list(Path(".").glob("vs_*_60fps.mp4"))
        if mp4s:
            file_path = str(sorted(mp4s)[-1])

    if file_path and os.path.exists(file_path):
        print(f"[Stickman] Uploading local rendered video: {file_path}", flush=True)
        upload_to_youtube(file_path)
    else:
        print("[Stickman] No video available to upload today.", flush=True)

if __name__ == "__main__":
    main()
