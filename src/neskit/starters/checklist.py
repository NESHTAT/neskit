import neskit as nk

app = nk.App("Neskit × НЕШТАТ  /  Checklist")


@app.page("/")
def home() -> None:
    nk.title("Launch checklist")
    project = nk.text_input("Project", "New workspace", max_length=60)
    with nk.card("Milestones"):
        tasks = [
            nk.checkbox(label)
            for label in (
                "Review content",
                "Check navigation",
                "Test on mobile",
                "Share a preview",
            )
        ]
        done = nk.derived(
            lambda: sum(task.get() for task in tasks) * 100 // len(tasks), *tasks
        )
        nk.progress("Completion", done)
    with nk.expander("Notes"):
        notes = nk.text_input("Project notes", multiline=True, max_length=1000)
    nk.badge(nk.derived(lambda: f"{project.get()} · {done.get()}%", project, done))

    def reset() -> None:
        for task in tasks:
            task.reset()
        project.reset()
        notes.reset()

    nk.button("Start over", reset)


if __name__ == "__main__":
    app.run()
