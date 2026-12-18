"""Neskit: local, event-driven Python applications."""

from importlib.metadata import version as _version

from .chat import chat
from .controls import (
    badge,
    checkbox,
    date_input,
    expander,
    progress,
    select,
    slider,
    switch,
    text_input,
)
from .core import (
    App,
    State,
    bind_formula,
    bind_text,
    button,
    choice,
    derived,
    metric,
    text,
    title,
)
from .data import chart, csv_upload, data_upload, read_csv, table
from .formats import Records, export_data, read_json, read_xlsx, records
from .forms import Field, form
from .layout import card, column, grid, modal, row, sidebar, tabs
from .motion import animated_metric, pixel_banner
from .providers import Chunk, Completion, Demo, History, Model, Provider, Source, Usage
from .sessions import session_state
from .tasks import task
from .theme import Theme
from .tools import Audit, Planner, Tool, agent, tool
from .widgets import sales

__version__ = _version("neskit")

__all__ = [
    "App",
    "badge",
    "checkbox",
    "date_input",
    "expander",
    "progress",
    "select",
    "slider",
    "switch",
    "text_input",
    "Audit",
    "Planner",
    "Tool",
    "agent",
    "tool",
    "Chunk",
    "Completion",
    "History",
    "Model",
    "Source",
    "Usage",
    "Records",
    "records",
    "data_upload",
    "read_json",
    "read_xlsx",
    "export_data",
    "card",
    "column",
    "grid",
    "modal",
    "row",
    "sidebar",
    "tabs",
    "session_state",
    "Field",
    "form",
    "Theme",
    "choice",
    "derived",
    "chart",
    "csv_upload",
    "read_csv",
    "table",
    "task",
    "State",
    "button",
    "metric",
    "animated_metric",
    "pixel_banner",
    "text",
    "bind_text",
    "bind_formula",
    "title",
    "Demo",
    "Provider",
    "chat",
    "sales",
]
