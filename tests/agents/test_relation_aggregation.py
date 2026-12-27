"""Compare complete relation objects, including the fields excluded from JSON serialization."""

from random import Random

import pytest

from agents.agent_responses import Relation, RelationCallSite, RelationEdge, SourceCodeReference
from agents.relation_edges import merge_relations_by_pair


def reference(rows: list[Relation], include_relation: bool) -> list[Relation]:
    result: list[Relation] = []
    for row in rows:
        addition = row.with_merged_edges()
        for original in result:
            if original.pair_key(include_relation) == addition.pair_key(include_relation):
                original.merge_edges_from(addition)
                break
        else:
            result.append(addition)
    return result


def edge(number: int) -> RelationEdge:
    return RelationEdge(
        source=SourceCodeReference(qualified_name=f"src.{number % 3}"),
        target=SourceCodeReference(qualified_name=f"dst.{number % 5}"),
        call_sites=[RelationCallSite(line=number + 1, column=number % 4)],
        description=f"edge-{number}",
    )


def rows_for(seed: int) -> list[Relation]:
    rng = Random(seed)
    edges = [edge(n) for n in range(24)]
    return [
        Relation(
            relation=rng.choice(["calls", "reads", ""]),
            src_id=rng.choice(["", "a", "b", "x.y"]),
            dst_id=rng.choice(["b", "", "x.y", "a"]),
            src_name=f"source-{i}",
            dst_name=f"target-{i}",
            evidence=rng.choice(["", "", f"context-{i}"]),
            is_static=rng.choice([False, True]),
            key_edges=rng.choices(edges, k=rng.randrange(5)),
            all_edges=rng.choices(edges, k=rng.randrange(6)),
        )
        for i in range(rng.randrange(100))
    ]


@pytest.mark.parametrize("include_relation", [False, True])
def test_preserves_order_labels_spans_evidence_and_ownership(include_relation: bool) -> None:
    for seed in range(32):
        rows = rows_for(seed)
        before = [r.model_copy(deep=True) for r in rows]
        result = merge_relations_by_pair(rows, include_relation)
        assert result == reference(rows, include_relation), f"seed {seed}"
        assert rows == before
        for item in result:
            item.key_edges.clear()
            item.all_edges.clear()
        assert rows == before


def test_earlier_key_edges_stay_ahead_of_later_all_edges() -> None:
    a, b, c = (edge(n) for n in range(3))
    first = Relation(relation="calls", src_name="source", dst_name="target", all_edges=[a], key_edges=[b])
    later = first.model_copy(update={"relation": "reads", "evidence": "link", "all_edges": [c, b], "key_edges": [a]})
    merged = merge_relations_by_pair([first, later])
    assert len(merged) == 1
    assert merged[0].all_edges == [a, b, c]
    assert merged[0].key_edges == [b, a]
    assert merged[0].relation == "calls"
    assert merged[0].evidence == "link"
    assert len(merge_relations_by_pair([first, later], True)) == 2
    assert merge_relations_by_pair([]) == []
