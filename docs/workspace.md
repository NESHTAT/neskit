# Workspace

Workspace manages your projects. Builder turns a visual layout into Python.
Each running app has its own local address, separate from Workspace.

## Build your first app

1. Run `neskit workspace` and visit the address printed in the terminal.
2. Choose **Build your first app**. Select **Change heading**, type
   `Book club` and click **Apply**. Check the generated Python under the preview.
3. Click **Increment**. The counter starts at zero whenever the page opens.
4. Choose **Save to Workspace**, name the project `books` and save.
   If the name is taken, edit it in place. Workspace focuses **Start** on
   the new card. Press Enter or click **Start**, then select **Open app**.

Use **Open full editor** to add more components, or **Download app.py**
to work with the generated file. **Blank canvas** starts an empty app.
**Choose a layout** opens editable examples.

## Start from a Python template { #starters }

1. Select **New project** or **Use template** in a live preview.
   Workspace suggests `counter` for the counter, then `counter-2`, `counter-3`
   and so on if earlier names are taken.
2. Keep the suggestion or type a name. Switching templates updates the
   suggestion but keeps your custom name. If another tab takes the name,
   correct it in the same dialog.
3. Press Enter in the name field. Focus moves to **Start**. Press Enter
   again and select **Open app**.
4. In the counter, **Increment** adds one and **Reset** returns to zero.
   Edit `app.py` in the project folder to customize the app.

## Recent projects { #recent }

Select **Recent** under **Projects** to see up to five projects, newest first.
A successful launch or opening a saved project in Builder moves it to the top.
Search narrows these results. Select **Recent** again to keep the search
and return to all projects.

Workspace stores only names in `.neskit-recent.json` in the shared Workspace
folder. If it cannot write there, new history lasts until Workspace stops.

## Favorites and project status { #favorites }

Select the star beside a project, then **Favorites**. Choose **Running**
under **Project status** to see only running favorites. Stopping an app
removes it from that view. Select **All states** to see it again.
Search and **Recent** narrow the same list.

Select the star again to remove a favorite. Workspace stores up to 256
names in `.neskit-favorites.json` in the shared Workspace folder.

## Language and local folder

Workspace uses the preferred supported browser language. Choose **RU** or
**EN** in the header to remember a preference for this host. Open `/?lang=ru`
or `/?lang=en` to select a language directly. The gallery and Builder follow
this setting. New Russian examples include translated labels. Changing the
Workspace language leaves existing project labels, field names and data intact.
Use **Page settings → App language** to set built-in table controls for the
generated app independently. Save and restart the app to apply that setting.

Run `neskit workspace --open` from an [activated environment](quickstart.md).
Workspace creates `neskit-apps` in the current directory. To choose another
trusted folder or change the launcher's port:

```bash
neskit workspace --root ./my-apps --port 8081 --open
```

![Workspace with two local projects](screens/launcher.png)

## Builder layouts { #layouts }

In **Templates**, select **Builder layouts** or visit `/layouts` in Workspace.
Search by name, component or theme, or filter by feature. **Open in Builder**
loads an editable preview. **Draft JSON** downloads the design for import in
another Workspace. Neither action creates a project. Use **Create project**
in Builder to save your copy.

![Nine editable layouts in Workspace](screens/layouts.png)

Try a two-page design:

* [Order insights](builder.md#linked-pages) — enter orders and review two
  charts on a second page. Find this example with the **Linked pages** filter.
* [Inventory desk](downloads/inventory.json) — count units by location and
  track purchases by supplier.
* [Client desk](downloads/client-desk.json) — group deals by stage and record
  minutes per client on the Activity page.
* [Budget planner](downloads/budget.json) — explore a synthetic cash flow
  report and enter planned expenses in a separate SQLite table.

By default, tables are separate. Recording a purchase does not change stock levels.
Preview rows are temporary. Run the generated app for persistent SQLite records.

## Build your own

Choose [Builder](builder.md) to arrange components and create a project with
both `app.py` and `draft.json`. Each project gets its own folder.

## Reopen and restore { #history }

1. Select **Edit project** on a Builder project. Change a heading and click
   **Save changes**. Restart the running app to load the new code.
2. **Autosave** is optional for the current tab. It records each applied
   layout change, including undo and redo. Preview input and uploaded rows
   are not part of the design.
3. Open **History** and choose a revision. The comparison shows how the
   generated Python differs from `app.py` on disk. **Restore in preview**
   turns autosave off. Review the design and save it as a new revision.

![Comparing the saved application and preview](screens/builder-history.png)

Design snapshots live in `.neskit-history` alongside `draft.json`. Opening
a legacy draft keeps the original as v1 and writes a migrated copy as v2.
If the Python differs from what the current generator would produce, or
another tab has saved a newer revision, choose **Save a copy** to keep both.
This creates a project from the preview; manual code remains in the original.
Use a single Workspace process per root. Reopening completes or rolls back
an interrupted save using the last revision and pending draft.

**Export ZIP** includes only the current design, regenerated `app.py` and
`.neskit.json` with an automatic port. Extract into a fresh subfolder of
`neskit-apps` and restart Workspace with the same SDK version. The archive
does not copy local history, runtime data, `.env` files or manual Python edits.

## Try a template

Select **Live preview** under **dashboard**, then choose **West**. The chart
updates and the total becomes 69. Expand **Python source** or select
**Download app.py** to get the standalone example.

![Dashboard preview with the West region selected](screens/live-preview.png)

Previews run inside Workspace without taking a project slot. **Use template**
creates a fresh copy of the bundled code. Preview inputs and uploaded data
are not copied. Use **Templates** to try another example.

## Start a project

1. Select **finance** under **Templates**, name it `budget` and click **Create project**.
2. Click **Start**, then **Open app**. Try the [sample ledger](finance.md).
3. Use **Logs** to see recent output. If a port is busy, open **Settings**
   while stopped and choose `0` for automatic allocation or a port from 1024 to 65535.
4. Click **Stop** before editing `budget/app.py`, then restart to load your changes.

Workspace reads project folders with `app.py` and a valid `.neskit.json`
at startup. It remembers the starter and port. It never starts apps automatically.
Use only trusted folders: apps run as your user with the launcher's environment.

The launcher shares up to four active apps across tabs. Closing the browser
leaves servers running. Ctrl+C in the launcher terminal stops the managed
servers. Recent output stays in memory and clears on the next start.

## Backup and restore { #backup }

To check an existing file without creating a project, use the installed CLI:

```bash
neskit check-backup orders.nkbackup
neskit check-backup orders.nkbackup --json
```

The same validator used by restore checks the checksum, designs and records.
JSON reports `revisions`, `records` and `port` (`0` means automatic).
Invalid or unreadable files return exit code `2` with a message on stderr.
Validation does not test disk space, port availability or app startup.

1. Save your changes in Builder. In Workspace, **Stop** the project and
   choose **Backup**. Keep the downloaded `.nkbackup` file private. It
   contains unencrypted records, including tables from earlier revisions.
2. In the same or another Workspace with the same SDK version, select
   **Restore backup**, enter a new project name and choose the file.
3. Select **Restore as new project**. Workspace checks the checksum, drafts
   and record types before creating a stopped project. It regenerates Python
   from the latest design. No project is overwritten or started automatically.
4. If the original uses a fixed port, choose another port or `0` in
   **Settings** before running both copies. Click **Start → Open app** and
   check the records. **Edit project → History** shows earlier designs.

The file includes saved designs, revision dates, port and SQLite records
with their IDs and revisions. It excludes environment files, uploaded
preview data, logs and other folder contents. Only restore trusted files:
the checksum detects damage but does not authenticate the sender.

Limits: 256 design revisions, 20,000 records, 8,000,000 bytes unpacked
and 512,000 bytes compressed. If you edited Python manually or exceed
these limits, copy the stopped project folder instead. To share the
design without records or history, use **Export ZIP** in Builder.

## Recover a Builder project

* **Write failed** with the form still open: keep the form open. If another
  program holds a SQLite write lock, finish its transaction before selecting
  **Save record** again. For a **Record changed** conflict, cancel the edit,
  select **Refresh records** and review the current row before editing again.
* **Failed** in Workspace: read **Logs** before restarting. Fix the reported
  issue, select **Start**, then use the new **Open app** link. The port can
  change. If a save was interrupted, look for the record before re-entering it.
* **Backup**: stop the app, close other writers and copy the whole project
  folder, including `app.sqlite3` and hidden files, to a separate location.
  **Export ZIP** and **History** preserve the design, not the database.
