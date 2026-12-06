from mac import report

SHEET = {
    "game_id": "1", "final_home_away": "82-85", "when": "Wednesday, Dec. 2",
    "home": {"name": "Ohio", "score": 82, "players": [{"name": "Kolton Mitchell", "pts": 23}, {"name": "Siebe Ledegen", "pts": 14}]},
    "away": {"name": "Toledo", "score": 85, "players": [{"name": "Austin Parks", "pts": 11}, {"name": "Will James Jr.", "pts": 17}]},
    "crowd": {"attendance": 2186, "last_season_avg": 4169},
    "flow": {"score_by_checkpoint_home_away": {"halftime": "35-35"}, "lead_changes": 18, "ties": 15,
             "ahead_for_good": {"time": "0:13 left in the second half"}},
}
GOOD = ("Parks' late dunk lifts Toledo past Ohio, 85-82",
        ["ATHENS, Ohio — Austin Parks dunked with 13 seconds left, and Toledo beat Ohio 85-82 on Wednesday.",
         "The game had 18 lead changes and 15 ties, and it was 35-35 at halftime.",
         "Kolton Mitchell scored 23 for Ohio. Will James Jr. had 17 for Toledo.",
         "The announced crowd of 2,186 was about half of Ohio's average last season, 4,169.",
         "Toledo outscored Ohio by three after the break."])


def test_a_clean_draft_passes():
    assert report.check(*GOOD, SHEET) == []


def test_a_made_up_number_is_caught():
    head, paras = GOOD
    bad = report.check(head, paras[:-1] + ["Parks had 9 rebounds."], SHEET)
    assert any("number 9" in b for b in bad)


def test_spelled_out_numbers_are_checked_too():
    head, paras = GOOD
    assert any("'nine'" in b for b in report.check(head, paras[:-1] + ["Parks had nine rebounds."], SHEET))


def test_banned_phrases_and_stray_dashes():
    head, paras = GOOD
    bad = report.check(head, paras[:-1] + ["It was a tale of two halves — and a nail-biter."], SHEET)
    assert any("tale of two halves" in b for b in bad) and any("—" in b for b in bad)
    assert report.check(*GOOD, SHEET) == []  # the dateline's dash is fine


def test_wrong_player_name_and_missing_score_in_headline():
    head, paras = GOOD
    bad = report.check("Toledo edges Ohio", paras[:-1] + ["Ryan Parks scored late."], SHEET)
    assert any("Ryan Parks" in b for b in bad) and any("headline" in b for b in bad)


def test_draft_retries_once_with_the_reasons_then_gives_up():
    calls = []

    def fake(system, user):
        calls.append(user)
        return "Toledo edges Ohio\n\nParks had 9 rebounds."

    assert report.draft(SHEET, call=fake) is None
    assert len(calls) == 2 and "rejected" in calls[1]


def test_draft_returns_a_clean_report():
    out = report.draft(SHEET, call=lambda s, u: GOOD[0] + "\n\n" + "\n\n".join(GOOD[1]))
    assert out["headline"] == GOOD[0] and len(out["paragraphs"]) == 5


def test_crowd_line_only_for_thin_crowds():
    table = {"ohio": {"avg": 4169}}
    thin = report.crowd(2186, "ohio", "Ohio", table=table)
    assert thin["pct_of_avg"] == 52 and thin["thin"]
    assert report.crowd_line(thin) == ("The announced crowd of 2,186 was about half of Ohio's average home crowd "
                                       "last season, 4,169.")
    assert report.crowd_line(report.crowd(3900, "ohio", "Ohio", table=table)) is None
    assert report.crowd(2186, "ohio", "Ohio", neutral=True, table=table) is None
    assert report.crowd(None, "ohio", "Ohio", table=table) is None


