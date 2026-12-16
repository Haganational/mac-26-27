"""Post the daily show's vertical clip to TikTok (Matthew, Dec 15 2026: "yes on ... tiktok").

    python -m mac.tiktok authurl                 print the sign-in link (open it signed in as the TikTok account)
    python -m mac.tiktok exchange <code>         trade the code from the sign-in page for tokens and store them
    python -m mac.tiktok post --out out --show lockclip    post the clip in out/ (the lockclip workflow does this)

Uses TikTok's Content Posting API, Direct Post, with the file uploaded from the runner (FILE_UPLOAD), so no
domain has to be verified. Needs two repo secrets from the TikTok developer app: TIKTOK_CLIENT_KEY and
TIKTOK_CLIENT_SECRET. With either missing, posting prints a note and exits cleanly.

Tokens: TikTok's access token lasts two hours and its refresh token 180 days, and every refresh hands back a
new refresh token that replaces the old one. A workflow can't rewrite repo secrets, so the token pair lives on
the release "tiktok-token" as tiktok-token.bin, encrypted with a key derived from TIKTOK_CLIENT_SECRET (the
repo is public; the file is useless without the secret). Each post refreshes and stores the new pair.

Until TikTok audits the app, it only lets the app post to a private account, and only as "only me" (SELF_ONLY);
once audited, posts go out public. The clip is labelled AI-generated (is_aigc), as our anchors are AI personas.
A clip is never posted twice: a posted-tiktok.txt marker on the clip's release records it.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import requests

from . import alert
from . import tags as hashtags
from .reels import caption

API = "https://open.tiktokapis.com/v2"
AUTH = "https://www.tiktok.com/v2/auth/authorize/"
REDIRECT = "https://hardwoodbricks.com/tiktok/callback/"
SCOPES = "user.info.basic,video.publish"
TOKEN_TAG, TOKEN_FILE, MARK = "tiktok-token", "tiktok-token.bin", "posted-tiktok.txt"
CHUNK = 10_000_000          # TikTok wants 5-64 MB chunks; a short last piece joins the one before it
PRIVACY_ORDER = ("PUBLIC_TO_EVERYONE", "FOLLOWER_OF_CREATOR", "MUTUAL_FOLLOW_FRIENDS", "SELF_ONLY")
POLL_SECONDS, POLL_TRIES = 10, 60


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def configured() -> bool:
    return bool(_env("TIKTOK_CLIENT_KEY") and _env("TIKTOK_CLIENT_SECRET"))


# ---------- the stored token pair ----------

def _fernet(secret: str):
    from cryptography.fernet import Fernet
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(("tiktok-token:" + secret).encode()).digest()))


def seal(tokens: dict[str, Any], secret: str) -> bytes:
    return _fernet(secret).encrypt(json.dumps(tokens).encode())


def unseal(blob: bytes, secret: str) -> dict[str, Any]:
    return json.loads(_fernet(secret).decrypt(blob))


def _gh(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["gh", *args], capture_output=True, text=True)


def load_tokens() -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as d:
        r = _gh("release", "download", TOKEN_TAG, "-p", TOKEN_FILE, "-D", d)
        if r.returncode:
            raise RuntimeError("no stored TikTok sign-in yet: run the TikTok sign-in workflow with a fresh code")
        return unseal((Path(d) / TOKEN_FILE).read_bytes(), _env("TIKTOK_CLIENT_SECRET"))


def save_tokens(tokens: dict[str, Any]) -> None:
    if not shutil.which("gh"):
        raise RuntimeError("gh is needed to store the TikTok sign-in")
    if _gh("release", "view", TOKEN_TAG).returncode:
        _gh("release", "create", TOKEN_TAG, "--title", "TikTok sign-in (encrypted)",
            "--notes", "The TikTok token pair for mac/tiktok.py, encrypted with a key only the repo secrets hold.")
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / TOKEN_FILE
        f.write_bytes(seal(tokens, _env("TIKTOK_CLIENT_SECRET")))
        r = _gh("release", "upload", TOKEN_TAG, str(f), "--clobber")
        if r.returncode:
            raise RuntimeError(f"could not store the TikTok sign-in: {r.stderr.strip()}")


# ---------- OAuth ----------

def auth_url(state: str = "hardwoodbricks") -> str:
    return AUTH + "?" + urlencode({"client_key": _env("TIKTOK_CLIENT_KEY"), "scope": SCOPES, "response_type": "code",
                                   "redirect_uri": REDIRECT, "state": state})


def _token_call(data: dict[str, str]) -> dict[str, Any]:
    r = requests.post(f"{API}/oauth/token/", timeout=30, data={
        "client_key": _env("TIKTOK_CLIENT_KEY"), "client_secret": _env("TIKTOK_CLIENT_SECRET"), **data},
        headers={"Content-Type": "application/x-www-form-urlencoded"})
    body = r.json() if r.content else {}
    if r.status_code != 200 or "access_token" not in body:
        raise RuntimeError(f"TikTok token call answered {r.status_code}: {body.get('error')} {body.get('error_description')}")
    return {k: body[k] for k in ("access_token", "refresh_token", "open_id", "scope", "expires_in", "refresh_expires_in") if k in body}


def exchange(code: str) -> dict[str, Any]:
    return _token_call({"code": code, "grant_type": "authorization_code", "redirect_uri": REDIRECT})


def refresh(tokens: dict[str, Any]) -> dict[str, Any]:
    return _token_call({"grant_type": "refresh_token", "refresh_token": tokens["refresh_token"]})


# ---------- posting ----------

def _call(path: str, token: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    r = requests.post(f"{API}{path}", timeout=60, json=body or {},
                      headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"})
    data = r.json() if r.content else {}
    err = data.get("error") or {}
    if r.status_code != 200 or err.get("code") not in (None, "ok"):
        raise RuntimeError(f"POST {path} answered {r.status_code}: {err.get('code')} {err.get('message')}")
    return data.get("data") or {}


def privacy(options: list[str]) -> str:
    """The most open privacy the account allows (an unaudited app only gets SELF_ONLY)."""
    return next((p for p in PRIVACY_ORDER if p in options), "SELF_ONLY")


def chunks(size: int, chunk: int = CHUNK) -> list[tuple[int, int]]:
    """Byte ranges (first, last) as TikTok counts them: whole chunks, the remainder folded into the last one."""
    if size <= chunk:
        return [(0, size - 1)]
    n = size // chunk
    return [(i * chunk, (i + 1) * chunk - 1 if i < n - 1 else size - 1) for i in range(n)]


def post_video(token: str, mp4: Path, text: str) -> str:
    info = _call("/post/publish/creator_info/query/", token)
    level = privacy(info.get("privacy_level_options") or [])
    size = mp4.stat().st_size
    parts = chunks(size)
    init = _call("/post/publish/video/init/", token, {
        "post_info": {"title": text[:2200], "privacy_level": level, "disable_duet": False, "disable_stitch": False,
                      "disable_comment": bool(info.get("comment_disabled")), "video_cover_timestamp_ms": 0,
                      "brand_content_toggle": False, "brand_organic_toggle": False, "is_aigc": True},
        "source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": parts[0][1] + 1 if len(parts) == 1 else CHUNK,
                        "total_chunk_count": len(parts)}})
    with mp4.open("rb") as f:
        for first, last in parts:
            f.seek(first)
            r = requests.put(init["upload_url"], data=f.read(last - first + 1), timeout=300, headers={
                "Content-Type": "video/mp4", "Content-Range": f"bytes {first}-{last}/{size}"})
            if r.status_code not in (201, 206):
                raise RuntimeError(f"TikTok upload answered {r.status_code} at bytes {first}-{last}")
    for _ in range(POLL_TRIES):
        st = _call("/post/publish/status/fetch/", token, {"publish_id": init["publish_id"]})
        status = st.get("status", "")
        if status == "PUBLISH_COMPLETE":
            ids = st.get("publicaly_available_post_id") or st.get("publicly_available_post_id") or []
            return f"posted {ids[0] if ids else init['publish_id']} ({level})"
        if status == "FAILED":
            raise RuntimeError(f"TikTok processing failed: {st.get('fail_reason')}")
        time.sleep(POLL_SECONDS)
    return f"sent {init['publish_id']} ({level}), still processing"


def already(stem: str) -> bool:
    r = _gh("release", "view", stem, "--json", "assets", "-q", ".assets[].name")
    return r.returncode == 0 and MARK in r.stdout.split()


def mark(stem: str, result: str) -> None:
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / MARK
        f.write_text(result + "\n")
        _gh("release", "upload", stem, str(f), "--clobber")


def run(out: Path, show: str) -> int:
    """Post the newest clip in out/; returns 1 on failure."""
    if not configured():
        print("tiktok: TIKTOK_CLIENT_KEY / TIKTOK_CLIENT_SECRET not set, skipped")
        return 0
    found = sorted(out.glob(f"{show}-*.mp4"))
    if not found:
        print(f"tiktok: no {show} video in {out}, nothing to post")
        return 0
    mp4 = found[-1]
    stem = mp4.stem
    if already(stem):
        print("tiktok: already posted")
        return 0
    txt = out / f"{stem}.txt"
    text = caption(stem, txt.read_text() if txt.exists() else "", show,
                   specific=hashtags.from_file(mp4.with_suffix(".tags")))
    if os.environ.get("SOCIAL_DRY_RUN") == "1":
        print(f"[dry] tiktok caption:\n{text}")
        return 0
    try:
        tokens = refresh(load_tokens())
        save_tokens(tokens)  # the old refresh token stops working once a new one is issued
        result = post_video(tokens["access_token"], mp4, text)
        mark(stem, result)
        print(f"tiktok: {result}")
        return 0
    except Exception as ex:  # noqa: BLE001
        print(f"tiktok failed: {ex}")
        alert.send("The Lock Call clip did not post to TikTok",
                   f"{type(ex).__name__}: {ex}\n\nIf the sign-in expired (180 days, or a missed refresh), run the "
                   f"TikTok sign-in workflow again with a fresh code.")
        return 1


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("authurl")
    ex = sub.add_parser("exchange")
    ex.add_argument("code")
    po = sub.add_parser("post")
    po.add_argument("--out", default="out")
    po.add_argument("--show", default="lockclip")
    a = ap.parse_args()
    if a.cmd == "authurl":
        print(auth_url())
    elif a.cmd == "exchange":
        tokens = exchange(a.code)
        save_tokens(tokens)
        print(f"tiktok: signed in (scopes {tokens.get('scope')}); refresh good for {int(tokens.get('refresh_expires_in', 0)) // 86400} days")
    else:
        sys.exit(run(Path(a.out), a.show))


if __name__ == "__main__":
    main()
