"""Reciprocal rank fusion."""

from uuid import UUID

from ntk.search.engine import RRF_K, fuse

A, B, C = (UUID(int=n) for n in (1, 2, 3))


def test_items_ranked_well_by_both_lists_win() -> None:
    fused = fuse([[A, B, C], [B, A]])
    assert [chunk for chunk, _ in fused] == [A, B, C]  # A and B tie on score; ids break ties
    assert fused[0][1] == 1 / (RRF_K + 1) + 1 / (RRF_K + 2)
    assert fused[2][1] == 1 / (RRF_K + 3)


def test_one_list_keeps_its_order_and_empty_input_gives_nothing() -> None:
    assert [chunk for chunk, _ in fuse([[C, A, B]])] == [C, A, B]
    assert fuse([]) == fuse([[]]) == []
