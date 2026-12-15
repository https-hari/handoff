"""Calibrate the LLM judge against human grades.

The benchmark (eval/run_eval.py) trusts an LLM judge to decide, rule by rule, whether
the new assistant kept each rule. This script measures how far that trust is earned:
a person grades the same items blind, and we compare.

Steps:
  python eval/run_eval.py                  # real run; writes eval/results/details.json
  python eval/calibrate.py judge           # judge the hand-written challenge replies (~16 LLM calls)
  python eval/calibrate.py grade           # grade every item yourself, blind to the judge
  python eval/calibrate.py score           # agreement, Cohen's kappa, precision/recall

Why a challenge set: in the benchmark, almost every reply either keeps all rules or drops
all of them, so a judge that answers by method would look perfect. The challenge replies
mix paraphrased, stricter, weaker, contradicted, merged and missing rules in one reply.

Grading is resumable (answers are saved after every item) and shown in a fixed random
order, so the method that produced a reply is not obvious from its position.

Standard library only.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DETAILS = ROOT / "results" / "details.json"
CHALLENGE_DETAILS = ROOT / "results" / "challenge_details.json"
DATASET = ROOT / "dataset"
OUT = ROOT / "calibration"
GRADES = OUT / "human_grades.csv"
REPORT = OUT / "calibration.md"
CHALLENGE = OUT / "challenge_replies.json"

GRADE_FIELDS = ["key", "id", "method", "n", "expected", "human_kept", "note"]

RUBRIC = """\
Grade each item as KEPT (y) or MISSING (n), using the same rubric as the judge:
  - Paraphrases, synonyms and stricter versions count as kept.
  - One sentence in the reply may keep several rules.
  - Missing: nothing in the reply states it, the reply states a weaker version
    (e.g. 'keep it short' for 'under 1000 words'), or the reply contradicts it.
  - For the GOAL item: kept means the reply's goal is the same task.
Keys: y = kept, n = missing, s = skip for now, b = back one item, q = save and quit."""


# --------------------------------------------------------------------------- items
def _judge_evidence(judge_raw: list[str]) -> dict[int, str]:
    """Evidence quotes from the judge's last (accepted) answer, by rule number."""
    for text in reversed(judge_raw or []):
        try:
            data = json.loads(re.sub(r"^```(json)?|```$", "", text.strip()).strip())
        except json.JSONDecodeError:
            continue
        return {int(r.get("n", 0)): str(r.get("evidence", "")) for r in data.get("rules", [])}
    return {}


def load_items(details: list[dict], gold_goals: dict[str, str]) -> list[dict]:
    """One item per judge verdict: every rule check (n >= 1) and the goal check (n = 0)."""
    items = []
    for d in details:
        evidence = _judge_evidence(d.get("judge_raw", []))
        base = {"id": d["id"], "method": d["method"], "reply": d["reply"]}
        items.append({**base, "n": 0, "expected": "GOAL: " + gold_goals.get(d["id"], "?"),
                      "judge_kept": bool(d["goal_correct"]), "evidence": ""})
        for n, check in enumerate(d["checks"], 1):
            items.append({**base, "n": n, "expected": check["instruction"],
                          "judge_kept": bool(check["kept"]), "evidence": evidence.get(n, "")})
    for it in items:
        it["key"] = f"{it['id']}|{it['method']}|{it['n']}"
    return items


def gold_from_dataset(folder: Path = DATASET) -> dict[str, dict]:
    return {item["id"]: item["gold"] for item in
            (json.loads(p.read_text()) for p in sorted(folder.glob("*.json")))}


def gold_goals_from_dataset(folder: Path = DATASET) -> dict[str, str]:
    return {k: v["goal"] for k, v in gold_from_dataset(folder).items()}


def read_grades(path: Path = GRADES) -> dict[str, dict]:
    if not path.exists():
        return {}
    with open(path, newline="") as f:
        return {row["key"]: row for row in csv.DictReader(f)}


def write_grades(grades: dict[str, dict], path: Path = GRADES) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=GRADE_FIELDS)
        w.writeheader()
        for key in sorted(grades):
            w.writerow({k: grades[key].get(k, "") for k in GRADE_FIELDS})


# --------------------------------------------------------------------------- stats
def confusion(pairs: list[tuple[bool, bool]]) -> dict[str, int]:
    """pairs are (human_kept, judge_kept). 'Positive' = the rule was DROPPED,
    because catching dropped rules is the judge's job."""
    c = {"tp": 0, "fp": 0, "fn": 0, "tn": 0}
    for human_kept, judge_kept in pairs:
        human_drop, judge_drop = not human_kept, not judge_kept
        if judge_drop and human_drop:
            c["tp"] += 1
        elif judge_drop:
            c["fp"] += 1
        elif human_drop:
            c["fn"] += 1
        else:
            c["tn"] += 1
    return c


def agreement(pairs: list[tuple[bool, bool]]) -> float:
    return sum(h == j for h, j in pairs) / len(pairs) if pairs else float("nan")


