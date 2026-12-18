export default {
  template: `<div class="nk-poster" @pointermove="light" @pointerdown="wave">
    <canvas ref="surface" aria-hidden="true"></canvas>
    <div role="heading" aria-level="1">{{label}}</div>
  </div>`,
  props: {label: String, accent: String},
  mounted() {
    this.ctx = this.$refs.surface.getContext('2d');
    this.reduced = matchMedia('(prefers-reduced-motion: reduce)');
    this.reduced.addEventListener('change', this.draw);
    this.observer = new ResizeObserver(this.draw);
    this.observer.observe(this.$refs.surface);
    this.draw();
  },
  beforeUnmount() {
    this.observer.disconnect();
    this.reduced.removeEventListener('change', this.draw);
    cancelAnimationFrame(this.frame);
  },
  methods: {
    draw() {
      cancelAnimationFrame(this.frame);
      this.frame = null;
      const c = this.$refs.surface;
      if (!this.ctx || !c.clientWidth || !c.clientHeight) return;
      const scale = Math.min(2, devicePixelRatio);
      c.width = Math.min(2560, Math.round(c.clientWidth * scale));
      c.height = Math.min(1024, Math.round(c.clientHeight * scale));
      this.cols = Math.max(10, Math.min(64, Math.round(c.clientWidth / 15)));
      this.rows = Math.max(8, Math.min(32, Math.round(c.clientHeight / 15)));
      this.tiles = [];
      for (let x = 0; x < this.cols; x++) {
        const fraction = x / this.cols;
        const top = Math.floor(this.rows * (.94 - .81 * fraction ** 2));
        for (let y = Math.max(0, top - 2); y < this.rows; y++) {
          const hash = (x * 37 + y * 17 + x * y * 7) % 13;
          if (y < top && (hash > 2 || fraction < .55)) continue;
          if (y === top && hash < 4) continue;
          this.tiles.push({x, y, at: -Infinity});
        }
      }
      this.paint(performance.now());
    },
    light(e) { this.pulse(e, false); },
    wave(e) { this.pulse(e, true); },
    pulse(e, wave) {
      if (!this.tiles || this.reduced.matches) return;
      const rect = this.$refs.surface.getBoundingClientRect();
      const x = (e.clientX - rect.left) * this.cols / rect.width;
      const y = (e.clientY - rect.top) * this.rows / rect.height;
      const now = performance.now();
      for (const tile of this.tiles) {
        const d = Math.hypot(tile.x + .5 - x, tile.y + .5 - y);
        if (wave || d < 1.65) tile.at = now + (wave ? d * 14 : 0);
      }
      if (!this.frame) this.frame = requestAnimationFrame(this.paint);
    },
    paint(now) {
      const {width, height} = this.$refs.surface;
      const dx = width / this.cols, dy = height / this.rows;
      const ctx = this.ctx;
      let active = false;
      ctx.clearRect(0, 0, width, height);
      for (const {x, y, at} of this.tiles) {
        const left = Math.round(x * dx), top = Math.round(y * dy);
        const w = Math.round((x + 1) * dx) - left, h = Math.round((y + 1) * dy) - top;
        ctx.fillStyle = '#1c1d21';
        ctx.fillRect(left, top, w, h);
        const age = now - at;
        if (age >= 520) continue;
        active = true;
        if (age < 0) continue;
        ctx.globalAlpha = 1 - age / 520;
        ctx.fillStyle = this.accent;
        ctx.fillRect(left, top, w, h);
        ctx.globalAlpha = 1;
      }
      this.frame = active ? requestAnimationFrame(this.paint) : null;
    }
  }
};
