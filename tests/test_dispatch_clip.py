from mac import dispatch_clip as dc


def _write(d, name, text):
    (d / name).write_text(text, encoding="utf-8")


def test_pending_finds_clips_without_a_video(tmp_path):
    _write(tmp_path, "2026-12-04-1-2100.md", "---\nkind: arena\nclip: 2026-12-04-1-2100.mp4 | Tip-off\n---\nLoud.")
    _write(tmp_path, "2026-12-04-1-2200.md", "---\nkind: arena\nclip: 2026-12-04-1-2200.mp4\nvideo: dQw4w9WgXcQ | Done\n---\nDone.")
    _write(tmp_path, "2026-12-04-1-2300.md", "---\nkind: arena\nclip: ../../etc/passwd\n---\nBad name.")
    _write(tmp_path, "2026-12-04-1-2350.md", "---\nkind: arena\ndraft: true\nclip: x.mp4\n---\nDraft.")
    got = dc.pending(tmp_path)
    assert [p.name for p, _, _ in got] == ["2026-12-04-1-2100.md"]
    assert dc.clip_of(got[0][1]) == ("2026-12-04-1-2100.mp4", "Tip-off")


def test_write_video_adds_the_id_inside_the_front_matter(tmp_path):
    p = tmp_path / "2026-12-04-1-2100.md"
    p.write_text("---\nkind: arena\nclip: a.mp4\ntitle: Loud\n---\nBody.\n", encoding="utf-8")
    dc.write_video(p, "abcdefghijk", "Loud", "vertical")
    from mac import notes
    meta, body = notes.parse(p.read_text())
    assert meta["video"] == "abcdefghijk | Loud" and meta["clip_shape"] == "vertical" and body == "Body."
    assert dc.pending(tmp_path) == []


def test_metadata_is_real_footage_and_links_the_page():
    m = dc.metadata({"title": "Loud in the Convo", "league": "mac"}, "The student section never sat.", "2026-12-04-1-2100", "unlisted")
    assert m["status"]["containsSyntheticMedia"] is False and m["status"]["privacyStatus"] == "unlisted"
    assert m["snippet"]["title"] == "Loud in the Convo"
    assert "notes/2026-12-04-1-2100.html" in m["snippet"]["description"]


def test_privacy_is_chosen_per_clip_and_defaults_to_unlisted():
    assert dc.privacy_of({"clip_privacy": "public"}) == "public"
    assert dc.privacy_of({"clip_privacy": "Unlisted"}) == "unlisted"
    assert dc.privacy_of({}) == "unlisted" and dc.privacy_of({"clip_privacy": "loud"}) == "unlisted"
