"""The scoring rules decide every published number, so they are tested too."""
import importlib.util
import pathlib

import pytest

path = pathlib.Path(__file__).resolve().parents[2] / "eval" / "score.py"
spec = importlib.util.spec_from_file_location("score", path)
score = importlib.util.module_from_spec(spec)
spec.loader.exec_module(score)

QUESTION = {"id": "Q", "answerable": True, "gold_docs": ["b"], "must_match": [r"\b20\b", "sec"], "must_not_match": ["minute"]}


@pytest.mark.parametrize("answer, status, expected", [
    ("It waits 20 seconds.", "OK", True),
    ("It waits 200 seconds.", "OK", False),
    ("20 seconds, or a minute", "OK", False),
    ("20 seconds. NOT IN CORPUS", "OK", False),
    ("It waits 20 seconds.", "DEADLINE_EXCEEDED", False),
])
def test_correct(answer, status, expected):
    assert score.correct(QUESTION, {"status": status, "answer": answer}) is expected


def test_reciprocal_rank_uses_the_first_gold_document():
    row = {"passages": [{"doc_id": "a", "rank": 1}, {"doc_id": "b", "rank": 2}, {"doc_id": "b", "rank": 3}]}
    assert score.reciprocal_rank(QUESTION, row) == 0.5
    assert score.reciprocal_rank(QUESTION, {"passages": []}) == 0


def test_wilson_matches_published_values():
    # Newcombe (1998), table I: 81/263 and 0/20.
    assert score.wilson(81, 263) == pytest.approx((0.2553, 0.3662), abs=1e-4)
    assert score.wilson(0, 20) == pytest.approx((0.0, 0.1611), abs=1e-4)


def test_mcnemar_exact():
    assert score.mcnemar(0, 0) == 1
    assert score.mcnemar(0, 5) == pytest.approx(0.0625)
    assert score.mcnemar(3, 3) == 1
