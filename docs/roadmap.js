(() => {
  const map = document.querySelector(".roadmap");
  if (!map) return;
  const tools = map.querySelector(".map-tools");
  const search = tools.querySelector("input");
  const stage = tools.querySelector("select");
  const button = tools.querySelector("button");
  const items = [...map.querySelectorAll("details")];
  const visible = () => items.filter(item => !item.hidden);
  function label() {
    const shown = visible();
    button.disabled = !shown.length;
    button.textContent = shown.length && shown.every(item => item.open)
      ? button.dataset.collapse : button.dataset.expand;
    tools.querySelector("output").value = `${shown.length} / ${items.length}`;
  }
  function filter() {
    const words = search.value.toLowerCase().trim().split(/\s+/);
    for (const section of map.querySelectorAll("section")) {
      for (const item of section.querySelectorAll("details")) {
        const text = item.textContent.toLowerCase();
        item.hidden = (stage.value && stage.value !== section.dataset.stage)
          || !words.every(word => text.includes(word));
      }
      section.hidden = !section.querySelector("details:not([hidden])");
    }
    label();
  }
  function follow() {
    const item = items.find(row => `#${row.id}` === location.hash);
    if (!item) return;
    if (item.hidden) {
      search.value = stage.value = "";
      filter();
    }
    item.open = true;
    item.scrollIntoView();
  }
  search.addEventListener("input", filter);
  stage.addEventListener("change", filter);
  button.addEventListener("click", () => {
    const shown = visible();
    const expand = shown.some(row => !row.open);
    shown.forEach(row => row.open = expand);
    label();
  });
  map.addEventListener("toggle", label, true);
  window.addEventListener("hashchange", follow);
  tools.hidden = false;
  filter();
  follow();
})();
