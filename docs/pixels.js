// The cover is local to the docs. Animate the edge of a diagonal ribbon
// without moving the underlying grid or the type above it.
(() => {
  const canvas = document.querySelector('#pixels');
  const ctx = canvas.getContext('2d', {alpha: false});
  if (!ctx) return;
  const poster = canvas.parentElement;
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const portrait = matchMedia('(max-aspect-ratio: 1/1), (max-width: 680px)');
  const paper = '#e8e8e8', ink = '#191919', blue = '#1745df';
  let visible = false, frame, last = 0, time = 0;
  let step, cells = [], pulse, pointer;
  const trace = new Map();

  function layout() {
    const rect = canvas.getBoundingClientRect();
    const ratio = Math.min(2, devicePixelRatio);
    const w = canvas.width = Math.round(rect.width * ratio);
    const h = canvas.height = Math.round(rect.height * ratio);
    if (!w || !h) return;
    const tall = portrait.matches;
    step = Math.max(1,Math.round(w / (tall ? 24 : 54)));
    const safe = [...poster.querySelectorAll('.mast,.headline,.caption,.explore')].map(el => {
      const box = el.getBoundingClientRect();
      const pad = step * (el.matches('.explore') ? 1.65 : .85);
      return {
        left:(box.left-rect.left)*ratio-pad, right:(box.right-rect.left)*ratio+pad,
        top:(box.top-rect.top)*ratio-pad, bottom:(box.bottom-rect.top)*ratio+pad,
        dark:el.matches('.explore')
      };
    });
    cells = [];
    trace.clear();
    pulse = pointer = null;
    for (let i=0; i*step<w; i++) {
      for (let j=0; j*step<h; j++) {
        const x = step*(i+.5), y = step*(j+.5);
        const u = x/w, v = y/h;
        const zone = safe.find(b => x>=b.left && x<=b.right && y>=b.top && y<=b.bottom);
        const seed = Math.abs(Math.sin(i*37.27+j*71.11+8)*4375.32)%1;
        const top = tall ? .58-.19*u : .72-.51*u;
        const bottom = tall ? 1.03-.35*u : 1.28-.60*u;
        const distance = Math.min(v-top,bottom-v)*h/step;
        if (zone && !zone.dark) continue;
        cells.push({i,j,x,y,seed,zone,distance,
          shape: Math.floor((seed*19%1)*7),
          phase:i*.29+j*.18, bend:i*.47-j*.35});
      }
    }
    paint();
  }

  function glyph(shape,x,y,r) {
    const weight = Math.max(1,step*.083);
    ctx.lineWidth = weight;
    if (shape===0 || shape===1) {
      ctx.beginPath();
      ctx.arc(x,y,r,0,Math.PI*2);
      ctx.stroke();
      if (shape===1) ctx.fillRect(x-weight,y-weight,2*weight,2*weight);
    } else if (shape===2) {
      ctx.strokeRect(x-r,y-r,r*2,r*2);
    } else if (shape===3) {
      for (const a of [-1,1]) for (const b of [-1,1])
        ctx.fillRect(x+a*r*.7-weight,y+b*r*.7-weight,weight*2,weight*2);
    } else if (shape===4) {
      ctx.beginPath();
      ctx.moveTo(x-r,y-r); ctx.lineTo(x+r,y+r);
      ctx.moveTo(x+r,y-r); ctx.lineTo(x-r,y+r);
      ctx.stroke();
    } else {
      ctx.fillRect(x-r,y-weight/2,r*2,weight);
      if (shape===5) ctx.fillRect(x-weight/2,y-r,weight,r*2);
    }
  }

  function paint() {
    ctx.fillStyle = paper;
    ctx.fillRect(0,0,canvas.width,canvas.height);
    const s = step;
    for (const cell of cells) {
      const {x,y,i,j,seed,shape,phase,bend,distance,zone} = cell;
      const swell = Math.sin(phase-time*.76) + .58*Math.sin(bend+time*.56);
      const level = distance + swell*1.35 + (seed-.5)*2.8;
      const field = Math.sin(bend*.59-time*.55) + Math.cos(phase*.84+time*.42);
      // Grow a symbol into a filled tile instead of switching in a single frame.
      const fill = zone ? 1 : Math.min(1,level-1.25,(2.13-field-seed*.8)*2);
      let light = trace.get(cell) || 0;
      if (pulse && !zone) {
        const delta = Math.hypot(i-pulse.i,j-pulse.j) - pulse.age*17;
        light = Math.max(light, (1-Math.abs(delta)/1.5)*(1-pulse.age));
      }
      if (!zone && level < -2.7 && !light) continue;
      ctx.fillStyle = ctx.strokeStyle = ink;
      if (fill>=1) {
        ctx.fillRect(i*s,j*s,s,s);
      } else {
        const amplitude = Math.min(1,Math.max(0,(level+2.7)*.29));
        if (amplitude>.25) glyph(shape,x,y,s*.32*amplitude);
        else if (seed>.35 && amplitude>0) {
          const r = s*.26*amplitude;
          ctx.fillRect(x-r,y-r,2*r,2*r);
        }
        if (fill>0) {
          const size = s*fill*fill*(3-2*fill);
          ctx.fillRect(x-size/2,y-size/2,size,size);
        }
      }
      if (light>0) {
        ctx.globalAlpha = light;
        ctx.fillStyle = ctx.strokeStyle = blue;
        ctx.fillRect(i*s,j*s,s,s);
        if (seed>.32) {
          ctx.globalAlpha = light*light;
          ctx.fillStyle = ctx.strokeStyle = paper;
          glyph(shape,x,y,s*.29);
        }
        ctx.globalAlpha = 1;
      }
    }
  }

  function tick(now) {
    frame = requestAnimationFrame(tick);
    if (now-last < (pointer || trace.size || pulse ? 21 : 61)) return;
    const dt = Math.min(.09,(now-last)/1000);
    last = now;
    time += dt;
    if (pulse && (pulse.age+=dt)>=1) pulse = null;
    for (const [cell,a] of trace) {
      if (a<=dt*1.55) trace.delete(cell);
      else trace.set(cell,a-dt*1.55);
    }
    if (pointer) {
      for (const cell of cells) {
        if (cell.zone) continue;
        const d = Math.hypot(cell.i-pointer.i,cell.j-pointer.j);
        if (d<2.6) trace.set(cell,Math.max(trace.get(cell)||0,1-d*.36));
      }
      pointer = null;
    }
    paint();
  }

  function sync() {
    cancelAnimationFrame(frame);
    trace.clear();
    pointer = pulse = null;
    paint();
    if (!reduced.matches && visible && !document.hidden) {
      last = performance.now();
      frame = requestAnimationFrame(tick);
    }
  }
  function interact(event) {
    if (reduced.matches || event.target.closest('a')) return;
    const r = canvas.getBoundingClientRect();
    pointer = {i:Math.floor((event.clientX-r.left)*canvas.width/r.width/step),
               j:Math.floor((event.clientY-r.top)*canvas.height/r.height/step)};
    if (event.type==='pointerdown') pulse = {...pointer,age:0};
  }
  poster.addEventListener('pointermove',interact);
  poster.addEventListener('pointerdown',interact);
  document.addEventListener('visibilitychange',sync);
  reduced.addEventListener('change',sync);
  portrait.addEventListener('change',layout);
  new ResizeObserver(layout).observe(canvas);
  new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; sync(); }).observe(canvas);
  layout();
  sync();
})();
