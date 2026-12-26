import pytest

from src.helpdesk.rag.local_reranker import (
    rerank_texts,
)


class FakeEncoder:

    def __init__(self, scores):

        self.scores = scores

    def rerank(self, question, documents):

        return iter(self.scores)


def test_highest_score_ranked_first():

    results = rerank_texts(
        "VPN policy",
        ["Leave policy", "VPN policy"],
        encoder=FakeEncoder([0.1, 0.9]),
    )

    assert results[0].index == 1

    assert results[0].score == 0.9


def test_preserves_all_candidates():

    results = rerank_texts(
        "Question",
        ["A", "B", "C"],
        encoder=FakeEncoder(
            [0.3, 0.8, 0.5]
        ),
    )

    assert [
        item.index for item in results
    ] == [1, 2, 0]


def test_deterministic_tie_breaking():

    results = rerank_texts(
        "Question",
        ["A", "B"],
        encoder=FakeEncoder([0.5, 0.5]),
    )

    assert [
        item.index for item in results
    ] == [0, 1]


def test_empty_documents():

    assert rerank_texts(
        "Question",
        [],
    ) == []


def test_empty_question_rejected():

    with pytest.raises(ValueError):

        rerank_texts(
            " ",
            ["Document"],
        )


def test_empty_passage_rejected():

    with pytest.raises(ValueError):

        rerank_texts(
            "Question",
            ["Valid content", " "],
        )


def test_invalid_score_count():

    with pytest.raises(RuntimeError):

        rerank_texts(
            "Question",
            ["A", "B"],
            encoder=FakeEncoder([0.5]),
        )


@pytest.mark.parametrize(
    "score",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_non_finite_score_rejected(score):

    with pytest.raises(RuntimeError):

        rerank_texts(
            "Question",
            ["A"],
            encoder=FakeEncoder([score]),
        )


def test_negative_scores_supported():

    results = rerank_texts(
        "Question",
        ["A", "B"],
        encoder=FakeEncoder(
            [-5.0, -1.0]
        ),
    )

    assert results[0].index == 1