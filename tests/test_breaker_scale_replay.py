import pytest

from scripts import replay_breaker_scales as replay


def test_archived_whole_view_replay_includes_controls_and_class_failures():
    report = replay.replay()
    assert (report["photos"], report["views"]) == (12, 13)
    for name, expected in {"352": (4, 9, 51), "640": (18, 12, 37), "dual": (20, 11, 35)}.items():
        totals = report["methods"][name]["overall"]
        assert (totals["matches"], totals["extras"], totals["misses"]) == expected
        assert totals["negative_views"] == 7
        assert not totals["every_class_at_80_precision_and_recall"]
    dual = report["methods"]["dual"]
    assert dual["overall"]["negatives_with_alerts"] == 2
    assert dual["per_view"]["ge_oblique"] == {"fn": 13}
    assert dual["per_view"]["two_rows"]["tp"] == 16
    assert report["dual_overlap_diagnostic"]["rcbo"] == {"none": 11}


def test_replay_rejects_changed_predictions(monkeypatch):
    filename, _ = replay.REPORTS[352]
    monkeypatch.setitem(replay.REPORTS, 352, (filename, "0" * 64))
    with pytest.raises(ValueError, match="report changed"):
        replay.replay()


def test_replay_rejects_mixed_checkpoints(monkeypatch):
    monkeypatch.setattr(replay, "read_predictions", lambda size, views: (str(size), {}))
    with pytest.raises(ValueError, match="Different checkpoints"):
        replay.replay()
