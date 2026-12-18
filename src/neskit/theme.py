import json
import re
from dataclasses import asdict, dataclass
from importlib.resources import files
from typing import Literal

MOTION = files("neskit").joinpath("motion.css").read_text(encoding="utf-8")


@dataclass(frozen=True)
class Theme:
    mode: Literal["light", "dark", "system"] = "light"
    primary: str = "#24262b"
    radius: int = 20
    gap: int = 22
    font: Literal["system", "sans", "serif", "mono"] = "sans"
    density: Literal["compact", "regular", "spacious"] = "regular"
    width: int = 760
    background: str | None = None
    surface: str | None = None
    ink: str | None = None

    def __post_init__(self) -> None:
        if self.font not in {"system", "sans", "serif", "mono"} or self.density not in {
            "compact",
            "regular",
            "spacious",
        }:
            raise ValueError("Invalid font or density")
        if type(self.width) is not int or not 320 <= self.width <= 1600:
            raise ValueError("Width must be 320–1600")
        for color in (self.background, self.surface, self.ink):
            if color is not None and not re.fullmatch(r"#[a-fA-F0-9]{6}", color):
                raise ValueError("Colors must be #RRGGBB")
        if self.mode not in {"light", "dark", "system"} or not re.fullmatch(
            r"#[a-fA-F0-9]{6}", self.primary
        ):
            raise ValueError("Expected light, dark or system mode and #RRGGBB primary")
        if (
            type(self.radius) is not int
            or type(self.gap) is not int
            or not 0 <= self.radius <= 40
            or not 4 <= self.gap <= 48
        ):
            raise ValueError("Radius must be 0–40 and gap 4–48")

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)

    @classmethod
    def from_json(cls, data: str) -> "Theme":
        if not isinstance(data, str) or len(data) > 4096:
            raise ValueError("Expected up to 4096 characters of theme JSON")

        def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
            obj = dict(pairs)
            if len(obj) != len(pairs):
                raise ValueError("Duplicate theme property")
            return obj

        try:
            values = json.loads(data, object_pairs_hook=unique)
            return cls(**values)
        except (TypeError, RecursionError, ValueError) as exc:
            raise ValueError("Invalid theme JSON or tokens") from exc

    def _tokens(self) -> str:
        font = {
            "sans": "Inter,system-ui,sans-serif",
            "system": "system-ui,sans-serif",
            "serif": "Georgia,serif",
            "mono": "ui-monospace,monospace",
        }[self.font]
        padding = {"compact": 12, "regular": 20, "spacious": 28}[self.density]
        return f"--ok-radius:{self.radius}px;--ok-gap:{self.gap}px;--ok-width:{self.width}px;--ok-font:{font};--ok-pad:{padding}px;--ok-primary:{self.primary};"

    def _overrides(self) -> str:
        return "".join(
            f"--ok-{name}:{color};"
            for name, color in [
                ("bg", self.background),
                ("panel", self.surface),
                ("ink", self.ink),
            ]
            if color
        )

    def css(self) -> str:
        light = "--ok-bg:#f5f6f7;--ok-panel:white;--ok-border:#dedfe3;--ok-soft:#f4f5f7;--ok-ink:#202227;--ok-muted:#475569;"
        dark = "--ok-bg:#151619;--ok-panel:#202226;--ok-border:#3b3e45;--ok-soft:#303239;--ok-ink:#f6f7fa;--ok-muted:#cbd0d9;"
        return (
            f":root{{{self._tokens()}}}"
            f"body,.nk-preview{{{light}font-family:var(--ok-font)}}"
            f"body.body--dark,.nk-preview.nk-dark{{{dark}}}"
            f"@media(prefers-color-scheme:dark){{.nk-preview.nk-system{{{dark}}}}}"
            + """
            body,body.body--dark {background:var(--ok-bg); color:var(--ok-ink)}
            .nicegui-content {padding:clamp(16px,7vh,72px) 16px;align-items:center}
            .ok-panel {width:min(100%,var(--ok-width));padding:clamp(18px,5vw,46px);
                border:1px solid var(--ok-border);border-radius:var(--ok-radius);
                background:var(--ok-panel);box-shadow:0 12px 40px #18202b08;gap:var(--ok-gap)}
            .ok-panel .q-btn {border-radius:min(var(--ok-radius),10px);padding:10px 20px}
            .ok-panel .q-btn:before {box-shadow:none}
            :is(.ok-panel,.ok-side,.ok-card) :is(a,button,[role=tab]):focus-visible {
                box-shadow:0 0 0 2px var(--ok-panel),0 0 0 5px var(--ok-ink);
                outline:3px solid transparent;outline-offset:3px}
            .ok-panel [aria-current=page] {font-weight:700;text-decoration-thickness:2px}
            .ok-panel .q-btn-group {max-width:100%;flex-wrap:wrap}
            .ok-panel .q-table__container {max-width:100%}
            .ok-panel .q-uploader {min-width:0}
            :is(.body--dark,.nk-preview.nk-dark) .ok-chart svg text {fill:var(--ok-ink);stroke:none}
            :is(.body--dark,.nk-preview.nk-dark) .ok-chart svg path[fill="#434750"] {fill:#93a5cb}
            .ok-panel a,.ok-panel .q-btn--outline,.ok-panel .q-btn--flat {color:var(--ok-muted)!important}
            .ok-muted {color:var(--ok-muted)}
            .nk-report {container-type:inline-size;font-size:16px}
            .nk-section {font-size:21px;font-weight:600;line-height:1.35;overflow-wrap:anywhere;margin-bottom:-8px}
            .nk-kpi-label {font-size:15px;line-height:1.4;font-weight:500;letter-spacing:normal}
            .nk-kpi:last-child {outline:1px solid var(--ok-primary);outline-offset:-1px}
            .nk-filter-grid .q-field__label {color:var(--ok-muted)}
            .nk-filter-grid .q-field--float .q-field__label {font-size:18px}
            .nk-filter-grid .q-field__native {font-size:16px;font-variant-numeric:tabular-nums}
            .ok-panel .nk-sort.q-field {width:180px;max-width:100%;min-width:min(100%,150px)}
            .ok-panel .q-table--dense .q-table :is(td,th) {
                font-size:15px;line-height:1.45;padding:10px 12px;font-variant-numeric:tabular-nums}
            .ok-panel .q-table th {background:var(--ok-soft);font-weight:600}
            .nk-filter-grid,.nk-totals {display:grid;width:100%;gap:10px;grid-template-columns:repeat(auto-fit,minmax(min(100%,140px),1fr))}
            .nk-filter-grid .q-field {min-width:0}
            .nk-kpi {padding:14px;min-width:0;border-radius:min(12px,var(--ok-radius));overflow-wrap:anywhere;
                font-weight:600;font-size:clamp(21px,3.6cqw,26px);font-variant-numeric:tabular-nums;letter-spacing:-.015em}
            @container (max-width:605px) {.nk-filter-grid,.nk-totals {grid-template-columns:repeat(2,minmax(0,1fr))}}
            @container (max-width:340px) {.nk-filter-grid,.nk-totals {grid-template-columns:minmax(0,1fr)}}
            .ok-soft {background:var(--ok-soft)}
            .ok-stat {font-size:clamp(20px,3vw,28px);background:var(--ok-soft);border-radius:min(var(--ok-radius),12px);
                padding:var(--ok-pad);width:100%;font-variant-numeric:tabular-nums}
            .ok-flow {gap:var(--ok-gap)}
            .nk-block {box-sizing:border-box;max-width:100%;overflow-wrap:anywhere}
            .nk-block>:is(.q-field,.q-uploader,.q-btn,.q-table__container) {max-width:100%;min-width:0}
            .nk-block[style*="--nk-type"] {font-size:var(--nk-type)}
            .nk-block[style*="--nk-align"]>:is(.nicegui-label,.nk-section,.ok-stat,[role=heading],h1,h2,h3) {width:100%;text-align:var(--nk-align)!important}
            .nk-block[style*="--nk-align"]>.q-field .q-field__native {text-align:var(--nk-align)}
            .nk-block[style*="--nk-weight"]>:is(.nicegui-label,.nk-section,.ok-stat,[role=heading],h1,h2,h3,.q-btn,.q-badge,.q-checkbox,.q-toggle),
            .nk-block[style*="--nk-weight"]>.q-field .q-field__native {font-weight:var(--nk-weight)!important}
            .nk-block[style*="--nk-type"]>:is(.nicegui-label,.nk-section,.ok-stat,[role=heading]) {font-size:var(--nk-type)!important}
            .nk-block[style*="--nk-type"]>:is(.q-checkbox,.q-toggle,.q-badge),
            .nk-block[style*="--nk-type"]>.q-field .q-field__native {font-size:var(--nk-type)}
            .nk-block[style*="--ok-ink"]>.q-field .q-field__native {color:var(--ok-ink)}
            .ok-grid {display:grid;grid-template-columns:repeat(var(--ok-cols),minmax(0,1fr))}
            .ok-card.q-card {padding:var(--ok-pad);border-radius:var(--ok-radius);background:var(--ok-panel);
                border-color:var(--ok-border);color:var(--ok-ink);overflow-wrap:anywhere}
            .nk-responsive-card {container-type:inline-size;container-name:nk-card}
            @container nk-card (max-width:420px) {.nk-responsive-card>.ok-grid {grid-template-columns:minmax(0,1fr)}}
            .nk-block[style*="background-color"]>.ok-card.q-card {background:transparent}
            .nk-block[style*="border:"]>.ok-card.q-card {border:none}
            .nk-block[style*="border-radius"]>.ok-card.q-card {border-radius:inherit}
            .nk-block[style*="--nk-align"]>.ok-card>[role=heading] {text-align:var(--nk-align);width:100%}
            .nk-block[style*="--nk-weight"]>.ok-card>[role=heading] {font-weight:var(--nk-weight)}
            .nk-block[style*="--nk-type"]>.ok-card>[role=heading] {font-size:var(--nk-type)}
            .ok-side {padding:var(--ok-pad);background:var(--ok-panel);color:var(--ok-ink)}
            .ok-chat {max-height:52vh;overflow:auto;scrollbar-width:thin;padding-right:4px}
            .ok-reply {line-height:1.6;overflow-wrap:anywhere;min-width:0}
            .ok-reply p,.ok-reply pre {margin:0 0 .65rem}
            .ok-reply pre {border-radius:12px;padding:16px;overflow:auto;background:#20242b;color:#f2f4f8}
            .ok-reply pre :is(.k,.kd,.kn,.o) {color:#ebacff}
            .ok-reply pre :is(.s,.s1,.s2,.sd) {color:#ace5bd}
            .ok-reply pre :is(.nb,.nf,.mi,.mf) {color:#95d2ff}
            .ok-reply pre .c1 {color:#bbc3cf}
            .ok-reply :not(pre)>code {background:var(--ok-soft);padding:2px 4px;border-radius:4px}
            .ok-reply :is(h1,h2,h3,h4) {font-size:1.15rem;font-weight:600;line-height:1.4;margin:0 0 8px}
            .ok-reply :is(ul,ol) {padding-left:1.5rem;list-style:revert}
            .ok-reply table {display:block;overflow:auto;border-collapse:collapse}
            .ok-reply :is(th,td) {border:1px solid var(--ok-border);padding:5px 9px}
            .ok-panel .q-tab-panels,.ok-panel .q-tab-panel {min-width:0;max-width:100%}
            @media (max-width:700px){.ok-grid {grid-template-columns:minmax(0,1fr)}
                .nicegui-content {padding:12px}.ok-panel .q-btn {padding:8px 12px}}
            """
            + f"body,body.body--dark{{{self._overrides()}}}"
            + MOTION
        )
