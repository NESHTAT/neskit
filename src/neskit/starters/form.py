import neskit as nk

app = nk.App("Registration · Demo")


@app.page("/")
def home() -> None:
    nk.title("Workshop booking")
    result = nk.State("Choose 1–8 seats. This demo stores nothing.")

    def book(values: dict[str, str]) -> None:
        result.set(f"{values['team']} · {values['seats']} seats requested")

    nk.form(
        {
            "team": nk.Field("Team", max_length=50),
            "seats": nk.Field(
                "Seats",
                max_length=1,
                validate=lambda n: None if n in "12345678" else "Choose 1–8",
            ),
        },
        book,
    )
    nk.text(result)


if __name__ == "__main__":
    app.run()
