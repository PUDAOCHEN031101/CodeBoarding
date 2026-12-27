"""Validation and ordering across streaming relation inputs."""

from weakref import ref

import pytest
from pydantic import ValidationError

from agents.agent_responses import Relation, RelationEdge, SourceCodeReference
from agents.relation_edges import append_or_merge_relation, merge_relations_by_pair


def test_single_append_still_accepts_explicit_pairs_and_label_sensitive_matching() -> None:
    base = Relation(relation="calls", src_name="From", dst_name="To", src_id="1", dst_id="2")
    rows: list[Relation] = []
    append_or_merge_relation(rows, base)
    child = base.model_copy(update={"src_id": "1.1", "dst_id": "2.1", "evidence": "child"})
    append_or_merge_relation(rows, child, key=("1", "2"))
    append_or_merge_relation(rows, base.model_copy(update={"relation": "sends"}), include_relation=True)
    assert [(row.relation, row.evidence) for row in rows] == [("calls", "child"), ("sends", "")]
    assert base.evidence == ""


@pytest.mark.parametrize("bad_first", [False, True])
@pytest.mark.parametrize("include_relation", [False, True])
def test_invalid_relation_is_rejected_even_when_grouped(bad_first: bool, include_relation: bool) -> None:
    valid = Relation(relation="calls", src_name="Source", dst_name="Destination", src_id="1", dst_id="2")
    bad = valid.model_copy(update={"src_name": None})
    rows = [bad, valid] if bad_first else [valid, bad]
    with pytest.raises(ValidationError, match="src_name"):
        merge_relations_by_pair(rows, include_relation)


def test_dupes_release_input_objects_and_preserve_first_key_description() -> None:
    edge = RelationEdge(
        source=SourceCodeReference(qualified_name="a.run"),
        target=SourceCodeReference(qualified_name="b.save"),
        description="first key",
    )
    later = edge.model_copy(update={"description": "later static"})
    refs: list[ref[Relation]] = []

    def rows():
        for index in range(48):
            row = Relation(
                relation=f"label-{index}",
                src_name="From",
                dst_name="To",
                src_id="1",
                dst_id="2",
                key_edges=[edge] if index == 0 else [],
                all_edges=[later] if index else [],
                evidence=f"evidence-{index}" if index >= 1 else "",
                is_static=index == 47,
            )
            refs.append(ref(row))
            yield row
        assert sum(item() is not None for item in refs) <= 2

    (result,) = merge_relations_by_pair(rows())
    assert (result.relation, result.evidence, result.is_static) == ("label-0", "evidence-1", True)
    assert result.all_edges == result.key_edges == [edge]
