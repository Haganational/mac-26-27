import base64
import json
from datetime import datetime, timezone

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from mac import drivebox

NOW = datetime(2026, 12, 12, 14, 0, tzinfo=timezone.utc)


class Resp:
    def __init__(self, j=None, content=b""):
        self._j, self.content = j or {}, content

    def json(self):
        return self._j

    def raise_for_status(self):
        pass


class FakeDrive(drivebox.Drive):
    def __init__(self, files):
        self.files, self.moves, self.exports = files, [], []

    def list(self, q):
        return self.files if "in parents" in q else []

    def download(self, f):
        self.exports.append(f["name"])
        return (f["name"] + ".docx", b"DOCX") if f["mimeType"] == drivebox.GDOC else (f["name"], b"Zips win\n\nKent State 61.")


def test_only_settled_stories_are_taken(tmp_path):
    files = [
        {"id": "1", "name": "Zips win", "mimeType": drivebox.GDOC, "modifiedTime": "2026-12-12T13:30:00Z"},
        {"id": "2", "name": "Draft", "mimeType": drivebox.GDOC, "modifiedTime": "2026-12-12T13:55:00Z"},   # still being typed
        {"id": "3", "name": "Note.txt", "mimeType": "text/plain", "modifiedTime": "2026-12-12T13:58:30Z", "size": "40"},
        {"id": "4", "name": "photo.jpg", "mimeType": "image/jpeg", "modifiedTime": "2026-12-12T10:00:00Z", "size": "40"},
        {"id": "5", "name": "Bad: name?.md", "mimeType": "text/markdown", "modifiedTime": "2026-12-12T10:00:00Z", "size": "40"},
    ]
    d = FakeDrive(files)
    got = drivebox.pull(d, "box", tmp_path, NOW)
    assert got == [("1", "Zips win.docx"), ("3", "Note.txt"), ("5", "Bad name.md")]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["Bad name.md", "Note.txt", "Zips win.docx"]


def test_service_account_token_is_a_signed_jwt(monkeypatch):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    seen = {}

    def post(url, data, timeout):
        seen.update(url=url, **data)
        return Resp({"access_token": "ya29.x"})

    monkeypatch.setattr(drivebox.requests, "post", post)
    assert drivebox.access_token({"client_email": "hb@x.iam.gserviceaccount.com", "private_key": pem}) == "ya29.x"
    head, claims, sig = seen["assertion"].split(".")
    pad = lambda s: base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
    c = json.loads(pad(claims))
    assert c["iss"] == "hb@x.iam.gserviceaccount.com" and c["scope"].endswith("/auth/drive") and c["aud"] == drivebox.TOKEN_URL
    key.public_key().verify(pad(sig), f"{head}.{claims}".encode(), padding.PKCS1v15(), hashes.SHA256())


def test_main_without_a_key_still_files_pc_uploads(tmp_path, monkeypatch):
    monkeypatch.delenv("GDRIVE_SA_JSON", raising=False)
    calls = []
    monkeypatch.setattr(drivebox.inbox, "run", lambda: calls.append(1) or [])
    out = tmp_path / "out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    assert drivebox.main() == 0 and calls == [1] and out.read_text() == "filed=0\n"


class FakeSession:
    def __init__(self):
        self.headers, self.calls = {}, []

    def get(self, url, params, timeout):
        self.calls.append(("GET", url, params))
        return Resp({"files": [{"id": "p1"}]} if url.endswith("/files") else {}, b"bytes")

    def patch(self, url, params, json, timeout):
        self.calls.append(("PATCH", url, params))
        return Resp({})


def test_google_docs_export_as_word_and_files_move_to_posted():
    s = FakeSession()
    d = drivebox.Drive("tok", s)
    assert s.headers["Authorization"] == "Bearer tok"
    assert d.download({"id": "g1", "name": "Zips", "mimeType": drivebox.GDOC}) == ("Zips.docx", b"bytes")
    assert s.calls[-1][1].endswith("/files/g1/export") and s.calls[-1][2]["mimeType"] == drivebox.DOCX
    assert d.download({"id": "t1", "name": "a.txt", "mimeType": "text/plain"}) == ("a.txt", b"bytes")
    assert s.calls[-1][2]["alt"] == "media"
    assert d.posted_folder("box") == "p1"
    d.move("g1", "box", "p1")
    assert s.calls[-1][0] == "PATCH" and s.calls[-1][2]["addParents"] == "p1" and s.calls[-1][2]["removeParents"] == "box"
