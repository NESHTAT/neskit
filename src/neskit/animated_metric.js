export default {
  template: `<div class="nk-tally">
    <span>{{label}}</span>
    <strong aria-hidden="true">{{shown}}</strong>
    <span role="status" class="sr-only">{{label}}: {{amount}}</span>
  </div>`,
  props: {label: String, amount: String, duration: Number},
  data() { return {shown: this.amount}; },
  mounted() {
    this.reduced = matchMedia('(prefers-reduced-motion: reduce)');
    this.reduced.addEventListener('change', this.finish);
  },
  beforeUnmount() {
    this.reduced.removeEventListener('change', this.finish);
    cancelAnimationFrame(this.frame);
  },
  methods: {
    finish() {
      cancelAnimationFrame(this.frame);
      this.shown = this.amount;
    }
  },
  watch: {
    amount(next) {
      cancelAnimationFrame(this.frame);
      const start = Number(this.shown), end = Number(next);
      if (this.reduced.matches || !Number.isSafeInteger(start) ||
          !Number.isSafeInteger(end) || start === end) return this.finish();
      const at = performance.now();
      const tick = now => {
        const t = Math.max(0, (now - at) / this.duration);
        if (t >= 1) return this.finish();
        this.shown = String(Math.round(end + (start - end) * (1 - t) ** 3));
        this.frame = requestAnimationFrame(tick);
      };
      this.frame = requestAnimationFrame(tick);
    }
  }
};
