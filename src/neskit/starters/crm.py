"""Single-user CRM. Run this file to keep data next to the script."""

import sqlite3
from collections.abc import Mapping
from pathlib import Path
from tempfile import TemporaryDirectory

from nicegui import ui

import neskit as nk
from neskit.storage import Collection, Conflict, Record

app = nk.App("Neskit / Contacts", theme=nk.Theme(width=1080, gap=16))
STAGES = ["New", "In progress", "Won", "Lost"]
COLUMNS = ["Contact", "Company", "Email", "Stage", "USD", "Next step"]


@app.page("/")
def home() -> None:
    nk.title("Sales pipeline")
    if __name__ == "__main__":
        path = Path(__file__).with_name("contacts.sqlite3")
        nk.text("Local workspace · shared by all tabs · newest 500 deals")
    else:
        sandbox = TemporaryDirectory()
        ui.context.client.on_delete(sandbox.cleanup)
        path = Path(sandbox.name) / "preview.sqlite3"
        nk.text(
            "Temporary preview · reload clears this page. Download the app to keep changes."
        )
    store = Collection(path, "deals")
    snapshot: dict[str, Record] = {}
    active: Record | None = None
    busy = False
    rows = nk.State[nk.Records]([])
    status = nk.State("Loading…")
    error = nk.State("")

    def total(stages: list[str]) -> int:
        return sum(int(str(row["USD"])) for row in rows.get() if row["Stage"] in stages)

    with nk.grid(3):
        nk.metric("Deals", nk.derived(lambda: len(rows.get()), rows))
        nk.metric("Open USD", nk.derived(lambda: total(STAGES[:2]), rows))
        nk.metric("Won USD", nk.derived(lambda: total(["Won"]), rows))

    async def load() -> None:
        result = await store.latest(500)
        snapshot.clear()
        snapshot.update((item.id, item) for item in result)
        rows.set([{"key": item.id, **item.data} for item in result])

    async def refresh() -> None:
        nonlocal busy
        if busy:
            return
        busy = True
        try:
            await load()
            status.set("Up to date" if snapshot else "Add a deal to get started.")
        except sqlite3.Error:
            status.set("Cannot read the database. Check the folder and refresh.")
        finally:
            busy = False

    def edit(row: Mapping[str, object] | None = None) -> None:
        nonlocal active
        if busy:
            return
        active = snapshot[str(row["key"])] if row is not None else None
        for key, field in fields.items():
            if active is None:
                field.reset()
            else:
                field.set(str(active.data[key]))
        confirm.reset()
        confirm_box.set_visibility(active is not None)
        error.set("")
        editor.open()

    async def commit(remove: bool = False) -> None:
        nonlocal busy
        if busy:
            return
        data = {key: field.get().strip() for key, field in fields.items()}
        if remove:
            if active is None or not confirm.get():
                error.set("Check Confirm deletion first.")
                return
        elif not data["Contact"]:
            error.set("Contact is required.")
            return
        elif not data["USD"].isascii() or not data["USD"].isdigit():
            error.set("Enter a nonnegative whole USD amount.")
            return
        busy = True
        try:
            if remove and active is not None:
                await store.delete(active)
            else:
                await store.save({**data, "USD": int(data["USD"])}, previous=active)
            editor.close()
            status.set("Deleted" if remove else "Saved")
            try:
                await load()
            except sqlite3.Error:
                status.set("Change committed. Refresh to reload the table.")
        except Conflict:
            error.set("This deal changed in another tab. Close, refresh and reopen it.")
        except sqlite3.Error:
            error.set("Cannot write to the database. Check the folder and try again.")
        finally:
            busy = False

    with nk.row():
        nk.button("New deal", lambda: edit())
        nk.button("Refresh", refresh)
        nk.text(status)
    with nk.modal("Deal details") as editor:
        with nk.grid(2):
            fields = {
                "Contact": nk.text_input("Contact", max_length=80),
                "Company": nk.text_input("Company", max_length=80),
                "Email": nk.text_input("Email", max_length=120),
                "Stage": nk.select("Stage", STAGES),
                "USD": nk.text_input("Amount USD", "0", max_length=9),
                "Next step": nk.text_input("Next step", max_length=120),
            }
        nk.text(error)
        nk.button("Save deal", commit)
        with ui.row().classes("items-center") as confirm_box:
            confirm = nk.checkbox("Confirm deletion")
            nk.button("Delete deal", lambda: commit(True))
    nk.table(
        rows,
        COLUMNS,
        page_size=8,
        searchable=True,
        sortable=True,
        exports=("csv", "json"),
        on_edit=edit,
    )
    ui.timer(0.01, refresh, once=True)


if __name__ == "__main__":
    app.run()
