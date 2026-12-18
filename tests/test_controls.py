import pytest

import neskit as nk


def test_theme_import():
    theme = nk.Theme(
        mode="system", primary="#16403f", width=1020, gap=20, ink="#abcdEF"
    )
    assert nk.Theme.from_json(theme.to_json()) == theme
    for data in (
        '{"gap":5,"gap":10}',
        '{"ink":"url(x)"}',
        '{"radius":true}',
        '{"mode":[]}',
        '{"custom":1}',
        "[]",
        " " * 4100,
    ):
        with pytest.raises(ValueError):
            nk.Theme.from_json(data)


def test_invalid_control_configuration():
    for day in ("2026-02-29", "20250410", "2026-W01-1"):
        with pytest.raises(ValueError):
            nk.date_input("From", day)
    with pytest.raises(ValueError):
        nk.select("Project", ["a", "a"])
    with pytest.raises(ValueError):
        nk.slider("Seat", 0, 10, step=3)
    with pytest.raises(ValueError):
        nk.slider("Level", 0, 10, value=3, step=2)
    with pytest.raises(ValueError):
        nk.text_input("Notes", "Long", max_length=2)
