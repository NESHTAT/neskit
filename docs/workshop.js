for (const demo of document.querySelectorAll('.workshop')) {
  const fields = [...demo.querySelectorAll('input')];
  const note = demo.querySelector('[data-note]');
  function render() {
    for (const field of fields) {
      field.labels[0].querySelector('span').textContent = field.value;
    }
    demo.querySelector('output').value = fields[0].valueAsNumber * fields[1].valueAsNumber;
    note.textContent = note.dataset.note.replace('{1}', fields[0].value);
  }
  function preset(large) {
    for (const field of fields) field.value = large ? field.dataset.preset : field.defaultValue;
    note.hidden = !large;
    render();
  }
  demo.addEventListener('input', render);
  demo.querySelector('[data-group]').addEventListener('click', () => preset(true));
  demo.querySelector('[data-reset]').addEventListener('click', () => preset(false));
  render();
}
