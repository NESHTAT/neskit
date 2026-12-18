// Only replace arguments in the fixed, packaged example. Never evaluate user text.
(() => {
  const lab = document.querySelector(".lab");
  if (!lab) return;
  const name = lab.dataset.widget;
  const settings = lab.querySelector(".settings");
  const message = lab.querySelector(".lab-message");
  const demo = lab.querySelector(".nk-demo");
  const caption = lab.querySelector(".sample-label");
  const code = document.querySelector("#working-example + .highlight code");
  const download = document.querySelector(".download");
  if (!code || !download) return;
  const original = code.cloneNode(true);
  const initialURL = download.href;
  const input = demo.querySelector("input,select,button");
  const output = demo.querySelector("output");
  const bool = name === "switch" || name === "checkbox";
  const list = name === "select" || name === "choice";
  const fields = {};
  const defaults = {};
  let url;

  function field(key, label, value, type = "text") {
    const wrap = document.createElement("label");
    wrap.textContent = label;
    const el = document.createElement("input");
    el.type = type;
    if (type === "checkbox") el.checked = value;
    else el.value = value;
    if (type === "text") el.maxLength = key === "options" ? 160 : 60;
    if (type === "number") {
      el.min = key === "step" ? 1 : 0;
      el.max = 100;
    }
    fields[key] = el;
    defaults[key] = value;
    wrap.append(el);
    settings.append(wrap);
  }
  if (name !== "choice") {
    const text = bool ? input.parentElement.textContent.trim() :
      name === "button" ? "Add one" : input.getAttribute("aria-label");
    field("label", "Label", text);
  }
  if (name === "slider") {
    field("min", "Minimum", 0, "number");
    field("max", "Maximum", 100, "number");
    field("step", "Step", 1, "number");
    field("value", "Start", Number(input.value), "number");
  } else if (bool) {
    field("checked", "Initially on", input.checked, "checkbox");
  } else if (list) {
    const values = [...demo.querySelectorAll("option,button")].map(el => el.textContent);
    field("options", "Options, separated by commas", values.join(", "));
  } else if (name === "text_input") {
    field("value", "Initial text", "");
    field("limit", "Max length", 256, "number");
    fields.limit.min = 1;
    fields.limit.max = 4096;
  }

  function update() {
    const data = {};
    for (const [key, el] of Object.entries(fields)) {
      data[key] = el.type === "number" ? el.valueAsNumber :
        el.type === "checkbox" ? el.checked : el.value;
    }
    const invalid = text => {
      message.textContent = text;
      download.removeAttribute("href");
      download.setAttribute("aria-disabled", "true");
      code.closest(".highlight").hidden = true;
      lab.querySelector(".sample").inert = true;
    };
    if (fields.label && !data.label.trim()) return invalid("Enter a nonblank label.");
    let args = JSON.stringify(data.label);
    if (name === "slider") {
      const {min, max, step, value} = data;
      if (![min, max, step, value].every(Number.isInteger) || min < 0 || max > 100 || min >= max)
        return invalid("Use whole numbers between 0 and 100. Minimum must be below maximum.");
      if (step < 1 || (max-min) % step || value < min || value > max || (value-min) % step)
        return invalid("The step must divide the range and the start must fall on a step.");
      Object.assign(input, {min, max, step, value});
      output.value = value;
      args += `, ${min}, ${max}, value=${value}, step=${step}`;
    } else if (bool) {
      input.checked = data.checked;
      input.parentElement.lastChild.textContent = ` ${data.label}`;
      args += `, ${data.checked ? "True" : "False"}`;
    } else if (name === "button") {
      input.textContent = data.label;
      output.value = 0;
    } else if (list) {
      const items = data.options.split(",").map(s => s.trim());
      if (items.some(s => !s) || new Set(items).size !== items.length || items.length > 10)
        return invalid("Enter 1–10 different nonblank options.");
      if (name === "select") {
        input.replaceChildren(...items.map(s => new Option(s, s)));
        args += `, ${JSON.stringify(items)}`;
      } else {
        const group = demo.querySelector(".nk-choice");
        group.replaceChildren(...items.map((text, i) => {
          const button = document.createElement("button");
          button.textContent = text;
          button.setAttribute("aria-pressed", String(i === 0));
          return button;
        }));
        args = JSON.stringify(items);
      }
    } else if (name === "text_input") {
      if (!Number.isInteger(data.limit) || data.limit < 1 || data.limit > 4096 || data.value.length > data.limit)
        return invalid("Choose a limit from 1 to 4096 that fits the initial text.");
      input.maxLength = data.limit;
      input.value = data.value;
      input.placeholder = data.label;
      args += `, ${JSON.stringify(data.value)}, max_length=${data.limit}`;
    }
    if (["slider", "text_input", "select"].includes(name)) {
      caption.textContent = data.label;
      input.setAttribute("aria-label", data.label);
    }
    message.textContent = "";
    lab.querySelector(".sample").inert = false;
    code.closest(".highlight").hidden = false;
    download.removeAttribute("aria-disabled");
    if (url) URL.revokeObjectURL(url);
    if (Object.keys(defaults).every(key => defaults[key] === data[key])) {
      code.replaceChildren(...original.cloneNode(true).childNodes);
      download.href = initialURL;
      return;
    }
    const source = original.textContent;
    const start = source.indexOf(`nk.${name}(`) + name.length + 4;
    const end = source.indexOf(name === "button" ? ", lambda:" : ")", start);
    code.textContent = source.slice(0, start) + args + source.slice(end);
    url = URL.createObjectURL(new Blob([code.textContent], {type:"text/x-python;charset=utf-8"}));
    download.href = url;
    download.download = "app.py";
  }
  lab.querySelector(".lab-head").hidden = settings.hidden = false;
  settings.addEventListener("input", update);
  lab.querySelector(".lab-head button").onclick = () => {
    for (const [key, el] of Object.entries(fields)) {
      if (el.type === "checkbox") el.checked = defaults[key];
      else el.value = defaults[key];
    }
    update();
  };
  update();
})();
