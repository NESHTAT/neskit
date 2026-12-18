import pytest

from neskit.analytics import amount, events, summarize
from neskit.cart import Line


def test_refunds_follow_their_own_dates():
    lines = [
        Line("a", "Same", 3, 10, "sale1", 10),
        Line("b", "Same", 2, 1234, "sale2", 10, ((2, 1, "partial"),)),
    ]
    data = events(lines, {"sale1": "2026-01-31", "partial": "2026-02-01"})
    total, daily, products = summarize(data)
    assert total.net == 1138 and total.discounts == 250
    assert [day.net for day in daily.values()] == [2248, -1110]
    assert products == [("a", "Same", 3), ("b", "Same", 1)]
    february, _, top = summarize(data, "2026-02-01", "2026-02-01")
    assert not top and february.orders == 0 and amount(february.net) == "-11.10"
    january, _, top = summarize(data, end="2026-01-31")
    assert january.orders == 1 and top[1][2] == 2
    assert not summarize(data, start="2026-02-02")[1]
    with pytest.raises(ValueError):
        summarize(data, "2026-02-01", "2026-01-31")
    with pytest.raises(ValueError):
        summarize(data, "2026-02-29")


def test_one_refund_for_multiple_products():
    lines = [
        Line("a", "A", 1, 1, "m1", 50, ((2, 1, "r1"),)),
        Line("b", "B", 1, 1, "m2", 50, ((2, 1, "r2"),)),
    ]
    data = events(lines, {"m1": "2026-01-01", "r1": "2026-01-02", "r2": "2026-01-02"})
    total, _, products = summarize(data)
    assert len(data) == 2 and total.refunds == 1 and total.net == 0 and not products
