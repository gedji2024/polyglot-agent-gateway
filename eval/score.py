"""Applies the rules of PROTOCOL.md to a saved run.

    workers/.venv/bin/python eval/score.py results/agents/dev-1
"""
import json
import math
import pathlib
import re
import statistics
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
ABSTAIN = "not in corpus"
PRIMARY = ("llamaindex-rag", "haystack-rag")


def abstained(row):
    return row["status"] == "OK" and ABSTAIN in row["answer"].lower()


def correct(question, row):
    """True when an answerable question got an acceptable answer."""
    if row["status"] != "OK" or abstained(row):
        return False
    found = lambda pattern: re.search(pattern, row["answer"], re.IGNORECASE)
    return all(map(found, question["must_match"])) and not any(map(found, question.get("must_not_match", [])))


def reciprocal_rank(question, row):
    ranks = [p["rank"] for p in row["passages"] if p["doc_id"] in question["gold_docs"] and p["rank"] <= 4]
    return 1 / min(ranks) if ranks else 0.0


def wilson(hits, n, z=1.959964):
    """95% interval for a proportion; behaves well for small n, unlike p +/- 1.96 s."""
    if n == 0:
        return (0.0, 1.0)
    p, d = hits / n, 1 + z * z / n
    middle = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, middle - half), min(1.0, middle + half))


def mcnemar(only_first, only_second):
    """Exact two-sided p-value on the questions where two agents disagree."""
    n = only_first + only_second
    tail = sum(math.comb(n, k) for k in range(min(only_first, only_second) + 1)) / 2**n
    return min(1.0, 2 * tail)


def summarize(questions, rows):
    answerable = {q for q, item in questions.items() if item["answerable"]}
    agents = {}
    for agent_id in dict.fromkeys(row["agent_id"] for row in rows):
        mine = {row["question_id"]: row for row in rows if row["agent_id"] == agent_id}
        yes = [(questions[q], mine[q]) for q in questions if q in answerable and q in mine]
        no = [mine[q] for q in questions if q not in answerable and q in mine]
        hits = sum(correct(q, r) for q, r in yes)
        ranks = [reciprocal_rank(q, r) for q, r in yes]
        done = [r for r in mine.values() if r["status"] == "OK"]
        agents[agent_id] = {
            "correct": hits, "answerable": len(yes), "correct_ci95": [round(x, 3) for x in wilson(hits, len(yes))],
            "abstained_correctly": sum(map(abstained, no)), "unanswerable": len(no),
            "wrongly_abstained": sum(abstained(r) for _, r in yes),
            "hit_at_4": sum(r > 0 for r in ranks), "mrr_at_4": round(statistics.mean(ranks), 3) if ranks else None,
            "errors": len(mine) - len(done),
            "latency_ms_median": statistics.median(r["latency_ms"] for r in done) if done else None,
            "latency_ms_max": max((r["latency_ms"] for r in done), default=None),
            "first_token_ms_median": statistics.median(r["first_token_ms"] for r in done) if done else None,
            "correct_ids": [q["id"] for q, r in yes if correct(q, r)],
        }
    summary = {"agents": agents}
    if all(a in agents for a in PRIMARY):
        a, b = (set(agents[name]["correct_ids"]) for name in PRIMARY)
        summary["primary"] = {"pair": PRIMARY, "only_first_correct": sorted(a - b),
                              "only_second_correct": sorted(b - a), "mcnemar_p": mcnemar(len(a - b), len(b - a))}
    return summary


def main():
    folder = pathlib.Path(sys.argv[1])
    split = json.loads((folder / "meta.json").read_text())["split"]
    questions = {q["id"]: q for q in map(json.loads, (ROOT / f"eval/questions/{split}.jsonl").open())}
    summary = summarize(questions, [json.loads(line) for line in (folder / "rows.jsonl").open()])
    (folder / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print("| Agent | Correct | 95% interval | Abstained correctly | Wrongly abstained | Hit@4 | MRR@4 | Errors "
          "| Median s | Max s | First token s |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for name, s in summary["agents"].items():
        low, high = s["correct_ci95"]
        seconds = [f"{(s[k] or 0) / 1000:.1f}" for k in ("latency_ms_median", "latency_ms_max", "first_token_ms_median")]
        print(f"| {name} | {s['correct']}/{s['answerable']} | {low:.0%} to {high:.0%} "
              f"| {s['abstained_correctly']}/{s['unanswerable']} | {s['wrongly_abstained']} "
              f"| {s['hit_at_4']}/{s['answerable']} | {s['mrr_at_4']} | {s['errors']} | {' | '.join(seconds)} |")
    if "primary" in summary:
        print("\nPrimary comparison:", json.dumps(summary["primary"]))


if __name__ == "__main__":
    main()
