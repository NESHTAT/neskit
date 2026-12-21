"""Canvas interactions. All mutations go through Builder's draft history."""

from collections.abc import Callable
from dataclasses import replace
from uuid import uuid4

from nicegui import events, ui

from .block_style import EFFECTS, BlockStyle
from .builder import LIMIT, TOOLS, Block, Draft
from .i18n import t

CSS = """
.builder-preview {min-height:110px}
.builder-tools .q-btn {cursor:grab}
.builder-preview .nk-block {position:relative;min-height:26px;outline-offset:4px}
.builder-grid:not(.wide-preview) .nk-block:hover {outline:1px dashed #8297ed}
.builder-grid:not(.wide-preview) .nk-block.is-selected,
.builder-preview .nk-block:focus-visible {outline:2px solid #4163ec}
.builder-preview .nk-block.drop-before {box-shadow:0 -4px 0 #4163ec}
.builder-preview .nk-block.drop-after {box-shadow:0 4px 0 #4163ec}
.builder-preview.canvas-end {box-shadow:inset 0 -4px 0 #4163ec}
.canvas-grab,.canvas-resize,.canvas-height {position:absolute;z-index:2;display:none;background:#3458d9;border:1px solid white}
.canvas-grab {left:-11px;top:-11px;width:17px;height:24px;cursor:grab;border-radius:4px;
 background-image:radial-gradient(white 1px,transparent 1.2px);background-size:5px 5px}
.canvas-resize {right:-10px;top:50%;margin-top:-10px;width:11px;height:20px;cursor:ew-resize;
 border-radius:4px;touch-action:none}
.nk-block[style*="margin-left"]:not([style*="margin-right"])>.canvas-resize {left:-10px;right:auto}
.canvas-height {bottom:-10px;left:50%;margin-left:-12px;width:24px;height:12px;border-radius:4px;
 cursor:ns-resize;touch-action:none}
.builder-grid:not(.wide-preview) .nk-block:is(:hover,.is-selected,:focus-visible,.is-sizing)>:is(.canvas-grab,.canvas-resize,.canvas-height){display:block}
.nk-block.is-sizing::after {content:attr(data-size);position:absolute;bottom:6px;right:6px;z-index:4;
 background:#1745df;color:white;font:600 14px/1.4 system-ui;padding:3px 8px;border-radius:6px;pointer-events:none}
.nk-block.is-sizing[data-guide]::before {content:"";position:absolute;pointer-events:none;z-index:3;
 top:0;bottom:0;left:var(--guide-left);width:var(--guide-width);
 background:linear-gradient(to right,#4163ec55 1px,transparent 1px) 0 0/5% 100%,
 linear-gradient(to right,#4163ec99 1px,transparent 1px) 0 0/25% 100%;box-shadow:inset -1px 0 #4163ec99}
.nk-block.is-sizing[data-guide=height]::before {left:0;width:100%;
 background:linear-gradient(#4163ec55 1px,transparent 1px) 0 0/100% 8px;box-shadow:none}
.builder-inspect {border-top:1px solid #ddd;padding-top:14px}
.builder-inspect .q-field {min-width:0;width:100%}
.builder-inspect .inspect-grid {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;width:100%}
.builder-inspect .q-btn {padding:6px 9px}
.builder-inspect .size-presets {display:flex;flex-wrap:wrap;gap:4px;width:100%}
.builder-inspect .size-presets .q-btn {padding:4px 6px;flex:auto;min-height:32px}
.builder-inspect .size-presets .q-btn[aria-pressed=true] {background:#e8edff;color:#1745df!important}
.builder-inspect .q-field .q-btn {padding:0;min-width:26px;min-height:26px;font-size:12px}
.builder-line.is-selected {background:#e8edff;box-shadow:inset 3px 0 #4163ec}
.ok-panel .builder-list .builder-line .pick-block {padding:2px;min-width:24px}
.builder-line .pick-block[aria-pressed=true] {color:#1745df!important}
.builder-preview .nk-block.grouped>:is(.canvas-resize,.canvas-height) {visibility:hidden}
.builder-line.nested-line {padding-left:14px;border-left:2px solid #d6def5}
.builder-grid:not(.wide-preview) .nk-block.layer-hidden {display:none!important}
.builder-preview .nk-block.layer-locked>:is(.canvas-grab,.canvas-resize,.canvas-height) {visibility:hidden}
.builder-line.layer-locked .handle {visibility:hidden}
.builder-line.layer-hidden .edit-block {text-decoration:line-through}
.layer-row {display:grid;grid-template-columns:minmax(0,1fr) 34px 34px;align-items:center;width:100%}
.layer-row .q-field {min-width:0}
.ok-panel .layer-row .q-btn {padding:4px}
.layer-row .q-btn[aria-pressed=true] {color:#1745df!important;background:#e8edff}
.canvas-empty {width:100%;text-align:center;padding:18px 8px;border:1px dashed #8297ed;color:var(--ok-muted)}
.builder-preview .canvas-container.drop-inside {outline:2px solid #4163ec;background:#4163ec12}
.builder-preview .canvas-container:has(.nk-block:hover)>.canvas-grab,
.builder-preview .canvas-container:has(.nk-block:hover)>:is(.canvas-resize,.canvas-height) {visibility:hidden}
"""

