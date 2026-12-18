import neskit as nk

app = nk.App("Neskit × НЕШТАТ  /  Data exchange")


@app.page("/")
def home():
    nk.title("Import a table")
    nk.text("UTF-8 CSV, tabular JSON or one-sheet XLSX · up to 512 KB")
    data = nk.State[nk.Records]([])
    nk.text("Required columns: region, day, minutes")
    nk.data_upload(data, xlsx=True, required=["region", "day", "minutes"])
    nk.table(
        data,
        ["region", "day", "minutes"],
        searchable=True,
        sortable=True,
        exports=("csv", "json", "xlsx"),
    )


app.run()
