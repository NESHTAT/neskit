// All examples and source links remain available without JavaScript.
(() => {
  const menu = document.querySelector("#menu");
  const tree = document.querySelector("#tree");
  const lookup = document.querySelector(".lookup");
  const query = lookup.querySelector("input");
  const matches = document.querySelector("#matches");
  const root = new URL(".", document.currentScript.src);
  let indexRequest;

  function toggleMenu(open) {
    tree.classList.toggle("open", open);
    menu.setAttribute("aria-expanded", String(open));
  }
  menu.onclick = () => toggleMenu(!tree.classList.contains("open"));
  const theme = document.querySelector("#theme");
  const icon = theme.querySelector("svg");
  const sun = ["000010000","010000010","000111000","001010100","101111101","001010100","000111000","010000010","000010000"];
  const moon = ["000111000","001100000","011000000","111000000","111100001","111111011","011111110","001111100","000111000"];
  icon.setAttribute("viewBox", "0 0 27 27");
  icon.setAttribute("stroke", "none");
  icon.replaceChildren();
  sun.forEach((row, y) => [...row].forEach((value, x) => {
    const night = moon[y][x];
    if (value === "0" && night === "0") return;
    const pixel = document.createElementNS(icon.namespaceURI, "rect");
    pixel.setAttribute("x", x * 3);
    pixel.setAttribute("y", y * 3);
    pixel.setAttribute("width", 2.6);
    pixel.setAttribute("height", 2.6);
    pixel.setAttribute("fill", "currentColor");
    if (value !== night) pixel.classList.add(value === "1" ? "sun" : "moon");
    pixel.style.setProperty("--delay", `${(x + y) * 9}ms`);
    icon.append(pixel);
  }));
  theme.onclick = () => {
    const light = document.documentElement.toggleAttribute("data-light");
    try { localStorage.setItem("neskit.theme", light ? "light" : "dark"); } catch {}
  };
  document.addEventListener("click", event => {
    if (!lookup.contains(event.target)) matches.hidden = true;
    if (!tree.contains(event.target) && !menu.contains(event.target)) toggleMenu(false);
  });
  document.addEventListener("keydown", event => {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
      event.preventDefault();
      document.querySelector("header").scrollIntoView();
      query.focus();
      query.select();
    }
    if (event.key === "Escape") {
      if (tree.classList.contains("open")) menu.focus();
      toggleMenu(false);
      if (!matches.hidden) query.focus();
      matches.hidden = true;
    }
  });
  lookup.addEventListener("keydown", event => {
    if (matches.hidden) return;
    const links = [...matches.querySelectorAll("a")];
    if (!links.length) return;
    if (event.key === "Enter" && event.target === query) links[0].click();
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const next = links.indexOf(event.target) + (event.key === "ArrowDown" ? 1 : -1);
      (links[next] || query).focus();
    }
  });
  async function searchDocs() {
    matches.hidden = !query.value.trim();
    if (matches.hidden) return;
    try {
      indexRequest ??= fetch(new URL("search/search_index.json", root))
        .then(response => response.json()).then(data => data.docs);
      const docs = await indexRequest;
      const terms = query.value.toLowerCase().trim().split(/\s+/);
      const hits = new Map();
      const titles = new Map(docs.map(doc => [doc.location, doc.title]));
      for (const doc of docs) {
        const title = doc.title.toLowerCase();
        const text = `${title} ${doc.text.toLowerCase()}`;
        if (!terms.every(term => text.includes(term))) continue;
        const path = doc.location.split("#")[0];
        const score = terms.filter(term => title.includes(term)).length * 2 +
          Number(doc.location.includes("#"));
        if (!hits.has(path) || score > hits.get(path).score) hits.set(path, {doc, score});
      }
      matches.replaceChildren();
      for (const {doc} of [...hits.values()].sort((a,b) => b.score-a.score).slice(0,12)) {
        const link = document.createElement("a");
        link.href = new URL(doc.location || ".", root);
        const title = titles.get(doc.location.split("#")[0]);
        link.textContent = title && title !== doc.title ? `${title} / ${doc.title}` : doc.title;
        matches.append(link);
      }
      if (!hits.size) matches.textContent = "No matching pages.";
    } catch {
      indexRequest = null;
      matches.textContent = "Search index unavailable. Try again.";
    }
  }
  query.oninput = query.onfocus = searchDocs;
  for (const code of document.querySelectorAll(".highlight pre code")) {
    const button = document.createElement("button");
    button.className = "copy";
    button.textContent = "Copy";
    button.setAttribute("aria-label", "Copy to clipboard");
    button.onclick = async () => {
      try {
        await navigator.clipboard.writeText(code.textContent);
        button.textContent = "Copied!";
      } catch {
        window.getSelection().selectAllChildren(code);
        button.textContent = "Selected";
      }
      setTimeout(() => { button.textContent = "Copy"; }, 1800);
    };
    code.closest(".highlight").append(button);
  }
  for (const demo of document.querySelectorAll(".nk-demo")) {
    const output = demo.querySelector("output");
    const range = demo.querySelector("[type=range]");
    range?.addEventListener("input", () => { output.value = range.value; });
    demo.querySelector(".nk-add")?.addEventListener("click", () => {
      output.value = Number(output.value) + 1;
    });
    demo.querySelector(".nk-choice")?.addEventListener("click", event => {
      if (!event.target.matches("button")) return;
      for (const item of event.currentTarget.children) {
        item.setAttribute("aria-pressed", String(item === event.target));
      }
    });
  }
  const tools = document.querySelector(".nk-tools");
  if (tools) {
    const field = tools.querySelector("input");
    const sections = [...document.querySelectorAll(".nk-section")];
    const entries = [...document.querySelectorAll(".nk-entry")];
    const reduced = matchMedia("(prefers-reduced-motion: reduce)");
    for (const entry of entries) {
      const demo = entry.querySelector(".nk-demo");
      if (!demo) continue;
      entry.addEventListener("pointermove", event => {
        if (event.pointerType === "touch" || reduced.matches) return;
        const box = demo.getBoundingClientRect();
        demo.style.setProperty("--spot-x", `${event.clientX - box.left}px`);
        demo.style.setProperty("--spot-y", `${Math.min(box.height, event.clientY - box.top)}px`);
      });
      entry.addEventListener("pointerleave", () => {
        demo.style.removeProperty("--spot-x");
        demo.style.removeProperty("--spot-y");
      });
    }
    const index = entries.map(el => `${el.dataset.terms} ${el.textContent}`.toLowerCase());
    const filters = tools.querySelector(".nk-filters");
    let active = "All";
    function update() {
      const terms = field.value.trim().toLowerCase().split(/\s+/);
      let total = 0;
      entries.forEach((entry, i) => {
        const group = entry.closest("section").dataset.group;
        entry.hidden = (active !== "All" && active !== group) ||
          !terms.every(term => index[i].includes(term));
        if (!entry.hidden) total++;
      });
      sections.forEach(section => {
        section.hidden = !section.querySelector(".nk-entry:not([hidden])");
      });
      for (const button of filters.children) {
        button.setAttribute("aria-pressed", String(button.textContent === active));
      }
      tools.querySelector(".nk-results").textContent = total ?
        `${total} of ${entries.length}` : "No matches. Clear the search or choose All.";
    }
    for (const group of ["All", ...sections.map(s => s.dataset.group)]) {
      const button = document.createElement("button");
      button.textContent = group;
      button.addEventListener("click", () => { active = group; update(); });
      filters.append(button);
    }
    tools.hidden = false;
    field.addEventListener("input", update);
    window.addEventListener("pageshow", update);
    document.addEventListener("keydown", event => {
      if (event.key === "/" && !event.metaKey && !event.ctrlKey && !event.altKey &&
          !event.target.matches("input,textarea,select,[contenteditable]")) {
        event.preventDefault();
        field.scrollIntoView({block:"center"});
        field.focus();
      }
    }, true);
    update();
  }
  const filter = document.querySelector(".ok-filter");
  if (filter) {
    const field = filter.querySelector("input");
    const cards = Array.from(document.querySelectorAll(".ok-starter"));
    const index = cards.map(card => card.textContent.toLowerCase());
    function update() {
      const terms = field.value.toLowerCase().trim().split(/\s+/);
      let total = 0;
      cards.forEach((card, i) => {
        card.hidden = !terms.every(word => index[i].includes(word));
        if (!card.hidden) total++;
      });
      filter.querySelector("span").textContent = total
        ? `${total} of ${cards.length}` : "No matches. Try another term.";
    }
    filter.hidden = false;
    field.addEventListener("input", update);
    update();
  }
  const preview = document.querySelector(".ok-preview");
  if (!preview) return;
  const buttons = preview.querySelectorAll("button");
  const images = preview.querySelectorAll("img");
  buttons.forEach((button, index) => {
    button.addEventListener("click", () => {
      buttons.forEach(item => item.setAttribute("aria-pressed", String(item === button)));
      images.forEach((image, i) => { image.hidden = i !== index; });
    });
  });
  preview.querySelector(".ok-switch").hidden = false;
})();