RESIZE = """e => {
    if (e.button !== 0 || !e.isPrimary) return;
    e.preventDefault(); e.stopPropagation();
    const handle=e.currentTarget, box=handle.parentElement;
    const vertical=handle.classList.contains('canvas-height');
    const property=vertical?'minHeight':'width', original=box.style[property];
    const rect=box.getBoundingClientRect();
    const start=vertical?Math.round(rect.height):parseFloat(original);
    const direction=box.style.marginRight==='auto' ? 2 : box.style.marginLeft==='auto' ? -1 : 1;
    const scale=direction*start / rect.width;
    const snap=!!box.closest('.snap-grid');
    const span=rect.width*100/(parseFloat(box.style.width)||100);
    const anchor=direction===2 ? 0.5 : direction===-1 ? 1 : 0;
    const guides=active=>{
        if(!active){delete box.dataset.guide;return}
        box.dataset.guide=vertical?'height':'width';
        box.style.setProperty('--guide-width',span+'px');
        const left=(box.getBoundingClientRect().width-span)*anchor-box.clientLeft;
        box.style.setProperty('--guide-left',left+'px');
    };
    let value=start;
    handle.setPointerCapture(e.pointerId);
    box.classList.add('is-sizing');
    const showSize=()=>box.dataset.size=vertical?`${value} px`:`${value}%`;
    showSize();
    guides(snap && !e.altKey);
    handle.onpointermove = move => {
        if(move.pointerId!==e.pointerId)return;
        const active=snap && !move.altKey;
        const step=active?(vertical?8:5):1;
        const round=n=>Math.round(n/step)*step;
        value=vertical
          ? Math.max(0,Math.min(1200,round(start+move.clientY-e.clientY)))
          : Math.max(25,Math.min(100,round(start+(move.clientX-e.clientX)*scale)));
        box.style[property]=value+(vertical?'px':'%');
        guides(active);
        showSize();
    };
    const cancel=event=>{
        if(event.key!=='Escape')return;
        event.preventDefault();event.stopPropagation();
        finish(false);
    };
    const finish=commit=>{
        document.removeEventListener('keydown',cancel,true);
        window.removeEventListener('blur',abort);
        handle.onpointermove=handle.onpointerup=handle.onpointercancel=handle.onlostpointercapture=null;
        if(handle.hasPointerCapture(e.pointerId))handle.releasePointerCapture(e.pointerId);
        box.style[property]=original;
        box.classList.remove('is-sizing');
        delete box.dataset.size;
        delete box.dataset.guide;
        box.style.removeProperty('--guide-width');
        box.style.removeProperty('--guide-left');
        if(commit && value!==start)emit(value);
    };
    const abort=()=>finish(false);
    document.addEventListener('keydown',cancel,true);
    window.addEventListener('blur',abort);
    handle.onpointercancel=handle.onlostpointercapture=abort;
    handle.onpointerup=up=>{if(up.pointerId===e.pointerId)finish(true)};
}"""


