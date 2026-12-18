"""HB Outbox on Google Drive (Matthew, Dec 12 2026): post from any device, no PC needed.

Matthew shares a Google Drive folder named "HB Outbox" with the site's Google service account (Editor). Every
heartbeat tick (15 minutes) inbox.yml runs this: each Google Doc, Word, text or Markdown file in that folder is
downloaded (a Google Doc as .docx) into inbox/stories/, filed by mac.inbox with the desk's rules, and moved into
"HB Outbox/Posted" on Drive. Move a file back from Posted to post an update (same name = same dispatch).

Drafts: a file is taken only once nobody has touched it for a while (SETTLE_DOC for Google Docs, which save
themselves as you type; SETTLE_FILE for uploaded files), so writing straight into the folder does not post a
half-finished story mid-sentence. Writing elsewhere and moving the finished piece in is the surest way.

Secret: GDRIVE_SA_JSON = the service account's JSON key. Optional variable GDRIVE_OUTBOX_ID = the folder id;
without it the folder is found by name among the folders shared with the service account.
"""
from __future__ import annotations

import base64
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from . import inbox

API = "https://www.googleapis.com/drive/v3"
TOKEN_URL = "https://oauth2.googleapis.com/token"
FOLDER = "application/vnd.google-apps.folder"
GDOC = "application/vnd.google-apps.document"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
SETTLE_DOC = timedelta(minutes=10)
SETTLE_FILE = timedelta(minutes=1)
BOX_NAME = "HB Outbox"


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def access_token(sa: dict) -> str:
    """OAuth token for a service account: a JWT signed with its key (RS256), traded at Google's token endpoint."""
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    now = int(time.time())
    head = _b64(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
    claims = _b64(json.dumps({"iss": sa["client_email"], "scope": "https://www.googleapis.com/auth/drive",
                              "aud": TOKEN_URL, "iat": now, "exp": now + 3600}).encode())
    key = serialization.load_pem_private_key(sa["private_key"].encode(), password=None)
    sig = key.sign(f"{head}.{claims}".encode(), padding.PKCS1v15(), hashes.SHA256())
    r = requests.post(TOKEN_URL, data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                                       "assertion": f"{head}.{claims}.{_b64(sig)}"}, timeout=30)
    r.raise_for_status()
    return r.json()["access_token"]


class Drive:
    def __init__(self, token: str, session: requests.Session | None = None) -> None:
        self.s = session or requests.Session()
        self.s.headers["Authorization"] = f"Bearer {token}"

    def _get(self, path: str, **params) -> requests.Response:
        if not path.endswith("/export"):  # files.export takes no supportsAllDrives
            params = {"supportsAllDrives": "true", **params}
        r = self.s.get(API + path, params=params, timeout=120)
        r.raise_for_status()
        return r

    def list(self, q: str) -> list[dict]:
        out, page = [], None
        while True:
            p = {"q": q, "fields": "nextPageToken,files(id,name,mimeType,modifiedTime,createdTime,size,parents)", "pageSize": 100,
                 "includeItemsFromAllDrives": "true"}
            if page:
                p["pageToken"] = page
            j = self._get("/files", **p).json()
            out += j.get("files", [])
            page = j.get("nextPageToken")
            if not page:
                return out

    def find_box(self, folder_id: str = "") -> str | None:
        if folder_id:
            return folder_id
        hits = self.list(f"name = '{BOX_NAME}' and mimeType = '{FOLDER}' and trashed = false")
        return hits[0]["id"] if hits else None

    def posted_folder(self, box: str) -> str:
        hits = self.list(f"'{box}' in parents and name = 'Posted' and mimeType = '{FOLDER}' and trashed = false")
        if hits:
            return hits[0]["id"]
        r = self.s.post(API + "/files", params={"supportsAllDrives": "true"},
                        json={"name": "Posted", "mimeType": FOLDER, "parents": [box]}, timeout=60)
        r.raise_for_status()
        return r.json()["id"]

    def download(self, f: dict) -> tuple[str, bytes]:
        """(file name to file it under, bytes). Google Docs come down as Word."""
        if f["mimeType"] == GDOC:
            r = self._get(f"/files/{f['id']}/export", mimeType=DOCX)
            return f["name"] + ".docx", r.content
        return f["name"], self._get(f"/files/{f['id']}", alt="media").content

    def move(self, file_id: str, src: str, dst: str) -> None:
        r = self.s.patch(f"{API}/files/{file_id}", params={"addParents": dst, "removeParents": src, "supportsAllDrives": "true"},
                         json={}, timeout=60)
        r.raise_for_status()


def wanted(f: dict) -> bool:
    if f["mimeType"] == GDOC:
        return True
    return Path(f["name"]).suffix.lower() in inbox.EXTS and int(f.get("size") or 0) <= 50 * 1024 * 1024


