# Example applications

From an activated environment in the checkout, run one command at a time.

|Application|Command|Try it|
|---|---|---|
|Hello|`neskit run examples/hello.py`|Read the heading.|
|Counter|`neskit run examples/counter.py`|Open two windows and increment one.|
|Forms|`neskit run examples/forms.py`|Enter 21 seats, then 3.|
|Pages|`neskit run examples/pages.py`|Go to activity and back.|
|Sales|`neskit run examples/dashboard.py`|West changes 18 to 8.|
|CSV explorer|`neskit run examples/explorer.py`|Upload `examples/deliveries.csv`, choose North and Median, then Summarize.|
|Chat|`neskit run examples/chat.py`|Send a message and stop the local echo.|
|Task|`neskit run examples/task.py`|Cancel, restart and wait for Total: 210.|
|Custom theme|`neskit run examples/theme.py`|Inspect dark mode and custom primary color.|
|Workspace|`neskit run examples/workspace.py`|Review an item, open history in another tab, then reset.|
|Data exchange|`neskit run examples/imports.py`|Load `examples/deliveries.csv` and export JSON. For XLSX install `uv pip install -e '.[xlsx]'`.|

## Shared workspace

Search for `North`. Select **Minutes** in **Sort by**, then export JSON.
The table shows two entries per page but all three matches are downloaded.

![Filtered table in a multi-page workspace](screens/workspace.png)

## CSV explorer

![Delivery time median by weekday and paged input](screens/explorer.png)

## Chat

See [AI applications](ai.md) for the model playground, assistant decorator,
structured ticket classifier and tool approval demo.

![Local demo reply](screens/chat.png)

For an actual endpoint, install `uv pip install -e '.[ai]'` and set
`NESKIT_BASE_URL` (including `/v1`), `NESKIT_MODEL` and optionally
`NESKIT_API_KEY` in the server environment. Start `neskit run examples/model.py`.
Sending a message transmits it and the completed chat history to that endpoint.
No key belongs in application source, browser code or screenshots.

## Custom theme

![Dark reading list with user-selected color](screens/theme.png)