def test_writer_is_off_without_the_switch_or_a_key(monkeypatch):
    monkeypatch.delenv("REPORT_WRITER", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    assert report.writer() is None
    monkeypatch.setenv("REPORT_WRITER", "haiku")
    assert report.writer() == ("anthropic", "claude-haiku-5-5")
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    assert report.writer() is None


def test_a_final_waits_for_its_play_by_play(monkeypatch, tmp_path):
    from datetime import datetime, timezone
    monkeypatch.setattr(report, "REPORTS_DIR", tmp_path)
    monkeypatch.setenv("REPORT_WRITER", "haiku")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")

    class NoBook:
        def game(self, gid, date):
            return None

    monkeypatch.setattr(report.moments, "shared", lambda: NoBook())
    called = []
    monkeypatch.setattr(report, "draft", lambda sheet: called.append(sheet))
    gc = {"g": {"game_id": "9", "date": "2026-12-05T23:00Z"}}
    assert report.for_game(gc, [], {}, now=datetime(2026, 12, 6, 18, tzinfo=timezone.utc), budget=report.Budget(5)) is None
    assert called == []


def test_a_writer_failure_is_noted_without_the_key(monkeypatch, tmp_path):
    import json
    monkeypatch.setattr(report, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(report, "STATUS_PATH", tmp_path / "_status.json")
    monkeypatch.setenv("REPORT_WRITER", "haiku")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-secret")

    def boom(s, u, m):
        raise RuntimeError("bad key sk-secret")

    monkeypatch.setattr(report, "_anthropic", boom)
    assert report.draft(SHEET) is None
    st = json.loads((tmp_path / "_status.json").read_text())
    assert "RuntimeError" in st["last_problem"] and "sk-secret" not in st["last_problem"]


def test_backwards_scores_and_abbreviations_are_caught():
    head, paras = GOOD
    bad = report.check(head, paras[:-1] + ["Ohio trailed 82-85 late. Toledo lost to ARIZ 66-84 last month."],
                       {**SHEET, "extra": [66, 84]})
    assert any("82-85 is backwards" in b for b in bad)
    assert any("'ARIZ'" in b for b in bad)
    assert not any("backwards" in b for b in report.check(head, paras[:-1] + ["Toledo is 9-12 overall."], SHEET))


def test_form_names_teams_outside_our_editions():
    assert report._d1_short("12") == "Arizona"
    assert report._d1_short("9") == "Arizona State"


def test_flow_scores_read_leader_first():
    fl = report._lead_first({"runs": [{"score_before_home_away": "67-71", "run": "8-0"}],
                             "score_by_checkpoint_home_away": {"halftime": "33-38", "end": "75-75"}}, "Rhode Island", "Providence")
    assert fl["runs"][0]["score_before"] == "71-67 Providence" and fl["runs"][0]["run"] == "8-0"
    assert fl["score_by_checkpoint"] == {"halftime": "38-33 Providence", "end": "75-75 tied"}


def test_big_city_dateline_and_run_story():
    head, paras = GOOD
    assert report.check(head, ["PHILADELPHIA — " + paras[0].split("— ", 1)[1]] + paras[1:], SHEET) == []
    r = {"team": "away", "run": "12-0", "score_before_home_away": "37-23", "score_after_home_away": "37-35"}
    assert report._run_story(r, "La Salle", "Drexel") == "Drexel's 12-0 run cut a 37-23 deficit to 37-35 against La Salle"


def test_flow_names_sides_and_crowd_in_words():
    fl = report._lead_first({"largest_lead": {"home": 11, "away": 13}, "runs": [{"team": "away"}]}, "Duquesne", "Kansas City")
    assert fl == {"largest_lead": {"Duquesne": 11, "Kansas City": 13}, "runs": [{"team": "Kansas City"}]}
    assert report.crowd(7420, "uri", "Rhode Island", False, {"uri": {"avg": 3849}})["in_words"] == "nearly twice last season's average"


def test_render_queues_and_the_writer_drains_the_queue(monkeypatch, tmp_path):
    from datetime import datetime, timezone
    monkeypatch.setattr(report, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(report, "QUEUE_DIR", tmp_path / "queue")
    monkeypatch.setenv("REPORT_WRITER", "haiku")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")

    class Book:
        def game(self, gid, date):
            return {"events": []}

        def all_games(self):
            return []

    monkeypatch.setattr(report.moments, "shared", lambda: Book())
    monkeypatch.setattr(report, "fact_sheet", lambda *a, **k: {"version": report.VERSION, "game_id": "7"})
    drafted = []
    monkeypatch.setattr(report, "draft", lambda sheet: drafted.append(sheet) or None)
    gc = {"g": {"game_id": "7", "date": "2026-12-05T23:00Z"}}
    now = datetime(2026, 12, 6, 18, tzinfo=timezone.utc)
    assert report.for_game(gc, [], {}, now=now) is None and drafted == []  # render never calls the writer
    assert (tmp_path / "queue" / "7.json").exists()
    for _ in range(report.MAX_TRIES):
        report.write_queue(workers=2, seconds=5)
    assert len(drafted) == report.MAX_TRIES and not (tmp_path / "queue" / "7.json").exists()
    assert report.for_game(gc, [], {}, now=now) is None and not (tmp_path / "queue" / "7.json").exists()  # gave up
    monkeypatch.setattr(report, "draft", lambda sheet: {"headline": "h", "paragraphs": ["p"], "version": report.VERSION})
    (tmp_path / "7.json").unlink()
    report.for_game(gc, [], {}, now=now)
    assert report.write_queue(workers=2, seconds=5) == (1, 0) and report.load("7")
