from delivery import FIELDS, REDUCERS, REGIONS, aggregate, select, summarize, validate

import neskit as nk

app = nk.App("Neskit × НЕШТАТ  /  Data")


@app.page("/")
def home():
    nk.title("Delivery times")
    nk.text("Upload a CSV with region, day and minutes. Local demo · no AI requests.")
    records = nk.State[list[dict[str, str]]]([])
    nk.csv_upload(records, validate)
    region = nk.choice(REGIONS)
    method = nk.choice(list(REDUCERS))
    rows = nk.derived(lambda: select(records.get(), region.get()), records, region)
    points = nk.derived(lambda: aggregate(rows.get(), method.get()), rows, method)
    nk.chart(points)
    nk.task(
        "Summarize",
        lambda progress: summarize(points.get(), progress),
        invalidate_on=(points,),
    )
    nk.table(rows, FIELDS, page_size=3)


app.run()
