// The cover is a small, art-directed bitmap. Redraw only on resize or input.
(() => {
  const canvas = document.querySelector("#pixels, .workspace-pixels");
  if (!canvas) return;
  const workspace = canvas.classList.contains("workspace-pixels");
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const poster = canvas.parentElement;
  const narrow = matchMedia("(max-aspect-ratio: 1/1), (max-width: 680px)");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  // Upper and lower edges in a 30-unit grid, plus detached pixels and cutouts.
  const wide = {
    top: [19,19,18,19,19,18,19,22,18,18,16,16,16,16,18,17,17,17,17,17,16,13,12,14,
          12,12,12,12,12,12,12,11,11,12,12,12,11,6,6,7,7,6,5,9,10,8,6,7],
    bottom: [33,33,33,33,33,33,33,33,33,33,33,33,33,33,33,33,33,33,33,33,33,33,31,31,
             27,29,30,27,27,29,26,27,26,27,24,24,24,23,23,23,22,21,18,19,20,19,21,20],
    bits: [[20,0],[21,0],[22,0],[21,1],[19,5],[20,6],[1,17],[6,21],[14,17],[19,15],
           [21,14],[22,14],[23,13],[25,14],[30,10],[35,13],[41,9],[43,8],[44,7],[46,8],
           [12,18],[13,17],[23,26],[22,27],[24,27],[28,26],[29,27],[31,25],[36,23],
           [41,18],[42,21],[43,20],[44,21],[45,20],[46,22]]
  };
  const tall = {
    top: [17,17,16,17,18,16,16,16,15,15,14,15,14,14,13,12,14,12,11,12,12,10,11,11],
    bottom: [31,31,31,30,29,28,29,27,27,28,26,25,25,24,24,24,22,23,22,21,21,20,21,20],
    bits: [[17,5],[18,6],[19,8],[20,9],[3,15],[7,17],[12,13],[15,13],[19,11],[21,12],
           [4,28],[7,28],[9,27],[13,23],[16,23],[20,20],[21,22]]
  };
  const bitmap = document.createElement("canvas");
  const base = bitmap.getContext("2d");
  let dx, dy, cols, rows, frame;
  const trail = new Map();
  function draw() {
    const design = (workspace ? canvas.clientWidth < 610 : narrow.matches) ? tall : wide;
    cols = design.top.length;
    const ratio = Math.min(devicePixelRatio, 2);
    bitmap.width = canvas.width = Math.round(canvas.clientWidth * ratio);
    bitmap.height = canvas.height = Math.round(canvas.clientHeight * ratio);
    rows = Math.max(12, Math.round(cols * canvas.height / canvas.width));
    dx = canvas.width / cols;
    dy = canvas.height / rows;
    const scale = y => Math.round(y * rows / 30);
    const edge = (x, y) => workspace && design === wide && x < 20
      ? Math.max(scale(y), Math.ceil(rows*.57)) + Number(x < 10) : scale(y);
    const grid = design.top.map((top, x) => Array.from({length:rows},
      (_, y) => y >= edge(x,top) && y < scale(design.bottom[x])));
    for (const [x, y] of design.bits) {
      if (workspace && design === wide && x < 18 && y < 19 && x !== 1) continue;
      grid[x][scale(y)] = !grid[x][scale(y)];
    }
    base.fillStyle = "#e8e8e8";
    base.fillRect(0, 0, canvas.width, canvas.height);
    base.font = `${Math.max(7 * ratio, dx * .26)}px monospace`;
    base.textAlign = "center";
    base.textBaseline = "middle";
    for (let x = 0; x < cols; x++) {
      for (let y = 0; y < rows; y++) {
        if (grid[x][y]) {
          base.fillStyle = "#1e1e1e";
          tile(base, x, y);
        } else if ([-1,0,1].some(i => [-1,0,1].some(j => grid[x+i]?.[y+j]))) {
          base.fillStyle = "#929292";
          base.fillText((x*13 + y*7 + x*y) % 3 ? "1" : "0", (x+.5)*dx, (y+.5)*dy);
        }
      }
    }
    trail.clear();
    ctx.drawImage(bitmap, 0, 0);
  }
  function tile(context, x, y) {
    const left = Math.round(x*dx), top = Math.round(y*dy);
    context.fillRect(left, top, Math.round((x+1)*dx)-left, Math.round((y+1)*dy)-top);
  }
  function paint(now) {
    frame = null;
    ctx.drawImage(bitmap, 0, 0);
    ctx.fillStyle = "#385cfe";
    for (const [key, pixel] of trail) {
      const fade = 1 - (now - pixel.time) / 460;
      if (fade <= 0) { trail.delete(key); continue; }
      ctx.globalAlpha = Math.min(1, fade) ** 2 * pixel.alpha;
      tile(ctx, pixel.x, pixel.y);
    }
    ctx.globalAlpha = 1;
    if (trail.size) frame = requestAnimationFrame(paint);
  }
  function light(event) {
    if (reduced.matches || event.target.closest("a, button")) return;
    const rect = canvas.getBoundingClientRect();
    const x = Math.floor((event.clientX - rect.left) * cols / rect.width);
    const y = Math.floor((event.clientY - rect.top) * rows / rect.height);
    for (const [i,j,alpha] of [[0,0,.96],[-1,0,.23],[0,1,.16],[1,0,.12]]) {
      trail.set(`${x+i}:${y+j}`, {x:x+i, y:y+j, alpha, time:performance.now()});
    }
    if (!frame) frame = requestAnimationFrame(paint);
  }
  new ResizeObserver(draw).observe(canvas);
  narrow.addEventListener("change", draw);
  poster.addEventListener("pointermove", light);
  poster.addEventListener("pointerdown", light);
  draw();
})();