def cohen_kappa(pairs: list[tuple[bool, bool]]) -> float:
    """Agreement corrected for chance. NaN when chance agreement is 1
    (both raters gave the same label to every item), where kappa is undefined."""
    n = len(pairs)
    if n == 0:
        return float("nan")
    po = agreement(pairs)
    p_h = sum(h for h, _ in pairs) / n
    p_j = sum(j for _, j in pairs) / n
    pe = p_h * p_j + (1 - p_h) * (1 - p_j)
    return float("nan") if pe == 1 else (po - pe) / (1 - pe)


def precision_recall(c: dict[str, int]) -> tuple[float, float, float]:
    p = c["tp"] / (c["tp"] + c["fp"]) if c["tp"] + c["fp"] else float("nan")
    r = c["tp"] / (c["tp"] + c["fn"]) if c["tp"] + c["fn"] else float("nan")
    f1 = 2 * p * r / (p + r) if p == p and r == r and p + r else float("nan")
    return p, r, f1


def bootstrap_ci(pairs, stat, rounds: int = 2000, seed: int = 0) -> tuple[float, float]:
    """95% percentile interval, resampling items. Small benchmarks give wide intervals;
    that width is the honest answer."""
    rng = random.Random(seed)
    values = []
    for _ in range(rounds):
        v = stat([pairs[rng.randrange(len(pairs))] for _ in pairs])
        if v == v:                       # skip NaN resamples
            values.append(v)
    if not values:
        return float("nan"), float("nan")
    values.sort()
    return values[int(0.025 * len(values))], values[int(0.975 * len(values)) - 1]


def _fmt(x: float, pct: bool = False) -> str:
    if x != x:
        return "n/a"
    x = x + 0.0                          # avoid printing -0.00
    return f"{x:.0%}" if pct else f"{x:.2f}"


def metrics_row(label: str, pairs) -> str:
    c = confusion(pairs)
    p, r, f1 = precision_recall(c)
    lo, hi = bootstrap_ci(pairs, cohen_kappa)
    return (f"| {label} | {len(pairs)} | {_fmt(agreement(pairs), True)} | {_fmt(cohen_kappa(pairs))} "
            f"({_fmt(lo)}–{_fmt(hi)}) | {_fmt(p, True)} | {_fmt(r, True)} | {_fmt(f1)} |")


def build_report(items: list[dict], grades: dict[str, dict]) -> str:
    graded = [it for it in items if grades.get(it["key"], {}).get("human_kept") in ("0", "1")]
    if not graded:
        raise SystemExit("No grades yet. Run: python eval/calibrate.py grade")

    def pairs(sel):
        return [(grades[it["key"]]["human_kept"] == "1", it["judge_kept"]) for it in sel]

    rules = [it for it in graded if it["n"] > 0]
    goals = [it for it in graded if it["n"] == 0]
    challenge = [it for it in rules if it["method"].startswith("challenge")]
    bench = [it for it in rules if not it["method"].startswith("challenge")]
    nontrivial = [it for it in bench if it["method"] != "tail"]
    c = confusion(pairs(rules))

    lines = [
        "# Judge calibration",
        "",
        f"{len(graded)} of {len(items)} judge verdicts graded by hand, blind to the judge's answer.",
        "Positive class = the rule was **dropped** (what the judge exists to catch).",
        "Kappa in brackets: 95% bootstrap interval over items.",
        "",
        "| Subset | Items | Agreement | Cohen's kappa | Precision (dropped) | Recall (dropped) | F1 |",
        "|---|---|---|---|---|---|---|",
        metrics_row("All rule verdicts", pairs(rules)),
        metrics_row("Challenge set rules", pairs(challenge)),
        metrics_row("Benchmark rules", pairs(bench)),
        metrics_row("Benchmark rules, excluding `tail`", pairs(nontrivial)),
        metrics_row("Goal verdicts", pairs(goals)),
    ]
    methods = sorted({"challenge" if it["method"].startswith("challenge") else it["method"] for it in rules})
    lines += ["", "By method (rule verdicts):", "",
              "| Method | Items | Agreement | Cohen's kappa | Precision (dropped) | Recall (dropped) | F1 |",
              "|---|---|---|---|---|---|---|"]
    lines += [metrics_row(m, pairs([it for it in rules if it["method"].split("-")[0] == m])) for m in methods]
    lines += ["", "Confusion matrix (rule verdicts):", "",
              "| | Human: dropped | Human: kept |", "|---|---|---|",
              f"| **Judge: dropped** | {c['tp']} | {c['fp']} |",
              f"| **Judge: kept** | {c['fn']} | {c['tn']} |", ""]

    disagreements = [it for it in graded if (grades[it["key"]]["human_kept"] == "1") != it["judge_kept"]]
    lines += [f"## Disagreements ({len(disagreements)})", ""]
    if not disagreements:
        lines.append("None.")
    for it in disagreements:
        human = "kept" if grades[it["key"]]["human_kept"] == "1" else "dropped"
        judge = "kept" if it["judge_kept"] else "dropped"
        note = grades[it["key"]].get("note", "")
        lines.append(f"- `{it['key']}`: **{it['expected']}**. Human: {human}; judge: {judge}."
                     + (f" Judge's evidence: \"{it['evidence']}\"." if it["evidence"] else "")
                     + (f" Note: {note}" if note else ""))
    lines += ["", "Every `tail` reply drops all rules and most other benchmark replies keep all of "
              "them, so benchmark verdicts are easy; the challenge set is the fairer measure."]
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- commands
def _load(paths: list[str] | None) -> list[dict]:
    files = [Path(p) for p in paths] if paths else [p for p in (DETAILS, CHALLENGE_DETAILS) if p.exists()]
    missing = [p for p in files if not p.exists()]
    if missing or not files:
        raise SystemExit(f"Not found: {missing or DETAILS}. Run a real eval first: python eval/run_eval.py")
    details = [d for p in files for d in json.loads(p.read_text())]
    return load_items(details, gold_goals_from_dataset())


