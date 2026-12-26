from types import SimpleNamespace

import pytest

from src.helpdesk.rag.shortlist import (
    shortlist_candidates,
)


class FakeEncoder:

    def __init__(self, scores):
        self.scores = scores

    def rerank(self, question, documents):
        return iter(self.scores)


def make_candidates(count):

    return [
        SimpleNamespace(
            chunk_id=index,
            content=f"Policy passage {index}",
        )
        for index in range(count)
    ]


def test_preserves_rrf_candidates():

    candidates = make_candidates(10)

    results = shortlist_candidates(
        question="VPN policy",
        candidates=candidates,
        top_k=6,
        preserve_rrf=2,
        encoder=FakeEncoder(
            list(range(10))
        ),
    )

    ids = [
        item.chunk_id
        for item in results
    ]

    assert len(ids) == 6

    assert 0 in ids

    assert 1 in ids

    assert ids == [9, 8, 7, 6, 1, 0]


def test_no_duplicate_candidates_added():

    candidates = make_candidates(10)

    result = shortlist_candidates(
        question="Test",
        candidates=candidates,
        top_k=6,
        preserve_rrf=2,
        encoder=FakeEncoder(
            [10, 9, 8, 7, 6, 5, 4, 3, 2, 1]
        ),
    )

    ids = [
        item.chunk_id
        for item in result
    ]

    assert len(ids) == 6

    assert len(set(ids)) == 6


def test_small_candidate_pool_unchanged():

    candidates = make_candidates(3)

    assert shortlist_candidates(
        question="Test",
        candidates=candidates,
    ) == candidates


def test_empty_candidate_pool():

    assert shortlist_candidates(
        question="Test",
        candidates=[],
    ) == []


def test_invalid_top_k():

    with pytest.raises(ValueError):

        shortlist_candidates(
            question="Test",
            candidates=[],
            top_k=0,
        )


def test_invalid_rrf_preservation():

    with pytest.raises(ValueError):

        shortlist_candidates(
            question="Test",
            candidates=[],
            top_k=2,
            preserve_rrf=3,
        )


def test_original_candidates_not_modified():

    candidates = make_candidates(10)

    original = list(candidates)

    shortlist_candidates(
        question="Test",
        candidates=candidates,
        encoder=FakeEncoder(
            list(range(10))
        ),
    )

    assert candidates == original