import neskit as nk

app = nk.App("Neskit × НЕШТАТ  /  Forms")


@app.page("/")
def home():
    nk.title("Workshop booking")
    result = nk.State("")

    def book(values):
        result.set(f"Requested {values['seats']} seats for {values['team']}")

    nk.form(
        {
            "team": nk.Field("Team", max_length=60),
            "seats": nk.Field(
                "Seats",
                validate=lambda n: (
                    None if n.isdecimal() and 1 <= int(n) <= 20 else "Choose 1–20"
                ),
            ),
        },
        book,
    )
    nk.text(result)


app.run()
