import asyncio

import pytest
from pydantic import ValidationError

from neskit.assistant import PagePlan, merge, offline, propose
from neskit.builder import Block, Draft, Page, python_source, restore, serialize


def test_proposals_preserve_pages_and_remap_links():
    original = Draft(
        (Block("title", "Home"),),
        theme="Ink",
        pages=(Page("Work", "/work", (Block("text", "Keep me"),), 3),),
    )
    for brief in (
        "Studio pulse",
        "SQLite orders",
        "План продаж на 45%",
        "Finance",
        "Задачи",
        "API sales",
    ):
        proposal = offline(brief)
        new = merge(original.screen(1), proposal, append=True)
        project = original.with_screen(1, new)
        assert project.blocks == original.blocks and project.theme == "Ink"
        assert new.columns == 3 and new.blocks[0].label == "Keep me"
        for item, added in zip(proposal.blocks, new.blocks[1:], strict=True):
            if item.source:
                assert (
                    new.blocks[added.source - 1].uid
                    == proposal.blocks[item.source - 1].uid
                )
        assert restore(serialize(project)) == project
        compile(python_source(project), "app.py", "exec")
    with pytest.raises(ValueError):
        merge(
            Draft(tuple(Block("text", str(i)) for i in range(24))),
            proposal,
            append=True,
        )


def test_model_cannot_supply_python_api_connections_or_block_ids():
    item = dict(kind="text", label="Example", value="", source=0, group="", measure="")
    for extra in (
        {"kind": "python"},
        {"kind": "api"},
        {"uid": "existing"},
        {"source": True},
        {"code": "pass"},
    ):
        with pytest.raises(ValidationError):
            PagePlan.model_validate({"columns": 1, "blocks": [item | extra]})
    for brief in ("", " " * 3, "a" * 1501, "unrecognized"):
        with pytest.raises(ValueError):
            asyncio.run(propose(brief))
