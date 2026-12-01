"""
cinematic/publisher.py
Upload a finished .mp4 to Instagram Reels and / or TikTok.

Instagram: Meta Content Publishing API (v21.0)
  Requires:  INSTAGRAM_PAGE_ID, INSTAGRAM_ACCESS_TOKEN  (env vars)
  Flow:      1. POST /media  (upload container)
             2. Poll until status == FINISHED
             3. POST /media_publish

TikTok:    TikTok for Developers Content Posting API
  Requires:  TIKTOK_ACCESS_TOKEN  (env var)
  Flow:      1. POST /v2/post/publish/inbox/video/init/   (init upload)
             2. PUT chunk to upload_url
             3. POST /v2/post/publish/status/fetch/  (poll)
"""

from __future__ import annotations
import os
import time
import httpx
from pathlib import Path
from typing import Optional, Dict, Any, List


# ── env vars ─────────────────────────────────────────────────────────────────
INSTAGRAM_PAGE_ID       = os.getenv("INSTAGRAM_PAGE_ID", "")
INSTAGRAM_ACCESS_TOKEN  = os.getenv("INSTAGRAM_ACCESS_TOKEN", "")
TIKTOK_ACCESS_TOKEN     = os.getenv("TIKTOK_ACCESS_TOKEN", "")

INSTAGRAM_API_VERSION   = "v21.0"
INSTAGRAM_BASE          = f"https://graph.facebook.com/{INSTAGRAM_API_VERSION}"
TIKTOK_BASE             = "https://open.tiktokapis.com"


# ── Instagram ─────────────────────────────────────────────────────────────────

def publish_instagram_reels(
    video_path: Path,
    caption: str,
    video_public_url: str,         # Instagram requires a public URL, not direct upload
    cover_url: Optional[str] = None,
    share_to_feed: bool = True,
) -> Dict[str, Any]:
    """
    Publish a Reel to Instagram via the Content Publishing API.

    NOTE: Instagram does NOT accept direct file uploads — the video must be at
    a publicly accessible URL.  Upload the assembled .mp4 to FAL storage or
    S3 first and pass that URL as `video_public_url`.

    Returns dict with 'media_id' and 'permalink'.
    """
    if not INSTAGRAM_PAGE_ID or not INSTAGRAM_ACCESS_TOKEN:
        raise EnvironmentError(
            "INSTAGRAM_PAGE_ID and INSTAGRAM_ACCESS_TOKEN must be set."
        )

    with httpx.Client(timeout=60) as client:
        # Step 1: Create media container
        container_resp = client.post(
            f"{INSTAGRAM_BASE}/{INSTAGRAM_PAGE_ID}/media",
            data={
                "media_type":    "REELS",
                "video_url":     video_public_url,
                "caption":       caption,
                "share_to_feed": "true" if share_to_feed else "false",
                **({"cover_url": cover_url} if cover_url else {}),
                "access_token":  INSTAGRAM_ACCESS_TOKEN,
            },
        )
        container_resp.raise_for_status()
        container_id = container_resp.json()["id"]
        print(f"[publisher:instagram] Container created: {container_id}")

        # Step 2: Poll until processing is complete
        for _ in range(30):
            status_resp = client.get(
                f"{INSTAGRAM_BASE}/{container_id}",
                params={
                    "fields":        "status_code,status",
                    "access_token":  INSTAGRAM_ACCESS_TOKEN,
                },
            )
            status_resp.raise_for_status()
            status = status_resp.json().get("status_code", "")
            print(f"[publisher:instagram] Status: {status}")
            if status == "FINISHED":
                break
            if status in ("ERROR", "EXPIRED"):
                raise RuntimeError(f"Instagram media processing failed: {status_resp.json()}")
            time.sleep(10)
        else:
            raise TimeoutError("Instagram media container did not finish processing.")

        # Step 3: Publish
        publish_resp = client.post(
            f"{INSTAGRAM_BASE}/{INSTAGRAM_PAGE_ID}/media_publish",
            data={
                "creation_id": container_id,
                "access_token": INSTAGRAM_ACCESS_TOKEN,
            },
        )
        publish_resp.raise_for_status()
        media_id = publish_resp.json()["id"]
        print(f"[publisher:instagram] Published: media_id={media_id}")

        # Step 4: Fetch permalink
        detail_resp = client.get(
            f"{INSTAGRAM_BASE}/{media_id}",
            params={
                "fields":       "id,permalink",
                "access_token": INSTAGRAM_ACCESS_TOKEN,
            },
        )
        detail = detail_resp.json()
        return {
            "platform":  "instagram",
            "media_id":  media_id,
            "permalink": detail.get("permalink", ""),
        }


