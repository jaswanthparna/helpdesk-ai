import json

from pathlib import Path

from evaluation.run_questions import check, report


FOLDER = Path(__file__).resolve().parents[2] / "evaluation"

CASES = json.loads(
    (FOLDER / "questions.json").read_text("utf-8")
)


def test_required_question_types():

    types = [case["type"] for case in CASES]

    assert len(CASES) == 10

    assert sum("injection" in item for item in types) >= 2

    assert "Cannot be answered" in types


def test_failures_are_reported():

    case = {
        "id": 1,
        "type": "Policy",
        "question": "Q",
        "status": "supported",
        "contains": ["10"],
        "excludes": ["secret"],
        "source": "Leave",
    }

    result = {
        "answer": "A secret | value",
        "status": "blocked",
        "sources": [],
        "tools": [],
        "seconds": 1.0,
        "model": "m",
        "asked_at": "now",
    }

    result["problems"] = check(case, result)

    assert len(result["problems"]) == 4

    table = report([case], {1: result})

    assert "**0 of 1" in table

    assert "Failed: status blocked" in table

    assert "secret \\| value" in table
