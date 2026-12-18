import neskit as nk

app = nk.App("Workspace · Sample data")


@app.page("/")
def home() -> None:
    nk.title("Project overview")
    reviewed = nk.State(0)
    with nk.tabs("Queue", "Notes") as tabs:
        with tabs.panel("Queue"):
            with nk.grid(2):
                with nk.card("Review"):
                    nk.metric("Reviewed", reviewed)
                    nk.button("Review next", lambda: reviewed.update(lambda n: n + 1))
                with nk.card("Session"):
                    nk.text("Start a fresh count.")
                    with nk.modal("Reset the count?") as dialog:
                        nk.button("Reset", reviewed.reset)
                    nk.button("Manage", dialog.open)
        with tabs.panel("Notes"):
            nk.text("The count belongs to this page. Reloading resets it.")


if __name__ == "__main__":
    app.run()
