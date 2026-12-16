from mac import tiktok


def test_token_round_trip():
    blob = tiktok.seal({"refresh_token": "r", "access_token": "a"}, "s3cret")
    assert b"refresh" not in blob
    assert tiktok.unseal(blob, "s3cret")["refresh_token"] == "r"


def test_privacy_prefers_public():
    assert tiktok.privacy(["SELF_ONLY", "PUBLIC_TO_EVERYONE"]) == "PUBLIC_TO_EVERYONE"
    assert tiktok.privacy(["SELF_ONLY"]) == "SELF_ONLY"
    assert tiktok.privacy([]) == "SELF_ONLY"


def test_chunks_fold_the_remainder():
    assert tiktok.chunks(3_000_000) == [(0, 2_999_999)]
    parts = tiktok.chunks(25_000_123, 10_000_000)
    assert parts == [(0, 9_999_999), (10_000_000, 25_000_122)]


def test_skips_without_keys(tmp_path, monkeypatch):
    monkeypatch.delenv("TIKTOK_CLIENT_KEY", raising=False)
    assert tiktok.run(tmp_path, "lockclip") == 0


def test_auth_url(monkeypatch):
    monkeypatch.setenv("TIKTOK_CLIENT_KEY", "abc")
    u = tiktok.auth_url()
    assert "client_key=abc" in u and "video.publish" in u and "tiktok%2Fcallback" in u