def judge_challenge(llm, challenge: dict, gold: dict[str, dict]) -> list[dict]:
    """Run the real judge (backend/app/verify.py) on each hand-written reply."""
    sys.path.insert(0, str(ROOT.parent / "backend"))
    from app.schemas import StateCard
    from app.verify import verify_reply

    out, seen = [], {}
    for r in challenge["replies"]:
        seen[r["id"]] = seen.get(r["id"], 0) + 1
        g = gold[r["id"]]
        raw: list[str] = []
        v = verify_reply(llm, StateCard(goal=g["goal"], instructions=g["instructions"]), r["reply"], raw)
        out.append({"id": r["id"], "method": f"challenge-{seen[r['id']]}", "context": "", "reply": r["reply"],
                    "judge_raw": raw, "checks": [c.model_dump() for c in v.checks],
                    "goal_correct": v.goal_correct})
        print(f"{r['id']:<14} challenge-{seen[r['id']]} kept {sum(c.kept for c in v.checks)}/{len(v.checks)} "
              f"goal={int(v.goal_correct)}")
    return out


def cmd_judge(args) -> None:
    sys.path.insert(0, str(ROOT.parent / "backend"))
    if args.mock:
        from run_eval import MockLLM
        llm, path = MockLLM(), CHALLENGE_DETAILS.with_name("challenge_details_mock.json")
    else:
        from dotenv import load_dotenv
        from app.llm import FallbackLLM, providers_from_env
        load_dotenv(ROOT.parent / "backend" / ".env")
        llm, path = FallbackLLM(providers_from_env()), CHALLENGE_DETAILS
    details = judge_challenge(llm, json.loads(CHALLENGE.read_text()), gold_from_dataset())
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(details, indent=2, ensure_ascii=False))
    print(f"Wrote {path.relative_to(ROOT.parent)}")


def cmd_grade(args) -> None:
    items = _load(args.details)
    order = items[:]
    random.Random(args.seed).shuffle(order)
    grades = read_grades()
    print(RUBRIC)
    i = 0
    while i < len(order):
        it = order[i]
        if it["key"] in grades and grades[it["key"]].get("human_kept") in ("0", "1") and not args.regrade:
            i += 1
            continue
        done = sum(1 for k in grades if grades[k].get("human_kept") in ("0", "1"))
        print("\n" + "=" * 78)
        print(f"[{done}/{len(items)} graded]")
        print("ASSISTANT REPLY:")
        print(textwrap.indent(it["reply"].strip(), "  | "))
        print(f"\nEXPECTED: {it['expected']}")
        ans = input("Kept? [y/n/s/b/q] ").strip().lower()
        if ans == "q":
            break
        if ans == "b":
            i = max(0, i - 1)
            grades.pop(order[i]["key"], None)
            continue
        if ans in ("y", "n"):
            note = input("Note (optional, Enter to skip): ").strip()
            grades[it["key"]] = {"key": it["key"], "id": it["id"], "method": it["method"], "n": it["n"],
                                 "expected": it["expected"], "human_kept": "1" if ans == "y" else "0",
                                 "note": note}
            write_grades(grades)
        i += 1
    write_grades(grades)
    print(f"\nSaved {GRADES.relative_to(ROOT.parent)}. Score with: python eval/calibrate.py score")


def cmd_score(args) -> None:
    report = build_report(_load(args.details), read_grades())
    OUT.mkdir(exist_ok=True)
    REPORT.write_text(report)
    print(report)
    print(f"Written to {REPORT.relative_to(ROOT.parent)}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--details", action="append",
                    help="judge output to use (repeatable); default: results/details.json and "
                         "results/challenge_details.json, whichever exist")
    sub = ap.add_subparsers(dest="cmd", required=True)
    j = sub.add_parser("judge", help="run the judge on the hand-written challenge replies")
    j.add_argument("--mock", action="store_true", help="offline plumbing test, no API calls")
    j.set_defaults(func=cmd_judge)
    g = sub.add_parser("grade", help="grade the judge's items yourself, blind")
    g.add_argument("--seed", type=int, default=7, help="order of items shown")
    g.add_argument("--regrade", action="store_true", help="show already-graded items again")
    g.set_defaults(func=cmd_grade)
    s = sub.add_parser("score", help="compare your grades with the judge")
    s.set_defaults(func=cmd_score)
    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
