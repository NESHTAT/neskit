"""Real requests only on Submit. Configure an endpoint that supports json_schema."""

import os
from typing import Literal

from pydantic import BaseModel, ConfigDict

import neskit as nk


class Ticket(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: Literal["billing", "technical", "other"]
    summary: str


model = nk.Model(
    provider="openai-compatible",
    name=os.environ["NESKIT_MODEL"],
    base_url=os.environ["NESKIT_BASE_URL"],
    api_key=os.getenv("NESKIT_API_KEY", ""),
)
app = nk.App("Neskit × НЕШТАТ  /  Structured output")


@app.page("/")
def home():
    nk.title("Ticket triage")
    nk.text(f"Submit a synthetic ticket to {model.model} at {model.base_url}")
    result = nk.State("Waiting for a ticket")

    async def classify(values):
        result.set("Classifying…")
        try:
            ticket = await model.structured(
                "Classify this ticket: " + values["body"], Ticket
            )
        except Exception:
            result.set("Could not obtain a valid ticket")
        else:
            result.set(f"{ticket.category} · {ticket.summary}")

    nk.form({"body": nk.Field("Ticket", max_length=1000)}, classify)
    nk.text(result)


app.run()
