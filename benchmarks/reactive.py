from shiny import App, reactive, render, ui


def server(input, output, session):
    n = reactive.value(0)

    @reactive.effect
    @reactive.event(input.inc)
    def increment():
        n.set(n() + 1)

    @render.text
    def count():
        return f"Count: {n()}"


app = App(
    ui.page_fluid(ui.input_action_button("inc", "Increment"), ui.output_text("count")),
    server,
)