def settled(f: dict, now: datetime) -> bool:
    mod = datetime.fromisoformat(f["modifiedTime"].replace("Z", "+00:00"))
    return now - mod >= (SETTLE_DOC if f["mimeType"] == GDOC else SETTLE_FILE)


def safe_name(name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9 ._-]", "", name).strip()
    return s if s and "." in s else "story" + Path(name).suffix


def pull(drive: Drive, box: str, inbox_dir: Path, now: datetime | None = None) -> list[tuple[str, str]]:
    """Download every settled story in the Drive folder into inbox_dir. Returns [(file id, saved name)]."""
    now = now or datetime.now(timezone.utc)
    got = []
    for f in drive.list(f"'{box}' in parents and trashed = false and mimeType != '{FOLDER}'"):
        if Path(f["name"]).suffix.lower() in VIDEO_EXTS:
            continue  # stage_videos takes these
        if not wanted(f):
            print(f"skip {f['name']}: not a Google Doc, Word, PDF, text or Markdown file")
            continue
        if not settled(f, now):
            print(f"wait {f['name']}: edited in the last few minutes")
            continue
        name, data = drive.download(f)
        name = safe_name(name)
        inbox_dir.mkdir(parents=True, exist_ok=True)
        (inbox_dir / name).write_bytes(data)
        got.append((f["id"], name))
        print(f"took {f['name']} as {name}")
    return got


VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm"}


def stage_videos(drive: Drive, box: str, now: datetime | None = None) -> list[str]:
    """Videos dropped in the Drive folder: push each (settled) to its own branch outbox-video/<name> so an editor
    can trim and post it as a dispatch clip. Needs GITHUB_TOKEN + GITHUB_REPOSITORY (the workflow's)."""
    tok, repo = os.environ.get("GITHUB_TOKEN", ""), os.environ.get("GITHUB_REPOSITORY", "")
    if not (tok and repo):
        return []
    now = now or datetime.now(timezone.utc)
    gh = requests.Session()
    gh.headers.update({"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"})
    api = f"https://api.github.com/repos/{repo}"
    done = []
    for f in drive.list(f"'{box}' in parents and trashed = false and mimeType != '{FOLDER}'"):
        if Path(f["name"]).suffix.lower() not in VIDEO_EXTS or not settled(f, now):
            continue
        name = safe_name(f["name"])
        ref = f"heads/outbox-video/{Path(name).stem}"
        if gh.get(f"{api}/git/ref/{ref}", timeout=30).status_code == 200:
            print(f"video {f['name']}: already staged")
            continue
        _, data = drive.download(f)
        tmp = Path("/tmp/outbox-video") / name
        tmp.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_bytes(data)
        import subprocess
        def git(*a: str, inp: str | None = None) -> str:
            return subprocess.run(["git", *a], input=inp, capture_output=True, text=True, check=True).stdout.strip()
        blob = git("hash-object", "-w", str(tmp))
        sub = git("mktree", inp=f"100644 blob {blob}\t{name}\n")
        tree = git("mktree", inp=f"040000 tree {sub}\tvideos\n")
        com = git("-c", "user.name=mac-collector", "-c", "user.email=mac-collector@users.noreply.github.com",
                  "commit-tree", tree, "-m", f"HB Outbox video {name}")
        git("push", "origin", f"{com}:refs/{ref}")
        print(f"video {f['name']}: staged on branch outbox-video/{Path(name).stem}")
        done.append(name)
    return done


def main() -> int:
    """Take the Drive folder's stories (when the Drive outbox is set up), then file everything in the inbox,
    PC uploads included."""
    got: list[tuple[str, str]] = []
    drive = box = None
    raw = os.environ.get("GDRIVE_SA_JSON", "").strip()
    if not raw:
        print("GDRIVE_SA_JSON not set: the Drive outbox is off.")
    else:
        drive = Drive(access_token(json.loads(raw)))
        box = drive.find_box(os.environ.get("GDRIVE_OUTBOX_ID", "").strip())
        if box:
            got = pull(drive, box, inbox.INBOX)
            try:
                stage_videos(drive, box)
            except Exception as e:  # a video problem never blocks the stories
                print(f"video staging failed: {e}")
        else:
            print(f'No "{BOX_NAME}" folder is shared with the service account yet.')
    filed = inbox.run()
    if drive:  # the AAO News Service wire (mac.wire, Dec 18 2026): its own Drive folder, same service account
        from . import wire
        try:
            filed = list(filed) + wire.run_drive(drive)
        except Exception as e:  # a wire problem never blocks Matthew's own stories
            print(f"wire failed: {e}")
    if got and drive and box:
        posted = drive.posted_folder(box)
        for fid, name in got:
            if not (inbox.INBOX / name).exists():   # filed (or dropped as unreadable): move it out of the way
                drive.move(fid, box, posted)
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as fh:
            fh.write(f"filed={len(filed)}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
