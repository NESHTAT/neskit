# CRM and local storage

Start from a [base installation](quickstart.md). No database server is required.

```bash
neskit create pipeline -t crm
neskit run pipeline/app.py --open
```

[Download the CRM source](downloads/crm.py){ download="app.py" .download }

## Try a sales pipeline

1. Select **New deal**, enter `Aster` as the contact and `450` as the amount
   in whole US dollars. Save the deal. **Open USD** increases by 450.
2. Find `Aster` using **Search**. Choose **Edit**, change **Stage** to **Won**
   and save. The amount moves to **Won USD**.
3. Use **Export CSV** or **Export JSON** to download the matching rows.
   Search and sorting only affect the table and export. The summary uses the
   newest 500 deals by creation order, including ones hidden by search.
4. Restart the app. It opens the same `contacts.sqlite3` beside `app.py`.
   To remove an entry, open it and check **Confirm deletion** before **Delete deal**.

The standalone app is for one trusted local workspace. The file is unencrypted
and shared across tabs and browser sessions. Press **Refresh** for changes
from other tabs. Stale edits are rejected. Stop the app before copying the
database for backup. The gallery instead uses a temporary database per page.

## Collection API

`Collection(path, name)` names a group of rows inside a local SQLite file.
Use a server-chosen path in an existing writable directory. Each call opens
and closes a connection on a worker thread. The file is created on first use.

```python
from neskit.storage import Collection, Conflict

deals = Collection("pipeline.sqlite3", "deals")

async def example():
    row = await deals.save({"Contact": "Aster", "USD": 450})
    try:
        updated = await deals.save({**row.data, "USD": 500}, previous=row)
        print(await deals.latest(10))
        await deals.delete(updated)
    except Conflict:
        print("Reload the record before editing again.")
```

* `save(data)` inserts a flat mapping following the [record limits](API_SPEC.md#data).
  It returns a `Record` with `id`, `revision` and `data`. Editing the local
  dictionary alone does not write to disk.
* `save(data, previous=row)` replaces the entire record and returns a new
  revision. `delete(row)` removes a matching revision. Both raise `Conflict`
  if the row has changed or disappeared. Database errors raise `sqlite3.Error`.
* `latest(limit=100)` returns 1–500 requested rows or fewer if unavailable.
  Older rows remain on disk. This small snapshot API is intended for local tools.