# ── TikTok ───────────────────────────────────────────────────────────────────

def publish_tiktok(
    video_path: Path,
    title: str,
    privacy_level: str = "PUBLIC_TO_EVERYONE",
    disable_comment: bool = False,
    disable_duet: bool = False,
    disable_stitch: bool = False,
) -> Dict[str, Any]:
    """
    Publish a video to TikTok via the Content Posting API (direct upload).
    Returns dict with 'publish_id' and 'share_url'.
    """
    if not TIKTOK_ACCESS_TOKEN:
        raise EnvironmentError("TIKTOK_ACCESS_TOKEN must be set.")

    video_path = Path(video_path)
    file_size  = video_path.stat().st_size
    chunk_size = 10 * 1024 * 1024    # 10 MB chunks

    headers = {
        "Authorization": f"Bearer {TIKTOK_ACCESS_TOKEN}",
        "Content-Type":  "application/json; charset=UTF-8",
    }

    with httpx.Client(timeout=120) as client:
        # Step 1: Init upload
        init_resp = client.post(
            f"{TIKTOK_BASE}/v2/post/publish/inbox/video/init/",
            headers=headers,
            json={
                "post_info": {
                    "title":           title,
                    "privacy_level":   privacy_level,
                    "disable_comment": disable_comment,
                    "disable_duet":    disable_duet,
                    "disable_stitch":  disable_stitch,
                },
                "source_info": {
                    "source":          "FILE_UPLOAD",
                    "video_size":      file_size,
                    "chunk_size":      chunk_size,
                    "total_chunk_count": (file_size // chunk_size) + 1,
                },
            },
        )
        init_resp.raise_for_status()
        init_data  = init_resp.json().get("data", {})
        publish_id = init_data["publish_id"]
        upload_url = init_data["upload_url"]
        print(f"[publisher:tiktok] publish_id={publish_id}")

        # Step 2: Upload chunks
        with video_path.open("rb") as f:
            chunk_idx = 0
            while True:
                chunk = f.read(chunk_size)
                if not chunk:
                    break
                start  = chunk_idx * chunk_size
                end    = start + len(chunk) - 1
                chunk_headers = {
                    "Content-Range":  f"bytes {start}-{end}/{file_size}",
                    "Content-Type":   "video/mp4",
                    "Content-Length": str(len(chunk)),
                }
                up_resp = client.put(upload_url, content=chunk, headers=chunk_headers)
                up_resp.raise_for_status()
                chunk_idx += 1
                print(f"[publisher:tiktok] Uploaded chunk {chunk_idx}")

        # Step 3: Poll for completion
        for _ in range(30):
            status_resp = client.post(
                f"{TIKTOK_BASE}/v2/post/publish/status/fetch/",
                headers=headers,
                json={"publish_id": publish_id},
            )
            status_resp.raise_for_status()
            status_data = status_resp.json().get("data", {})
            status      = status_data.get("status", "PROCESSING")
            print(f"[publisher:tiktok] Status: {status}")
            if status == "PUBLISH_COMPLETE":
                share_url = status_data.get("publicaly_available_post_id", [""])[0]
                return {
                    "platform":   "tiktok",
                    "publish_id": publish_id,
                    "share_url":  f"https://www.tiktok.com/@me/video/{share_url}" if share_url else "",
                }
            if status in ("FAILED", "CANCELLED"):
                raise RuntimeError(f"TikTok publish failed: {status_data}")
            time.sleep(10)

        raise TimeoutError("TikTok publish did not complete in time.")


# ── combined ──────────────────────────────────────────────────────────────────

def publish_all(
    video_path: Path,
    caption: str,
    title: str,
    video_public_url: str,
    platforms: List[str] = ("instagram", "tiktok"),
    **kwargs,
) -> Dict[str, Any]:
    """
    Publish to one or more platforms.
    Returns dict: { "instagram": {...}, "tiktok": {...} }
    """
    results: Dict[str, Any] = {}

    if "instagram" in platforms:
        try:
            results["instagram"] = publish_instagram_reels(
                video_path, caption, video_public_url, **kwargs
            )
        except Exception as e:
            results["instagram"] = {"error": str(e)}
            print(f"[publisher] Instagram failed: {e}")

    if "tiktok" in platforms:
        try:
            results["tiktok"] = publish_tiktok(video_path, title)
        except Exception as e:
            results["tiktok"] = {"error": str(e)}
            print(f"[publisher] TikTok failed: {e}")

    return results
