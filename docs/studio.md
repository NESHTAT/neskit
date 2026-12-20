# Theme studio and controls

Select [App builder](builder.md) in Studio to arrange controls into an app
and export Python. Studio and Builder have separate drafts. To style a project
directly, use [Design theme](builder.md#theme-designer) in Builder.
To reuse a Studio palette, download its JSON and import it under
[My themes](builder.md#my-themes) in Workspace.

## Customize a component

Try the [slider](reference/slider.md), [button](reference/button.md),
[switch](reference/switch.md), [checkbox](reference/checkbox.md),
[text input](reference/text_input.md), [select](reference/select.md) or
[choice](reference/choice.md). Edit the Playground settings to change the
Python example and its download. Interacting with the preview only tries
the current configuration. **Reset defaults** restores the original example.

## Design a theme

From a checkout with the base SDK installed:

```bash
.venv/bin/neskit studio --open
```

Choose **Monochrome**, **Ink**, **Paper** or **Ocean**. Adjust the colors,
font, spacing, density, panel width and corner radius. Try **Review next**
inside the preview. Changing the theme keeps the current progress.

![Theme studio with the Ocean preset](screens/studio.png)

The preview fits inside the editor. Run the exported app to see its full
width. The contrast estimates compare white button text against the primary
color and body text against the panel. System mode reports the lower of the
two body ratios. A value below 4.5:1 is highlighted; this does not evaluate
every component or guarantee accessibility.

## Use the result

**Download Python** saves `theme.py`. In the download directory with the
environment activated, run `neskit run theme.py --open`. Stop the studio
first or give the preview a different port with `--port 8090`.
To reuse the theme, put `theme.py` next to your application's `app.py`:

```python
import neskit as nk
from theme import THEME

app = nk.App("Capacity", theme=THEME)

@app.page("/")
def home():
    nk.title("Capacity")
    seats = nk.slider("Seats", 0, 100, value=30, step=5)
    nk.progress("Allocated", seats)
    nk.button("Reset", seats.reset)

app.run()
```

**Download JSON** saves just the configuration. To restore it, paste the
file contents under **Import theme JSON** and choose **Apply JSON**.
Invalid input leaves the last preview intact. Export before closing the
tab: the draft is local to the page. A Python app can also read the JSON:

```python
from pathlib import Path
import neskit as nk

theme = nk.Theme.from_json(Path("theme.json").read_text(encoding="utf-8"))
```

## Try the new starters

```bash
neskit create budget -t estimate
neskit dev budget/app.py --open
```

Select **Plus**, set **Seats** to 6 and turn on annual billing. The sample
total changes to **$1,382.40 per year**. All calculations run in Python.

![Team budget with annual billing](screens/estimate.png)

Stop the server and run `neskit create launch -t checklist`, then
`neskit dev launch/app.py --open`. Mark a milestone, add project notes,
then select **Start over** to reset each control. See the
[starter gallery](gallery.md) for source and [controls reference](API_SPEC.md#reactive-controls)
for supported values.
