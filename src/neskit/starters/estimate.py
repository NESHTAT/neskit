import neskit as nk

app = nk.App("Neskit × НЕШТАТ  /  Estimate")


@app.page("/")
def home() -> None:
    nk.title("Team budget")
    nk.text("Sample monthly rates per seat · USD")
    rates = {"Basic": 12, "Plus": 24, "Studio": 48}
    with nk.card("Plan"):
        plan = nk.select("Tier", list(rates))
        seats = nk.slider("Seats", 1, 50, value=5)
        annual = nk.switch("Annual billing · 20% off")

    def estimate() -> str:
        monthly = rates[plan.get()] * seats.get()
        if annual.get():
            return f"${monthly * 12 * 80 / 100:,.2f} per year"
        return f"${monthly:,.2f} per month"

    with nk.card("Estimated total"):
        nk.text(nk.derived(estimate, plan, seats, annual))
        nk.badge(nk.derived(lambda: f"{plan.get()} plan", plan))


if __name__ == "__main__":
    app.run()
