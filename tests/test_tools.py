import asyncio

import pytest

import neskit as nk
from neskit.tools import _Action


@pytest.fixture
def context():
    calls = []
    events = []
    policy = {"allow": True}
    owner = object()

    @nk.tool(
        permission="test.sum",
        visible=("quantity",),
        authorize=lambda args: policy["allow"] and 0 < args["quantity"] <= 5,
    )
    async def record(quantity: int, reference: str):
        """Record a test quantity."""
        calls.append(quantity)
        await asyncio.sleep(0)
        return reference

    def prepare(raw='{"quantity":2,"reference":"hidden"}', name="record"):
        return _Action.prepare(owner, {"record": record}, name, raw, 30, events.append)

    return prepare, owner, calls, events, policy


def test_approval_is_bound_and_consumed(context):
    prepare, owner, calls, events, _ = context
    proposal = prepare()
    assert proposal.display() == {"quantity": 2}
    with pytest.raises(PermissionError):
        asyncio.run(proposal.execute(object(), proposal.id))
    with pytest.raises(PermissionError):
        asyncio.run(proposal.execute(owner, "other"))
    assert not calls

    async def race():
        return await asyncio.gather(
            *(proposal.execute(owner, proposal.id) for _ in range(2)),
            return_exceptions=True,
        )

    results = asyncio.run(race())
    assert calls == [2]
    assert results[0] == "hidden" and isinstance(results[1], PermissionError)
    assert [event.status for event in events] == ["proposed", "approved", "completed"]
    assert "hidden" not in repr(events)
    assert len({event.digest for event in events}) == 1


def test_authority_rechecked(context):
    prepare, owner, calls, events, policy = context
    proposal = prepare()
    policy["allow"] = False
    with pytest.raises(PermissionError):
        asyncio.run(proposal.execute(owner, proposal.id))
    with pytest.raises(PermissionError):
        prepare()
    assert not calls
    assert [e.status for e in events] == ["proposed", "denied", "denied"]


def test_invalid_or_expired_action(context):
    prepare, owner, calls, events, _ = context
    for raw in [
        '{"quantity":"2","reference":"x"}',
        '{"quantity":2,"reference":"x","extra":3}',
        '{"quantity":2,"quantity":3,"reference":"x"}',
    ]:
        with pytest.raises(ValueError):
            prepare(raw)
    with pytest.raises(ValueError):
        prepare(name="not_registered")
    pending = prepare()
    pending.cancel()
    with pytest.raises(PermissionError):
        asyncio.run(pending.execute(owner, pending.id))
    expired = prepare()
    expired.deadline = 0
    with pytest.raises(TimeoutError):
        asyncio.run(expired.execute(owner, expired.id))
    assert not calls
    assert [e.status for e in events] == [
        "proposed",
        "cancelled",
        "proposed",
        "expired",
    ]