class Canvas:
    def __init__(
        self,
        draft: Draft,
        update: Callable[[Draft], None],
        edit: Callable[[str, int | None, int | None, str], None],
        undo: Callable[[], None],
        redo: Callable[[], None],
    ):
        self.draft = draft
        self.update = update
        self.edit = edit
        self.undo = undo
        self.redo = redo
        self.selected = ""
        self.group: set[str] = set()
        self.locked: set[str] = set()
        self.hidden: set[str] = set()
        self.aliases: dict[str, str] = {}
        self.collapsed: set[str] = set()
        self.layer_rows: dict[str, ui.element] = {}
        self.layer_changed: Callable[[], None] = lambda: None
        self.query = ""
        self.layer_empty: ui.label | None = None
        self.clipboard: tuple[Draft, frozenset[str]] | None = None
        self.pickers: dict[str, ui.button] = {}
        self.device = "desktop"
        self.pending_style: BlockStyle | None = None
        self.pending_size: tuple[ui.input, ui.input] | None = None
        self.copied_style: BlockStyle | None = None
        self.frames: dict[str, ui.column] = {}
        ui.add_css(CSS)

    def reset(self, draft: Draft) -> bool:
        # Styles do not change the controls, their subscriptions or imported rows.
        old = self.draft
        self.draft = draft
        if (
            self.frames
            and old.columns == draft.columns
            and old.theme == draft.theme
            and len(old.blocks) == len(draft.blocks)
            and all(
                replace(a, style=b.style) == b
                for a, b in zip(old.blocks, draft.blocks, strict=True)
            )
        ):
            for block in draft.blocks:
                block.style.decorate(self.frames[block.uid], self.device)
            return True
        self.frames.clear()
        self.pickers.clear()
        self.layer_rows.clear()
        members = [b for b in draft.blocks if b.uid in self.group]
        if (
            self.selected not in self.group
            or len(members) != len(self.group)
            or len({b.container_uid for b in members}) != 1
        ):
            self.group.clear()
        if self.index() is None:
            self.selected = ""
        return False

    def set_device(self, mode: str) -> None:
        if self.device == mode:
            return
        self.device = mode
        for block in self.draft.blocks:
            block.style.decorate(self.frames[block.uid], mode)
        if self.selected:
            self.select(self.selected, self.pending_style)

    def index(self) -> int | None:
        return next(
            (i for i, b in enumerate(self.draft.blocks) if b.uid == self.selected), None
        )

    def attach(
        self,
        layout: ui.element,
        preview: ui.column,
        outline: ui.column,
        inspector: ui.column,
    ) -> None:
        self.inspector = inspector
        self.outline = outline
        self.preview = preview
        preview.props('tabindex="0" aria-label="Design canvas"')
        preview.on(
            "dragover",
            js_handler="""e=>{
          if (!e.dataTransfer.types.includes('application/x-neskit-canvas')) return;
          e.preventDefault();
          let box=e.target.closest('.nk-block');
          let after=false;
          // In a blank gap, use the closest edge of a sibling instead of appending.
          const grid=e.target.closest('.ok-grid');
          if(!box || (grid && grid.closest('.nk-block')===box)){
            let distance=Infinity;
            for(const item of (grid || e.currentTarget).querySelectorAll(':scope > .nk-block')){
              const r=item.getBoundingClientRect();
              const dx=Math.max(r.left-e.clientX,0,e.clientX-r.right);
              const dy=Math.max(r.top-e.clientY,0,e.clientY-r.bottom);
              const d=dx*dx+dy*dy;
              if(d>=distance)continue;
              distance=d;box=item;
              after=dx>dy?e.clientX>r.right:e.clientY>r.top+r.height/2;
            }
          }
          e.currentTarget.classList.toggle('canvas-end', !box);
          e.currentTarget.querySelectorAll('.drop-before,.drop-after,.drop-inside').forEach(el=>el.classList.remove('drop-before','drop-after','drop-inside'));
          if (box) {
            const r=box.getBoundingClientRect();
            const direct=box===e.target.closest('.nk-block');
            const inside=direct && box.classList.contains('canvas-container') && e.clientY>r.top+12 && e.clientY<r.bottom-12;
            if(direct)after=e.clientY>r.top+r.height/2;
            box.classList.add(inside?'drop-inside':after?'drop-after':'drop-before');
          }
        }""",
        )
        preview.on(
            "dragleave",
            js_handler="""e=>{
            if (!e.currentTarget.contains(e.relatedTarget)){
              e.currentTarget.classList.remove('canvas-end');
              e.currentTarget.querySelectorAll('.drop-before,.drop-after,.drop-inside').forEach(el=>el.classList.remove('drop-before','drop-after','drop-inside'));
            }
        }""",
        )
        preview.on(
            "drop",
            self.drop,
            js_handler="""e=>{
           const data=e.dataTransfer.getData('application/x-neskit-canvas');
           if(!data) return;
           e.preventDefault();
           e.currentTarget.classList.remove('canvas-end');
           const box=e.currentTarget.querySelector('.drop-before,.drop-after,.drop-inside') || e.target.closest('.nk-block');
           const after=box?.classList.contains('drop-after') || false;
           const inside=box?.classList.contains('drop-inside') || false;
           e.currentTarget.querySelectorAll('.drop-before,.drop-after,.drop-inside').forEach(el=>el.classList.remove('drop-before','drop-after','drop-inside'));
           emit([data,box?.dataset.uid || '',after,inside]);
        }""",
        )
        layout.on(
            "keydown",
            self.shortcut,
            js_handler="""e=>{
            if(e.repeat || e.altKey || e.target.closest('.wide-preview'))return;
            if(e.key==='Escape' && e.currentTarget.querySelector('.nk-block.grouped')){
                e.preventDefault();emit('clear');return;
            }
            if(!e.target.matches('.builder-preview,.nk-block'))return;
            const key=e.key.toLowerCase(), mod=e.metaKey||e.ctrlKey;
            if(mod && !e.shiftKey && !window.getSelection()?.toString()){
                if(e.code==='KeyC' && e.currentTarget.querySelector('.nk-block.grouped')){
                    e.preventDefault();emit('copy');return;
                }
                if(e.code==='KeyV' && e.currentTarget.querySelector('.paste-group')){
                    e.preventDefault();emit('paste');return;
                }
            }
            const action=mod ? (key==='z' ? (e.shiftKey?'redo':'undo') : key==='d'?'duplicate':'') :
              ({delete:'remove',backspace:'remove',escape:'clear',enter:'edit'})[key];
            if(action){e.preventDefault();emit(action)}
        }""",
        )

    def shortcut(self, event: events.GenericEventArguments) -> None:
        action = event.args
        i = self.index()
        if action == "undo":
            self.undo()
        elif action == "redo":
            self.redo()
        elif action == "clear":
            self.select("")
        elif action == "paste":
            self.paste_group()
        elif self.group:
            if action == "copy":
                self.copy_group()
            elif action == "duplicate":
                self.paste_group(duplicate=True)
            else:
                return
        elif i is not None:
            if action == "duplicate":
                self.duplicate(i)
            elif action == "remove":
                self.remove(i)
            elif action == "edit":
                self.edit(self.draft.blocks[i].kind, i, None, "")
        else:
            return
        self.preview.run_method("focus")

    def insert(self, block: Block, at: int) -> None:
        blocks = self.draft.blocks
        if len(blocks) >= LIMIT:
            ui.notify(f"Use up to {LIMIT} components", type="warning")
            return
        appended = replace(self.draft, blocks=(*blocks, block))
        self.selected = block.uid
        self.update(appended.reorder(len(blocks), at))

    def duplicate(self, i: int) -> None:
        children = self.draft.children(self.draft.blocks[i].uid)
        if children:
            count = len(self.draft.blocks)
            if count + 1 + len(children) > LIMIT:
                ui.notify(t("Too many blocks", "Слишком много блоков"), type="warning")
                return
            copies = self.draft.copies([i, *children], count)
            self.selected = copies[0].uid
            self.update(
                replace(self.draft, blocks=(*self.draft.blocks, *copies)).reorder(
                    count, i + 1
                )
            )
            return
        self.insert(replace(self.draft.blocks[i], uid=uuid4().hex), i + 1)

    def remove(self, i: int) -> None:
        dependent = next(
            (
                b
                for b in self.draft.blocks
                if (b.binding or b.kind in ("action", "form"))
                and b.source == i + 1
                or b.condition_uid == self.draft.blocks[i].uid
                or self.draft.blocks[i].uid in b.guard_refs
                or b.change_uid == self.draft.blocks[i].uid
                or self.draft.blocks[i].uid in b.text_refs
                or any(
                    step.target == self.draft.blocks[i].uid
                    for step in (*b.steps, *b.else_steps)
                )
            ),
            None,
        )
        if dependent:
            ui.notify(
                t(
                    f"Rebind or remove “{dependent.label}” before deleting this block.",
                    f"Сначала измените связь или удалите блок «{dependent.label}».",
                ),
                type="warning",
            )
            return
        self.update(self.draft.reorder(i, None))

    def protected(self, block: Block) -> bool:
        return block.uid in self.locked or block.container_uid in self.locked

    def changes_locked(self, new: Draft) -> bool:
        if not self.locked:
            return False
        old = self.draft
        current = {b.uid: b for b in new.blocks}
        shared = set(current).intersection(b.uid for b in old.blocks)

        def before(draft: Draft, block: Block) -> set[str]:
            result = set()
            for other in draft.blocks:
                if other.uid == block.uid:
                    break
                if other.uid in shared and other.container_uid == block.container_uid:
                    result.add(other.uid)
            return result

        for b in old.blocks:
            if not self.protected(b):
                continue
            other = current.get(b.uid)
            if other is None or replace(b, source=other.source) != other:
                return True
            if (old.blocks[b.source - 1].uid if b.source else "") != (
                new.blocks[other.source - 1].uid if other.source else ""
            ):
                return True
            if before(old, b) != before(new, b):
                return True
        return any(
            [old.blocks[j].uid for j in old.children(uid)]
            != [new.blocks[j].uid for j in new.children(uid)]
            for uid in self.locked
        )

    def layer_settings(self) -> dict[str, dict]:
        data = {}
        for block in self.draft.blocks:
            uid = block.uid
            entry: dict[str, str | bool] = {}
            if self.aliases.get(uid):
                entry["name"] = self.aliases[uid]
            for key, flags in (
                ("locked", self.locked),
                ("hidden", self.hidden),
                ("collapsed", self.collapsed),
            ):
                if uid in flags:
                    entry[key] = True
            if entry:
                data[uid] = entry
        return data

    def load_layers(self, data: dict[str, dict]) -> None:
        self.aliases = {
            uid: entry["name"] for uid, entry in data.items() if entry.get("name")
        }
        self.locked = {uid for uid, entry in data.items() if entry.get("locked")}
        self.hidden = {uid for uid, entry in data.items() if entry.get("hidden")}
        self.collapsed = {uid for uid, entry in data.items() if entry.get("collapsed")}

    def filter_layers(self, query: str) -> None:
        self.query = query.strip().casefold()
        matches = {
            b.uid
            for b in self.draft.blocks
            if self.query
            in (
                self.aliases.get(b.uid, "") + " " + b.label + " " + t(TOOLS[b.kind][0])
            ).casefold()
        }
        parents = {b.container_uid for b in self.draft.blocks if b.uid in matches}
        if self.layer_empty is not None:
            self.layer_empty.set_visibility(bool(self.query) and not matches)
        for b in self.draft.blocks:
            visible = (
                (b.uid in matches or b.uid in parents)
                if self.query
                else b.container_uid not in self.collapsed
            )
            self.layer_rows[b.uid].set_visibility(visible)

    def layer_row(self, block: Block, number: int, button: ui.button) -> None:
        uid = block.uid

        def rename(e: events.ValueChangeEventArguments) -> None:
            name = e.value.strip()[:64]
            self.aliases[uid] = name
            button.set_text(name or block.label)
            self.layer_changed()

        def toggle(flags: set[str], control: ui.button) -> None:
            flags.symmetric_difference_update({uid})
            control.props(f'aria-pressed="{str(uid in flags).lower()}"')
            if flags is self.collapsed:
                control.props(
                    "icon=unfold_more" if uid in flags else "icon=unfold_less"
                )
                self.filter_layers(self.query)
            else:
                self.sync_layers()
            self.layer_changed()
            if flags is self.locked:
                self.select(self.selected, self.pending_style)

        def switch(flags: set[str], icon: str, label: str) -> None:
            control: ui.button = (
                ui.button(icon=icon, on_click=lambda: toggle(flags, control))
                .props(
                    f'flat dense aria-label="{label} {number}" aria-pressed="{str(uid in flags).lower()}"'
                )
                .tooltip(label)
            )

        with ui.element("div").classes("layer-row") as layer:
            self.layer_rows[uid] = layer
            if block.container_uid:
                layer.classes("pl-3")
            if block.kind == "container":
                layer.style("grid-template-columns:30px minmax(0,1fr) 34px 34px")
                switch(
                    self.collapsed,
                    "unfold_more" if uid in self.collapsed else "unfold_less",
                    t("Collapse group", "Свернуть группу"),
                )
            ui.input(
                t(f"Layer name {number}", f"Имя слоя {number}"),
                value=self.aliases.get(uid, ""),
                placeholder=block.label,
                on_change=rename,
            ).props("outlined dense stack-label maxlength=64")
            switch(self.hidden, "visibility_off", t("Hide layer", "Скрыть слой"))
            switch(self.locked, "lock", t("Lock layer", "Заблокировать слой"))

    def sync_layers(self) -> None:
        blocks = {b.uid: b for b in self.draft.blocks}
        for row in self.outline:
            uid = row.props["data-block"]
            block = blocks[uid]
            for element in (row, self.frames[uid]):
                element.classes(
                    remove="layer-locked layer-hidden",
                    add=" ".join(
                        name
                        for name, active in (
                            ("layer-locked", self.protected(block)),
                            (
                                "layer-hidden",
                                uid in self.hidden
                                or block.container_uid in self.hidden,
                            ),
                        )
                        if active
                    ),
                )

    def selection_button(self, uid: str, number: int) -> None:
        label = t(f"Select block {number}", f"Выделить блок {number}")
        self.pickers[uid] = (
            ui.button(icon="check_box_outline_blank", on_click=lambda: self.toggle(uid))
            .props(f'flat dense size=sm aria-label="{label}"')
            .classes("pick-block")
            .tooltip(label)
        )

    def toggle(self, uid: str) -> None:
        if uid not in self.frames:
            return
        chosen = self.group.copy() or ({self.selected} if self.selected else set())
        chosen.symmetric_difference_update({uid})
        members = [b for b in self.draft.blocks if b.uid in chosen]
        if len({b.container_uid for b in members}) > 1:
            ui.notify(
                t(
                    "Select blocks in the same container.",
                    "Выберите блоки в одном контейнере или на одном уровне страницы.",
                ),
                type="warning",
            )
            return
        self.group = chosen if len(chosen) > 1 else set()
        self.select(members[0].uid if members else "")

    def move_group(self, at: int, parent: str, target: str = "") -> None:
        i = self.index()
        if i is None or not self.group or target in self.group:
            return
        if parent != self.draft.blocks[i].container_uid:
            ui.notify(
                t(
                    "Move the selection within its container.",
                    "Перемещайте выделение внутри текущего контейнера.",
                ),
                type="warning",
            )
            return
        self.update(self.draft.move_group(self.group, at))

    def copy_group(self) -> None:
        self.clipboard = self.draft, frozenset(self.group)
        self.select(self.selected)
        ui.notify(t("Selection copied", "Выделение скопировано"))

    def paste_group(self, *, duplicate: bool = False) -> None:
        clip = (self.draft, frozenset(self.group)) if duplicate else self.clipboard
        if not clip:
            return
        original, selected = clip
        parent = next(b.container_uid for b in original.blocks if b.uid in selected)
        i = self.index()
        if i is not None and self.draft.blocks[i].container_uid != parent:
            ui.notify(
                t(
                    "Select a block on the original level.",
                    "Выберите блок на исходном уровне.",
                ),
                type="warning",
            )
            return
        anchors = self.group or {self.selected}
        at = max(
            (i + 1 for i, b in enumerate(self.draft.blocks) if b.uid in anchors),
            default=len(self.draft.blocks),
        )
        try:
            new, ids = self.draft.paste_group(original, selected, at)
            self.update(new)
        except ValueError as exc:
            ui.notify(t(str(exc)), type="warning")
            return
        if ids[0] in self.frames:
            self.group = set(ids)
            self.select(ids[0])

    def wrap_group(self) -> None:
        try:
            new = self.draft.wrap_group(self.group, t("Group", "Группа"))
        except ValueError as exc:
            ui.notify(t(str(exc)), type="warning")
            return
        card = next(b.container_uid for b in new.blocks if b.uid == self.selected)
        self.update(new)
        if card in self.frames:
            self.select(card)

    def ungroup(self, i: int) -> None:
        card = self.draft.blocks[i].uid
        children = [self.draft.blocks[j].uid for j in self.draft.children(card)]
        if not children:
            return
        self.remove(i)
        if card not in self.frames:
            self.group = set(children) if len(children) > 1 else set()
            self.select(children[0])

    def group_properties(self, i: int) -> None:
        parent = self.draft.blocks[i].container_uid
        siblings = self.draft.children(parent)
        indices = [j for j in siblings if self.draft.blocks[j].uid in self.group]
        ui.label(t(f"Selected: {len(indices)}", f"Выбрано: {len(indices)}")).props(
            'role="status"'
        )
        if not parent and all(
            self.draft.blocks[j].kind != "container" for j in indices
        ):
            ui.button(
                t("Group in container", "Объединить в контейнер"),
                on_click=self.wrap_group,
            ).props("outline no-caps")
        with ui.row().classes("gap-1"):
            ui.button(
                t("Copy selection", "Копировать выделение"), on_click=self.copy_group
            ).props("flat no-caps")
            ui.button(
                t("Duplicate selection", "Дублировать выделение"),
                on_click=lambda: self.paste_group(duplicate=True),
            ).props("flat no-caps")

        def arrange(*, position: str | None = None, percent: int | None = None) -> None:
            blocks = list(self.draft.blocks)
            for j in indices:
                style = blocks[j].style
                width, current = style.layout(self.device)
                blocks[j] = replace(
                    blocks[j],
                    style=style.resized(
                        self.device, percent or width, position or current
                    ),
                )
            self.update(replace(self.draft, blocks=tuple(blocks)))

        ui.label(t("Selection width", "Ширина выделенных блоков")).classes(
            "ok-muted text-sm"
        )
        with ui.element("div").classes("size-presets"):
            for percent in (25, 33, 50, 75, 100):
                ui.button(
                    f"{percent}%", on_click=lambda p=percent: arrange(percent=p)
                ).props("flat dense no-caps")
        with ui.row().classes("gap-1"):
            for pos, label in (
                ("left", t("Align left", "Слева")),
                ("center", t("Center blocks", "По центру")),
                ("right", t("Align right", "Справа")),
            ):
                ui.button(label, on_click=lambda p=pos: arrange(position=p)).props(
                    "outline no-caps"
                )
        before = [j for j in siblings if j < indices[0]]
        after = [j for j in siblings if j > indices[-1]]
        with ui.row().classes("gap-1"):
            ui.button(
                t("Move selection up", "Выше"),
                on_click=lambda: self.move_group(before[-1], parent),
            ).props("flat no-caps").set_enabled(bool(before))
            ui.button(
                t("Move selection down", "Ниже"),
                on_click=lambda: self.move_group(after[0] + 1, parent),
            ).props("flat no-caps").set_enabled(bool(after))
        ui.button(
            t("Deselect all", "Снять выделение"), on_click=lambda: self.select("")
        ).props("flat no-caps")

    def drop(self, event: events.GenericEventArguments) -> None:
        args = event.args
        if (
            not isinstance(args, list)
            or len(args) != 4
            or not all(isinstance(s, str) for s in args[:2])
            or type(args[2]) is not bool
            or type(args[3]) is not bool
        ):
            return
        data, target, after, inside = args
        ids = [b.uid for b in self.draft.blocks]
        if target and target not in ids:
            return
        at = ids.index(target) + int(after) if target else len(ids)
        mode, _, value = data.partition(":")
        parent = ""
        if target:
            dest = self.draft.blocks[ids.index(target)]
            parent = dest.container_uid
            if inside and dest.kind == "container":
                parent = dest.uid
                at = len(ids)
        if mode == "move" and value in self.group:
            self.move_group(at, parent, target)
            return
        if parent and (
            value == "container"
            if mode == "tool"
            else value in ids
            and self.draft.blocks[ids.index(value)].kind == "container"
        ):
            ui.notify(
                t(
                    "Containers stay on the page.",
                    "Контейнеры размещаются только на странице.",
                ),
                type="warning",
            )
            return
        if mode == "tool" and value in TOOLS:
            if value in ("action", "formula"):
                self.edit(value, None, at, parent)
                return
            _, label, setting, _ = TOOLS[value]
            self.insert(Block(value, t(label), setting, container_uid=parent), at)
        elif mode == "move" and value in ids:
            start = ids.index(value)
            destination = at - (start < at)
            if (
                destination == start
                and self.draft.blocks[start].container_uid == parent
            ):
                self.select(value)
            else:
                try:
                    moved = self.draft.place(start, parent).reorder(start, destination)
                except ValueError as exc:
                    ui.notify(t(str(exc)), type="warning")
                    return
                self.selected = value
                self.update(moved)

    def decorate(self, i: int, frame: ui.column) -> None:
        block = self.draft.blocks[i]
        uid = block.uid
        self.frames[uid] = frame
        block.style.decorate(frame, self.device)
        frame.props(f'tabindex="0" data-uid="{uid}"')
        frame.on(
            "mousedown",
            lambda: self.toggle(uid),
            js_handler="""e=>{
          if(!e.shiftKey || e.button!==0 || e.target.closest('.nk-block')!==e.currentTarget ||
             e.target.closest('.wide-preview,button,a,input,textarea,select,[role=slider],.q-field,.canvas-grab'))return;
          e.preventDefault();e.stopPropagation();emit()
        }""",
        )
        frame.on(
            "focus",
            lambda: (
                self.select(uid)
                if self.selected != uid and uid not in self.group
                else None
            ),
            js_handler="e=>{if(!e.target.closest('.wide-preview'))emit()}",
        )
        ui.element("div").classes("canvas-grab").props(
            f'draggable="true" title="{t("Drag block", "Переместить блок")}"'
        ).on(
            "dragstart",
            js_handler=f"""e=>{{
            e.dataTransfer.effectAllowed='move';
            e.dataTransfer.setData('application/x-neskit-canvas','move:{uid}');
            e.dataTransfer.setData('application/x-neskit-block','{i}');
        }}""",
        )

        def handle(css: str, title: str, vertical: bool) -> None:
            def resize(event: events.GenericEventArguments) -> None:
                value = event.args
                if type(value) is not int or self.frames.get(uid) is not frame:
                    return
                style = self.draft.blocks[i].style
                if vertical and 0 <= value <= 1200:
                    changed = replace(style, min_height=value)
                elif not vertical and 25 <= value <= 100:
                    changed = style.resized(
                        self.device, value, style.layout(self.device)[1]
                    )
                else:
                    return
                # Keep a pending inspector edit in preview until Apply or Discard.
                if self.selected == uid and self.pending_size is not None:
                    width, height = self.pending_size
                    (height if vertical else width).set_value(str(value))
                    return
                self.selected = uid
                self.apply(i, changed)

            ui.element("div").classes(css).props(f'title="{title}"').on(
                "pointerdown", resize, js_handler=RESIZE
            )

        handle("canvas-resize", t("Resize width", "Изменить ширину"), False)
        handle(
            "canvas-height",
            t("Resize minimum height", "Изменить минимальную высоту"),
            True,
        )
        with ui.context_menu():
            ui.menu_item(t("Properties"), lambda: self.select(uid))
            ui.menu_item(t("Edit block"), lambda: self.edit(block.kind, i, None, ""))
            ui.menu_item(t("Duplicate"), lambda: self.duplicate(i))
            ui.menu_item(t("Delete block", "Удалить блок"), lambda: self.remove(i))

    def apply(self, i: int, style: BlockStyle) -> None:
        blocks = list(self.draft.blocks)
        blocks[i] = replace(blocks[i], style=style)
        self.update(replace(self.draft, blocks=tuple(blocks)))

    def select(self, uid: str, pending: BlockStyle | None = None) -> None:
        if uid and uid not in self.frames:
            return
        previous = self.index()
        if previous is not None and self.selected in self.frames:
            self.draft.blocks[previous].style.decorate(
                self.frames[self.selected], self.device
            )
        self.selected = uid
        if uid not in self.group:
            self.group.clear()
        chosen = self.group or {uid}
        self.pending_size = None
        self.pending_style = pending
        for key, frame in self.frames.items():
            frame.classes(
                remove="is-selected grouped",
                add=("is-selected grouped" if self.group else "is-selected")
                if key in chosen
                else None,
            )
        for key, picker in self.pickers.items():
            active = key in chosen
            picker.props(
                f"aria-pressed={str(active).lower()} icon={'check_box' if active else 'check_box_outline_blank'}"
            )
        i = self.index()
        for row in self.outline:
            row.classes(
                remove="is-selected",
                add="is-selected" if row.props.get("data-block") in chosen else None,
            )
        self.inspector.clear()
        with self.inspector:
            ui.label(t("Properties")).classes("builder-caption")
            if self.clipboard:
                ui.button(
                    t("Paste blocks", "Вставить блоки"), on_click=self.paste_group
                ).props("outline no-caps").classes("paste-group")
            if i is None:
                ui.label(
                    t(
                        "Select a block on the canvas or drag a component onto it.",
                        "Выберите блок на холсте или перетащите на него компонент.",
                    )
                ).classes("ok-muted text-sm")
                return
            if any(self.protected(b) for b in self.draft.blocks if b.uid in chosen):
                ui.label(
                    t(
                        "Unlock the layer in Layers to edit it.",
                        "Для редактирования снимите блокировку в «Слоях».",
                    )
                ).classes("ok-muted text-sm")
                return
            if self.group:
                self.group_properties(i)
                return
            block = self.draft.blocks[i]
            style = pending or block.style
            current_width, current_position = style.layout(self.device)
            ui.label(block.label).classes("text-sm").style(
                "overflow-wrap:anywhere;max-width:100%"
            )
            card_controls = []
            if block.container_uid:
                parent = next(
                    b for b in self.draft.blocks if b.uid == block.container_uid
                )
                ui.label(t("Container", "Контейнер") + ": " + parent.label).classes(
                    "ok-muted text-sm"
                ).style("overflow-wrap:anywhere;max-width:100%")
                ui.button(
                    t("Move to page", "Вынести на страницу"),
                    on_click=lambda: self.update(self.draft.place(i, "")),
                ).props("outline no-caps")
            elif block.kind == "container":
                ui.label(
                    t("Inner columns", "Колонки внутри") + f": {block.value}"
                ).classes("ok-muted text-sm")
                with ui.element("div").classes("inspect-grid"):

                    def spacing(label: str, value: int) -> ui.input:
                        return ui.input(
                            label,
                            value=str(value) if value >= 0 else "",
                            placeholder=t("Theme default", "По теме"),
                        ).props("outlined dense inputmode=numeric maxlength=2")

                    gap = spacing(t("Grid gap (px)", "Интервал (px)"), style.card_gap)
                    inset = spacing(
                        t("Card padding (px)", "От рамки (px)"), style.card_padding
                    )
                    choices = {0: t("Auto", "Авто"), 1: "1", 2: "2", 3: "3"}
                    tablet = ui.select(
                        choices,
                        label=t("Tablet columns", "Колонки: планшет"),
                        value=style.tablet_columns,
                    ).props("outlined dense")
                    phone = ui.select(
                        choices,
                        label=t("Phone columns", "Колонки: телефон"),
                        value=style.phone_columns,
                    ).props("outlined dense")
                    card_controls = [gap, inset, tablet, phone]
                ui.button(
                    t("Edit container", "Настроить контейнер"),
                    on_click=lambda: self.edit(block.kind, i, None, ""),
                ).props("outline no-caps")
                if self.draft.children(uid):
                    ui.button(
                        t("Ungroup", "Разгруппировать"),
                        on_click=lambda: self.ungroup(i),
                    ).props("outline no-caps")
            if self.device != "desktop":
                device_name = (
                    t("Phone", "Телефон")
                    if self.device == "phone"
                    else t("Tablet", "Планшет")
                )
                ui.label(
                    device_name + t(" · width and position", " · ширина и положение")
                ).classes("ok-muted text-sm")

                def inherit() -> None:
                    base = self.pending_style or block.style
                    if self.device == "phone":
                        base = replace(base, phone_width=0, phone_position="")
                    else:
                        base = replace(base, tablet_width=0, tablet_position="")
                    self.select(uid, base)

                ui.button(
                    t("Use desktop layout", "Как на компьютере"), on_click=inherit
                ).props("flat dense no-caps")
            with ui.element("div").classes("inspect-grid"):
                width = ui.input(
                    t("Width (%)", "Ширина (%)"), value=str(current_width)
                ).props("outlined dense inputmode=numeric maxlength=3")
                height = ui.input(
                    t("Min height (px)", "Мин. высота (px)"),
                    value=str(style.min_height) if style.min_height else "",
                    placeholder=t("Auto", "Авто"),
                ).props("outlined dense inputmode=numeric maxlength=4")
            with (
                ui.element("div")
                .classes("size-presets")
                .props(
                    f'role="group" aria-label="{t("Quick sizing", "Быстрые размеры")}"'
                )
            ):
                presets = {}
                for percent in (25, 33, 50, 75, 100):
                    presets[percent] = ui.button(
                        f"{percent}%",
                        on_click=lambda p=percent: width.set_value(str(p)),
                    ).props("flat dense no-caps")
                auto_height = ui.button(
                    t("Auto height", "Автовысота"),
                    on_click=lambda: height.set_value(""),
                ).props("flat dense no-caps")

            def mark_sizes() -> None:
                for percent, button in presets.items():
                    button.props(
                        f"aria-pressed={str(width.value == str(percent)).lower()}"
                    )
                auto_height.props(
                    f"aria-pressed={str(height.value in ('', '0')).lower()}"
                )

            mark_sizes()
            with ui.element("div").classes("inspect-grid"):
                padding = ui.input(
                    t("Padding (px)", "Отступ (px)"), value=str(style.padding)
                ).props("outlined dense inputmode=numeric maxlength=2")
                ink = ui.color_input(
                    t("Text color", "Цвет текста"),
                    value=style.color,
                    placeholder="#202227",
                    preview=True,
                ).props("outlined dense maxlength=7")
                fill = ui.color_input(
                    t("Background", "Фон"),
                    value=style.background,
                    placeholder="#FFFFFF",
                    preview=True,
                ).props("outlined dense maxlength=7")
                ink.button.props(
                    f'aria-label="{t("Pick text color", "Выбрать цвет текста")}"'
                )
                fill.button.props(
                    f'aria-label="{t("Pick background", "Выбрать цвет фона")}"'
                )
                border = ui.color_input(
                    t("Border", "Рамка"),
                    value=style.border,
                    placeholder="#CCCCCC",
                    preview=True,
                ).props("outlined dense maxlength=7")
                border.button.props(
                    f'aria-label="{t("Pick border color", "Выбрать цвет рамки")}"'
                )
                radius = ui.input(
                    t("Radius (px)", "Радиус (px)"),
                    value=str(style.radius) if style.radius >= 0 else "",
                    placeholder=t("Theme default", "По теме"),
                ).props("outlined dense inputmode=numeric maxlength=2")
                directions = {
                    "left": t("Left", "Слева"),
                    "center": t("Center", "По центру"),
                    "right": t("Right", "Справа"),
                }
                position = ui.select(
                    directions,
                    label=t("Block position", "Положение блока"),
                    value=current_position,
                ).props("outlined dense")
                align = ui.select(
                    directions,
                    label=t("Text alignment", "Выравнивание текста"),
                    value=style.align,
                ).props("outlined dense")
                size = ui.input(
                    t("Text size (px)", "Размер текста (px)"),
                    value=str(style.size) if style.size else "",
                    placeholder=t("Theme default", "По теме"),
                ).props("outlined dense inputmode=numeric maxlength=2")
                weight = ui.select(
                    {
                        0: t("Theme default", "По теме"),
                        300: t("Light", "Тонкий"),
                        400: t("Regular", "Обычный"),
                        500: t("Medium", "Средний"),
                        600: t("Semibold", "Полужирный"),
                        700: t("Bold", "Жирный"),
                    },
                    label=t("Font weight", "Насыщенность"),
                    value=style.weight,
                ).props("outlined dense")
            with ui.element("div").classes("inspect-grid"):
                effect = ui.select(
                    {k: t(v) for k, v in EFFECTS.items()},
                    label=t("Entrance", "Анимация"),
                    value=style.motion,
                ).props("outlined dense")
                duration = ui.input(
                    t("Time (ms)", "Время (мс)"), value=str(style.duration)
                ).props("outlined dense inputmode=numeric maxlength=4")
                duration.bind_enabled_from(
                    effect, "value", lambda value: value != "none"
                )
            error = ui.label().classes("text-negative text-sm").props('role="alert"')

            status = ui.label().classes("ok-muted text-sm").props('role="status"')

            def preview_style(*, commit: bool = False, copy: bool = False) -> None:
                if (
                    error.is_deleted
                    or self.index() != i
                    or self.draft.blocks[i] != block
                ):
                    return
                mark_sizes()
                try:
                    values = [
                        width.value,
                        padding.value,
                        size.value or "0",
                        radius.value or "0",
                        height.value or "0",
                    ]
                    if not all(v.isdecimal() for v in values):
                        raise ValueError("Use whole numbers for sizes")
                    timing = duration.value if effect.value != "none" else "320"
                    if not timing.isdecimal():
                        raise ValueError("Use a duration of 100–1500 ms")
                    setting = replace(
                        style,
                        padding=int(values[1]),
                        size=int(values[2]),
                        color=ink.value.strip(),
                        background=fill.value.strip(),
                        motion=effect.value,
                        duration=int(timing),
                        align=align.value,
                        weight=weight.value,
                        radius=int(values[3]) if radius.value else -1,
                        border=border.value.strip(),
                        min_height=int(values[4]),
                    )
                    if (int(values[0]), position.value) != (
                        current_width,
                        current_position,
                    ):
                        setting = setting.resized(
                            self.device, int(values[0]), position.value
                        )
                    if card_controls:
                        if any(
                            v and (not v.isdecimal() or int(v) > 48)
                            for v in (gap.value, inset.value)
                        ):
                            raise ValueError("Use a whole number between 0 and 48")
                        setting = replace(
                            setting,
                            card_gap=int(gap.value or "-1"),
                            card_padding=int(inset.value or "-1"),
                            tablet_columns=tablet.value,
                            phone_columns=phone.value,
                        )
                except ValueError as exc:
                    self.pending_size = (width, height)
                    error.set_text(t(str(exc)) if commit or copy else "")
                    status.set_text(
                        t("Check the style values.", "Проверьте параметры стиля.")
                    )
                    return
                error.set_text("")
                self.pending_style = setting if setting != block.style else None
                self.pending_size = (width, height) if self.pending_style else None
                if copy:
                    self.copied_style = setting
                    paste.enable()
                    ui.notify(t("Style copied", "Стиль скопирован"))
                elif commit:
                    self.apply(i, setting)
                else:
                    setting.decorate(self.frames[uid], self.device)
                    status.set_text(
                        t(
                            "Preview only · apply to save",
                            "Предпросмотр · примените для сохранения",
                        )
                        if setting != block.style
                        else ""
                    )

            for control in (
                *card_controls,
                width,
                height,
                padding,
                size,
                ink,
                fill,
                border,
                radius,
                position,
                align,
                weight,
                effect,
                duration,
            ):
                control.on_value_change(preview_style)

            if pending is not None:
                preview_style()

            with ui.row().classes("gap-1"):
                ui.button(
                    t("Apply style", "Применить стиль"),
                    on_click=lambda: preview_style(commit=True),
                ).props("no-caps")
                ui.button(
                    t("Discard", "Отменить правки"), on_click=lambda: self.select(uid)
                ).props("flat no-caps")
                if style.motion != "none":
                    ui.button(t("Replay", "Повторить")).props("flat no-caps").on(
                        "click",
                        js_handler="""() => {
                        const block = document.querySelector('.builder-stage .nk-block.is-selected');
                        if (!block) return;
                        block.style.animationName = 'none';
                        void block.offsetWidth;
                        block.style.removeProperty('animation-name');
                    }""",
                    )
                ui.button(
                    t("Reset style", "Сбросить стиль"),
                    on_click=lambda: self.apply(i, BlockStyle()),
                ).props("flat no-caps")
            with ui.row().classes("gap-1"):

                def paste_style() -> None:
                    if self.copied_style and not error.is_deleted and self.index() == i:
                        if self.copied_style == style:
                            self.select(uid)
                        else:
                            self.apply(i, self.copied_style)

                ui.button(
                    t("Copy style", "Копировать стиль"),
                    on_click=lambda: preview_style(copy=True),
                ).props("flat no-caps")
                paste = ui.button(
                    t("Paste style", "Вставить стиль"), on_click=paste_style
                ).props("flat no-caps")
                paste.set_enabled(self.copied_style is not None)
            with ui.row().classes("gap-1"):
                if block.kind != "container":
                    ui.button(
                        t("Edit block"),
                        on_click=lambda: self.edit(block.kind, i, None, ""),
                    ).props("outline no-caps")
                ui.button(t("Duplicate"), on_click=lambda: self.duplicate(i)).props(
                    "flat no-caps"
                )
