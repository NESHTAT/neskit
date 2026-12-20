import pytest

import neskit as nk


def test_text_substitutions_are_literal_and_detachable():
    name = nk.State("  ")
    count = nk.State(0)
    summary = nk.State("")
    cancel = nk.bind_text(summary, "{1}: {2} / {1}", name, count)
    assert summary.get() == "—: 0 / —"
    name.set(" <i>{2}</i> ")
    count.set(5)
    assert summary.get() == "<i>{2}</i>: 5 / <i>{2}</i>"
    cancel()
    name.set("Other")
    assert "Other" not in summary.get()
    with pytest.raises(ValueError):
        nk.bind_text(summary, "{1.__class__}", name)
    with pytest.raises(ValueError):
        nk.bind_text(summary, "{1}", summary)


def test_formula_updates_and_recovers():
    a, b, out = nk.State(8), nk.State(0), nk.State("")
    cancel = nk.bind_formula(out, "Ratio", "/", a, b)
    assert out.get() == "Ratio: —"
    b.set(3)
    assert out.get() == "Ratio: 2.67"
    a.set(6)
    assert out.get() == "Ratio: 2"
    cancel()
    b.reset()
    assert out.get() == "Ratio: 2"
    for symbol, expected in [("+", 12), ("-", 0), ("*", 36)]:
        detach = nk.bind_formula(out, "Value", symbol, a, a)
        assert out.get() == f"Value: {expected}"
        detach()


def test_on_change_skips_initial_and_equal_values():
    field = nk.State("A")
    seen = []
    detach = field.on_change(lambda: seen.append(field.get()))
    field.set("A")
    assert seen == []
    field.set("B")
    field.set("B")
    field.reset()
    detach()
    field.set("C")
    assert seen == ["B", "A"]


def test_subscriptions():
    value = nk.State(3)
    seen = []
    detach = value.subscribe(seen.append)
    value.update(lambda n: n + 2)
    value.reset()
    detach()
    value.set(9)
    assert (seen, value.get()) == ([3, 5, 3], 9)


def test_invalid_chart():
    with pytest.raises(ValueError):
        nk.sales({"East": [1, 2]}, ["Jan"])


def test_duplicate():
    app = nk.App("Test")
    app.page("/")(lambda: None)
    with pytest.raises(ValueError):
        app.page("/")(lambda: None)


@pytest.mark.parametrize(
    "data",
    [
        b"foo,foo\n1,2",
        b"x,y\n1",
        b"x\n\xff",
        b"x\ny\0z",
        b'x\n"unfinished',
        b"x\n" + b"1\n" * 5001,
        b"x\n" + b"1" * 512000,
        b"x\n" + b"x" * 257,
    ],
)
def test_csv_rejected(data):
    with pytest.raises(ValueError):
        nk.read_csv(data)


def test_csv_quoted():
    assert nk.read_csv(b'\xef\xbb\xbfname,count\r\n"one,two",3\r\n') == [
        {"name": "one,two", "count": "3"}
    ]


def test_derived():
    x = nk.State(2)
    y = nk.State(4)
    result = nk.derived(lambda: x.get() * y.get(), x, y)
    seen = []
    result.subscribe(seen.append)
    x.set(3)
    y.reset()
    y.set(6)
    assert seen == [8, 12, 12, 18]


def test_theme_tokens():
    with pytest.raises(ValueError):
        nk.Theme(primary="red;display:none")
