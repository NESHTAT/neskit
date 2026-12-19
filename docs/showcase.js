(() => {
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  // A temporary low-resolution veil keeps the actual heading selectable.
  function revealTitle(title) {
    const veil = document.createElement('canvas');
    const ctx = veil.getContext('2d');
    if (!ctx || reduced.matches) return;
    veil.setAttribute('aria-hidden', 'true');
    const size = Math.max(6, Math.round(title.offsetWidth / 110));
    const cols = veil.width = Math.ceil(title.offsetWidth / size);
    const rows = veil.height = Math.ceil(title.offsetHeight / size);
    const style = getComputedStyle(title);
    const paper = style.getPropertyValue('--bg');
    const accent = style.getPropertyValue('--mint');
    const start = performance.now();
    function render(now) {
      const progress = (now - start) / 560;
      if (progress >= 1 || reduced.matches) {
        veil.remove();
        return;
      }
      ctx.clearRect(0, 0, cols, rows);
      for (let x = 0; x < cols; x++) {
        if (x / cols * .68 + .32 < progress) continue;
        for (let y = 0; y < rows; y++) {
          const noise = ((x * 53 + y * 31 + x * y * 17) % 101) / 101;
          const left = x / cols * .68 + noise * .32 - progress;
          if (left <= 0) continue;
          ctx.fillStyle = left < .06 && noise > .65 ? accent : paper;
          ctx.fillRect(x, y, 1, 1);
        }
      }
      requestAnimationFrame(render);
    }
    title.append(veil);
    render(start);
  }
  const reveal = new IntersectionObserver(entries => {
    for (const entry of entries) if (entry.isIntersecting) {
      if (entry.target.matches('h2')) revealTitle(entry.target);
      else entry.target.classList.add('reveal');
      reveal.unobserve(entry.target);
    }
  });
  document.querySelectorAll('.chapter h2,.compare,.demo-frame,.ok-preview')
    .forEach(element => reveal.observe(element));

  const volume = document.querySelector('#volume');
  const meter = document.querySelector('.segments');
  for (let i=0; i<40; i++) meter.append(document.createElement('span'));
  function level() {
    document.querySelector('#live-level').textContent = volume.value;
    document.querySelector('output[for=volume]').value = `${volume.value}%`;
    [...meter.children].forEach((bar,i) => bar.classList.toggle('lit',i < Math.round(volume.valueAsNumber*.4)));
  }
  const source = document.querySelector('.source-panel');
  let clearSignal;
  function updateLevel() {
    level();
    source.classList.add('signal');
    clearTimeout(clearSignal);
    clearSignal = setTimeout(() => source.classList.remove('signal'), 800);
  }
  volume.oninput = updateLevel;
  document.querySelector('#reset-volume').onclick = () => { volume.value = 65; updateLevel(); };
  level();

  const board = document.querySelector('.demo-board');
  const cells = board.querySelector('.demo-cells');
  const target = document.querySelector('#target');
  const byId = id => document.getElementById(id);
  const series = {East:200, West:160, North:120, South:240};
  const library = {
    chart: {label:'Forecast', source:'target', value:Object.entries(series).map(pair=>pair.join(':')).join(', ')},
    counter: {label:'Orders', value:'24'},
    table: {label:'Sales', value:'Region, Units'}
  };
  const tools = [...document.querySelectorAll('[data-add]')];
  const width = byId('block-width'), color = byId('block-color');
  let blocks, selected, columns, theme, serial = 0;
  const frame = uid => cells.querySelector(`[data-uid="${uid}"]`);
  const defaults = () => ({width:100, padding:10, background:'#ffffff', color:'#191919'});

  // Only fixed library strings, validated color inputs and bounded numbers enter the source.
  function python() {
    const lines = ['import neskit as nk', 'from neskit.block_style import BlockStyle'];
    if (blocks.some(b => b.kind === 'table')) lines.push('from neskit.dataset import Dataset');
    const ocean = theme === 'Ocean' ? ', primary="#146478", background="#e9f2f4", surface="#ffffff", ink="#153b43", radius=24, density="spacious"' : '';
    lines.push('', `theme = nk.Theme(width=${columns === 2 ? 1120 : 760}${ocean})`,
      'app = nk.App("Sales plan", theme=theme)', '', '@app.page("/")', 'def home():');
    const charts = blocks.filter(b => b.kind === 'chart');
    if (charts.length) lines.push(`    units = ${JSON.stringify(series)}`);
    lines.push(`    with nk.grid(${columns}):`, '        with nk.column():', '            nk.title("Sales plan")',
      '        with nk.column():', '            nk.badge("Units")');
    for (const {uid, kind, value, label, style} of blocks) {
      const {width, padding, background, color} = style;
      lines.push(`        with BlockStyle(width=${width}, padding=${padding}, background="${background}", color="${color}").frame():`);
      if (kind === 'slider') lines.push(`            target = nk.slider("Target", 0, 100, value=${value})`);
      if (kind === 'chart') lines.push(`            nk.text("${label}")`, `            ${uid} = nk.State(units)`, `            nk.chart(${uid})`);
      if (kind === 'counter') lines.push(`            ${uid} = nk.State(${value})`, `            nk.metric("${label}", ${uid})`,
        `            nk.button("Increment", lambda: ${uid}.update(lambda n: n + 1))`);
      if (kind === 'table') lines.push(`            Dataset(["Region", "Units"]).table(title="${label}")`);
    }
    if (charts.length) {
      lines.push('', '    def forecast(percent):', '        values = {k: round(v * percent / 100, 4) for k, v in units.items()}');
      for (const chart of charts) lines.push(`        ${chart.uid}.set(values)`);
      lines.push('', '    target.subscribe(forecast)');
    }
    return [...lines, '', 'if __name__ == "__main__":', '    app.run()', ''].join('\n');
  }
  function files() {
    const code = python();
    const draft = {format:'neskit/13',language:'en',theme,columns,blocks:[
      {uid:'heading',kind:'title',label:'Sales plan'},
      {uid:'units',kind:'badge',label:'Units'}, ...blocks
    ]};
    byId('plan-code').querySelector('pre code').textContent = code;
    byId('plan-file').href = 'data:text/plain;charset=utf-8,' + encodeURIComponent(code);
    byId('design-file').href = 'data:application/json;charset=utf-8,' + encodeURIComponent(JSON.stringify(draft));
  }
  byId('view-plan').onclick = event => {
    const panel = byId('plan-code');
    panel.hidden = !panel.hidden;
    event.currentTarget.setAttribute('aria-expanded', String(!panel.hidden));
    event.currentTarget.textContent = panel.hidden ? 'Show Python' : 'Hide Python';
  };
  function select(block) {
    selected = block;
    const index = blocks.indexOf(block);
    for (const item of blocks) frame(item.uid).querySelector('.grip').setAttribute('aria-pressed', String(item === block));
    byId('selection').textContent = `${index+1} / ${block.label}`;
    width.value = block.style.width;
    document.querySelector('output[for=block-width]').value = `${width.value}%`;
    color.value = block.style.background;
    byId('earlier').disabled = index === 0;
    byId('later').disabled = index === blocks.length - 1;
    byId('remove-block').disabled = block.kind === 'slider';
  }
  function decorate(block) {
    const {background, color, width, padding} = block.style;
    Object.assign(frame(block.uid).style, {background, color, width:`${width}%`, padding:`${padding}px`});
  }
  width.oninput = () => {
    selected.style.width = width.valueAsNumber;
    document.querySelector('output[for=block-width]').value = `${width.value}%`;
    decorate(selected);
    files();
  };
  color.oninput = () => {
    const [r,g,b] = color.value.match(/[0-9a-f]{2}/gi).map(hex => parseInt(hex,16)/255)
      .map(c => c <= .04045 ? c/12.92 : ((c+.055)/1.055)**2.4);
    selected.style.background = color.value;
    selected.style.color = r*.2126 + g*.7152 + b*.0722 > .2 ? '#191919' : '#ffffff';
    decorate(selected);
    files();
  };
  function preview() {
    const percent = target.valueAsNumber;
    blocks.find(b => b.kind === 'slider').value = target.value;
    document.querySelector('output[for=target]').value = `${percent}%`;
    for (const row of cells.querySelectorAll('[data-units]')) {
      const value = Number(row.dataset.units)*percent/100;
      row.querySelector('b').style.transform = `scaleX(${value/240})`;
      row.querySelector('span').textContent = value;
    }
    files();
  }
  target.oninput = preview;
  function mount(block) {
    const node = block.kind === 'slider' ? target.closest('[data-uid]') : document.createElement('div');
    node.dataset.uid = block.uid;
    const grip = document.createElement('button');
    grip.type = 'button';
    grip.className = 'grip';
    grip.draggable = true;
    grip.textContent = block.label;
    grip.setAttribute('aria-label', `Select ${block.label}`);
    node.prepend(grip);
    node.onclick = () => select(block);
    node.onfocusin = () => select(block);
    if (block.kind === 'chart') {
      const chart = document.createElement('div');
      chart.className = 'bars';
      for (const [region,units] of Object.entries(series)) {
        const row = document.createElement('div');
        row.dataset.units = units;
        row.append(region, document.createElement('b'), document.createElement('span'));
        chart.append(row);
      }
      node.append(chart);
      reveal.observe(chart);
    } else if (block.kind === 'counter') {
      const count = document.createElement('strong');
      count.textContent = block.value;
      const increment = document.createElement('button');
      increment.type = 'button';
      increment.textContent = 'Increment';
      increment.onclick = () => {
        block.value = String(Number(block.value)+1);
        count.textContent = block.value;
        increment.disabled = block.value === '9999';
        files();
      };
      node.append(count, increment);
    } else if (block.kind === 'table') {
      node.insertAdjacentHTML('beforeend', '<div class="sample-head">Region <span>Units</span></div><small>Import CSV or JSON in the app.</small>');
    }
    if (!node.isConnected) cells.append(node);
    decorate(block);
  }
  function layout() {
    cells.classList.toggle('single', columns === 1);
    board.classList.toggle('ocean', theme === 'Ocean');
    for (const button of document.querySelectorAll('.properties fieldset button')) {
      button.setAttribute('aria-pressed', String([String(columns),theme].includes(button.textContent)));
    }
    for (const tool of tools) tool.disabled = blocks.length >= 6;
    select(selected);
    preview();
  }
  function change(action) {
    const before = new Map([...cells.children].map(node => [node,node.getBoundingClientRect()]));
    action();
    layout();
    if (reduced.matches) return;
    for (const node of cells.children) {
      const old = before.get(node), next = node.getBoundingClientRect();
      const from = old ? {translate:`${old.left-next.left}px ${old.top-next.top}px`} : {opacity:0,scale:.94};
      node.animate([from,{translate:'0 0',opacity:1,scale:1}], {duration:240,easing:'ease-out'});
    }
  }
  function insert(kind, index = blocks.length) {
    if (blocks.length >= 6) return;
    selected = {kind,uid:`block_${++serial}`,style:defaults(),...library[kind]};
    blocks.splice(index,0,selected);
    mount(selected);
    cells.insertBefore(frame(selected.uid), cells.children[index] || null);
  }
  function move(block, index) {
    change(() => {
      blocks.splice(blocks.indexOf(block),1);
      blocks.splice(index,0,block);
      selected = block;
      const node = frame(block.uid);
      node.remove();
      cells.insertBefore(node,cells.children[index] || null);
    });
  }
  byId('earlier').onclick = () => move(selected,blocks.indexOf(selected)-1);
  byId('later').onclick = () => move(selected,blocks.indexOf(selected)+1);
  byId('remove-block').onclick = () => change(() => {
    const node = frame(selected.uid);
    if (node.querySelector('.bars')) reveal.unobserve(node.querySelector('.bars'));
    node.remove();
    const index = blocks.indexOf(selected);
    blocks.splice(index,1);
    selected = blocks[Math.min(index,blocks.length-1)];
  });
  for (const tool of tools) tool.onclick = () => change(() => insert(tool.dataset.add));
  for (const group of document.querySelectorAll('.properties fieldset')) {
    group.onclick = event => {
      if (!event.target.matches('button')) return;
      change(() => {
        if (group.id === 'columns') columns = Number(event.target.textContent);
        else theme = event.target.textContent;
      });
    };
  }
  let drag;
  const visual = byId('visual');
  visual.ondragstart = event => {
    const source = event.target.closest('[data-add],.grip');
    if (!source || source.disabled) return;
    drag = source;
    event.dataTransfer.setData('text/plain', source.textContent);
    event.dataTransfer.effectAllowed = source.dataset.add ? 'copy' : 'move';
  };
  function clearDrop() {
    board.querySelector('.drop')?.classList.remove('drop');
  }
  board.ondragover = event => {
    if (!drag) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = drag.dataset.add ? 'copy' : 'move';
    clearDrop();
    event.target.closest('[data-uid]')?.classList.add('drop');
  };
  board.ondragleave = clearDrop;
  document.addEventListener('dragend', () => { drag = null; clearDrop(); });
  board.ondrop = event => {
    if (!drag) return;
    event.preventDefault();
    const dest = event.target.closest('[data-uid]');
    const index = dest ? blocks.findIndex(b => b.uid === dest.dataset.uid) : blocks.length;
    if (drag.dataset.add) change(() => insert(drag.dataset.add,index));
    else move(blocks.find(b => b.uid === drag.closest('[data-uid]').dataset.uid),Math.min(index,blocks.length-1));
    drag = null;
    clearDrop();
  };
  function reset() {
    for (const chart of cells.querySelectorAll('.bars')) reveal.unobserve(chart);
    const slider = target.closest('[data-uid]');
    slider.querySelector('.grip')?.remove();
    cells.replaceChildren(slider);
    theme = 'Monochrome';
    columns = 2;
    target.value = 75;
    blocks = [{uid:'target',kind:'slider',label:'Target',value:'75',style:defaults()}];
    mount(blocks[0]);
    insert('chart');
    layout();
  }
  byId('reset-plan').onclick = reset;
  reset();
})();
