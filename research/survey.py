"""Refresh public evidence. Keep upstream source out of the distribution."""

import concurrent.futures as cf
import hashlib
import pathlib
import subprocess
import urllib.request

targets = """streamlit/streamlit docs.streamlit.io/develop/concepts/architecture/architecture lib/streamlit/runtime/scriptrunner/script_runner.py lib/streamlit/runtime/app_session.py
gradio-app/gradio www.gradio.app/guides/queuing gradio/queueing.py gradio/state_holder.py
zauberzeug/nicegui nicegui.io/documentation/section_action_events nicegui/client.py nicegui/outbox.py
reflex-dev/reflex reflex.dev/docs/state/overview/ reflex/state.py reflex/app.py
Chainlit/chainlit docs.chainlit.io/concepts/chat-lifecycle backend/chainlit/socket.py backend/chainlit/session.py
plotly/dash dash.plotly.com/basic-callbacks dash/_callback.py dash/dash.py
holoviz/panel panel.holoviz.org/how_to/callbacks/async.html panel/io/server.py panel/io/state.py
AnswerDotAI/fasthtml docs.fastht.ml/ref/core.html fasthtml/core.py fasthtml/components.py
posit-dev/py-shiny shiny.posit.co/py/docs/reactive-foundations.html shiny/reactive/_reactives.py shiny/session/_session.py
widgetti/solara solara.dev/documentation/advanced/understanding/rules-of-hooks solara/toestand.py solara/server/kernel_context.py
flet-dev/flet docs.flet.dev/cookbook/async-apps/ sdk/python/packages/flet/src/flet/messaging/session.py sdk/python/packages/flet/src/flet/controls/page.py
Avaiga/taipy docs.taipy.io/en/latest/userman/gui/ taipy/gui/gui.py taipy/gui/state.py
google/mesop mesop-dev.github.io/mesop/guides/state/ mesop/runtime/runtime.py mesop/server/server.py
CopilotKit/CopilotKit docs.copilotkit.ai/ packages/react-core/src/hooks/use-copilot-action.ts packages/runtime/src/lib/runtime/copilot-runtime.ts
ag-ui-protocol/ag-ui docs.ag-ui.com/concepts/events sdks/python/ag_ui/core/events.py sdks/typescript/packages/core/src/events.ts
pydantic/pydantic-ai ai.pydantic.dev/agents/ pydantic_ai_slim/pydantic_ai/agent/__init__.py pydantic_ai_slim/pydantic_ai/_agent_graph.py
langchain-ai/langgraph docs.langchain.com/oss/python/langgraph/persistence libs/langgraph/langgraph/pregel/main.py libs/langgraph/langgraph/types.py
NousResearch/hermes-agent hermes-agent.nousresearch.com/docs/ run_agent.py tools/registry.py"""


def collect(line):
    repo, doc, *paths = line.split()
    root = pathlib.Path(".cache", repo.split("/")[-1])
    root.mkdir(parents=True, exist_ok=True)
    git = "https://github.com/" + repo
    head = subprocess.check_output(
        ["git", "ls-remote", git, "HEAD"], text=True
    ).split()[0]
    row = [repo, head]
    for name in ["docs", *paths, "LICENSE", "LICENSE.md", "LICENSE.txt"]:
        url = (
            "https://" + doc
            if name == "docs"
            else f"https://raw.githubusercontent.com/{repo}/{head}/{name}"
        )
        try:
            data = urllib.request.urlopen(url, timeout=18).read()
        except Exception as e:
            if not name.startswith("LICENSE"):
                print(repo, name, e, flush=True)
            continue
        (root / name.split("/")[-1]).write_bytes(data)
        row.append(url + " " + hashlib.sha256(data).hexdigest())
        if name.startswith("LICENSE"):
            break
    return "\n".join(row)


if __name__ == "__main__":
    with cf.ThreadPoolExecutor(6) as pool:
        pathlib.Path("research/sources.txt").write_text(
            "\n\n".join(pool.map(collect, targets.splitlines())) + "\n"
        )
