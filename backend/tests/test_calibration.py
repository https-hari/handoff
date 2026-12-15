import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "eval"))

import calibrate as cal  # noqa: E402

KEPT, DROP = True, False


def test_perfect_agreement_gives_kappa_one():
    pairs = [(KEPT, KEPT), (DROP, DROP), (KEPT, KEPT), (DROP, DROP)]
    assert cal.agreement(pairs) == 1.0
    assert cal.cohen_kappa(pairs) == 1.0


def test_kappa_matches_hand_computed_value():
    # 10 items: both kept 5, both dropped 2, judge dropped/human kept 1, judge kept/human dropped 2
    pairs = [(KEPT, KEPT)] * 5 + [(DROP, DROP)] * 2 + [(KEPT, DROP)] + [(DROP, KEPT)] * 2
    po = 0.7
    p_h, p_j = 6 / 10, 7 / 10
    pe = p_h * p_j + (1 - p_h) * (1 - p_j)
    assert math.isclose(cal.cohen_kappa(pairs), (po - pe) / (1 - pe))


def test_kappa_undefined_when_everyone_says_the_same():
    assert math.isnan(cal.cohen_kappa([(KEPT, KEPT)] * 4))


def test_confusion_treats_dropped_as_positive():
    pairs = [(DROP, DROP), (KEPT, DROP), (DROP, KEPT), (KEPT, KEPT)]
    assert cal.confusion(pairs) == {"tp": 1, "fp": 1, "fn": 1, "tn": 1}
    p, r, f1 = cal.precision_recall(cal.confusion(pairs))
    assert (p, r, f1) == (0.5, 0.5, 0.5)


def test_bootstrap_interval_contains_point_estimate():
    pairs = [(KEPT, KEPT)] * 30 + [(DROP, DROP)] * 10 + [(KEPT, DROP)] * 3
    lo, hi = cal.bootstrap_ci(pairs, cal.agreement, rounds=500)
    assert lo <= cal.agreement(pairs) <= hi


def _details():
    raw = json.dumps({"goal_correct": True, "rules": [
        {"n": 1, "evidence": "C++17 only", "kept": True},
        {"n": 2, "evidence": "", "kept": False}]})
    return [{"id": "x", "method": "card", "reply": "Goal: cache. 1. C++17 only", "judge_raw": [raw],
             "goal_correct": True,
             "checks": [{"instruction": "Use C++17", "kept": True},
                        {"instruction": "No Boost", "kept": False}]}]


def test_items_include_goal_and_each_rule_with_evidence():
    items = cal.load_items(_details(), {"x": "LRU cache"})
    assert [it["key"] for it in items] == ["x|card|0", "x|card|1", "x|card|2"]
    assert items[0]["expected"] == "GOAL: LRU cache"
    assert items[1]["evidence"] == "C++17 only"
    assert items[2]["judge_kept"] is False


def test_report_lists_disagreements(tmp_path):
    items = cal.load_items(_details(), {"x": "LRU cache"})
    grades = {"x|card|0": {"human_kept": "1"}, "x|card|1": {"human_kept": "1"},
              "x|card|2": {"human_kept": "1", "note": "reply says no external libs"}}
    report = cal.build_report(items, grades)
    assert "3 of 3 judge verdicts graded" in report
    assert "## Disagreements (1)" in report
    assert "x|card|2" in report and "reply says no external libs" in report


def test_grades_round_trip(tmp_path):
    path = tmp_path / "g.csv"
    cal.write_grades({"a|b|1": {"key": "a|b|1", "id": "a", "method": "b", "n": 1,
                               "expected": "rule, with comma", "human_kept": "0", "note": ""}}, path)
    assert cal.read_grades(path)["a|b|1"]["expected"] == "rule, with comma"


def test_challenge_replies_are_judged_with_the_real_verifier():
    class Scripted:
        def complete(self, messages, json_mode=False, temperature=0.1):
            return json.dumps({"goal_correct": True,
                               "rules": [{"n": 1, "evidence": "C++17", "kept": True},
                                         {"n": 2, "evidence": "", "kept": False}]})
    gold = {"x": {"goal": "LRU cache", "instructions": ["Use C++17", "No Boost"]}}
    challenge = {"replies": [{"id": "x", "reply": "a"}, {"id": "x", "reply": "b"}]}
    out = cal.judge_challenge(Scripted(), challenge, gold)
    assert [d["method"] for d in out] == ["challenge-1", "challenge-2"]
    assert [c["kept"] for c in out[0]["checks"]] == [True, False]
    items = cal.load_items(out, {"x": "LRU cache"})
    assert items[2]["evidence"] == "" and items[1]["evidence"] == "C++17"


def test_every_challenge_reply_points_at_a_dataset_conversation():
    challenge = json.loads((ROOT / "eval" / "calibration" / "challenge_replies.json").read_text())
    gold = cal.gold_from_dataset()
    assert len(challenge["replies"]) >= 12
    assert all(r["id"] in gold and r["reply"].strip() for r in challenge["replies"])
