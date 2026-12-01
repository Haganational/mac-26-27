from mac import yt_links


def test_block_names_town_then_team():
    b = yt_links.block("ohio")
    assert b.splitlines()[0] == "More from Athens, Ohio: https://hardwoodbricks.com/towns/athens-oh.html"
    assert b.splitlines()[1].endswith("https://hardwoodbricks.com/teams/ohio.html")
    assert "/american/teams/fau.html" in yt_links.block("fau")


def test_links_go_above_the_hashtags_and_only_once():
    new = yt_links.with_links("A film about Athens.\n\n#Athens #Ohio", "ohio")
    assert new.startswith("A film about Athens.\n\nMore from Athens, Ohio")
    assert new.endswith("\n\n#Athens #Ohio")
    assert yt_links.with_links(new, "ohio") is None  # second run changes nothing
    assert yt_links.with_links("No tags here.", "ohio").endswith("teams/ohio.html")


def test_run_sends_back_the_rest_of_the_snippet(monkeypatch):
    sent = []

    def fake(url, token="", data=None, ctype="application/json", method=None):
        if data is None:
            return {"items": [{"id": "H6GUKT38RN0", "snippet": {"title": "South Bridge", "description": "Film.", "categoryId": "17", "tags": ["a"]}}]}, {}
        sent.append((method, __import__("json").loads(data)))
        return {}, {}

    monkeypatch.setattr(yt_links, "_call", fake)
    assert not [r for r in yt_links.run("t", apply=False) if r.get("applied")] and not sent
    yt_links.run("t", apply=True)
    method, body = sent[0]
    assert method == "PUT" and body["snippet"]["title"] == "South Bridge" and body["snippet"]["categoryId"] == "17"
    assert body["snippet"]["tags"] == ["a"] and "towns/athens-oh.html" in body["snippet"]["description"]
