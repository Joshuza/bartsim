// A stand-in for the browser's Web Audio, for the sound tests (passing.test.js, hitches.test.js): nodes that know what they
// are joined to, and levels worked out at any moment as the specification says, so a test can read what would be heard.

class Param {
  constructor(context, value) {
    Object.assign(this, { context, base: value, events: [] });
  }
  #add(event) {
    // As in a browser: nothing else may be asked of a parameter while a curve runs on it.
    if (this.curve && event.t > this.curve[0] && event.t < this.curve[1]) throw new Error('NotSupportedError: overlaps setValueCurveAtTime');
    if (event.v > (this.maxValue ?? Infinity)) this.context.overLimit.push(event.v);
    // What is over is folded into one value, so a long test stays quick. As in a browser, a time already past means now.
    const now = this.context.heardTime;
    const at = { ...event, t: Math.max(event.t, now) };
    const value = this.at(now);
    const running = this.events.findLast((e) => e.t <= now);
    const coming = this.events.filter((e) => e.t > now);
    this.base = value;
    this.events = running?.kind === 'target' ? [{ ...running, t: now }, ...coming] : coming[0]?.kind === 'ramp' ? [{ kind: 'set', v: value, t: now }, ...coming] : coming;
    const after = this.events.findIndex((e) => e.t > at.t);
    this.events.splice(after < 0 ? this.events.length : after, 0, at);
    return this;
  }
  setValueAtTime(v, t) {
    return this.#add({ kind: 'set', v, t });
  }
  linearRampToValueAtTime(v, t) {
    return this.#add({ kind: 'ramp', v, t });
  }
  setTargetAtTime(v, t, tau) {
    return this.#add({ kind: 'target', v, t, tau });
  }
  setValueCurveAtTime(values, t, seconds) {
    const from = Math.max(t, this.context.heardTime);
    if (this.events.some((e) => e.t > from && e.t < from + seconds)) throw new Error('NotSupportedError: a curve over other events');
    this.setValueAtTime(values[0], from);
    for (let i = 1; i < values.length; i++) this.linearRampToValueAtTime(values[i], from + (i * seconds) / (values.length - 1));
    this.curve = [from, from + seconds];
    return this;
  }
  cancelScheduledValues(t) {
    const from = Math.max(t, this.context.heardTime);
    this.events = this.events.filter((e) => e.t < from);
    return this;
  }
  /** The value at t. */
  at(t) {
    let value = this.base;
    let from = 0; // when `value` was set or reached
    let glide = null;
    const now = (u) => (glide ? glide.v + (glide.v0 - glide.v) * Math.exp(-(u - glide.t) / glide.tau) : value);
    for (const e of this.events) {
      if (e.kind === 'ramp') {
        const v0 = now(from);
        if (e.t > t) return t <= from ? v0 : v0 + ((e.v - v0) * (t - from)) / (e.t - from);
        [value, from, glide] = [e.v, e.t, null];
      } else if (e.t > t) break;
      else if (e.kind === 'set') [value, from, glide] = [e.v, e.t, null];
      else [glide, from] = [{ v: e.v, v0: now(e.t), t: e.t, tau: e.tau }, e.t];
    }
    return now(t);
  }
  get value() {
    return this.at(this.context.heardTime);
  }
  set value(v) {
    if (v > (this.maxValue ?? Infinity)) this.context.overLimit.push(v);
    if (!this.events.length) this.base = v;
    this.setValueAtTime(v, this.context.currentTime);
  }
}

export class FakeContext {
  /** Where the sound has got to. */
  heardTime = 0;
  /** How far behind that the page is: a held frame reads the time, and what it asks for takes effect only when it ends. */
  lateS = 0;
  get currentTime() {
    return this.heardTime - this.lateS;
  }
  sampleRate = 48000;
  state = 'running';
  /** Values asked for above what a parameter can hold: a browser logs a warning for each. */
  overLimit = [];
  /** Every source started and not yet over. */
  sources = new Set();
  destination = this.#node('destination');

  #node(kind, params = {}) {
    const to = new Set();
    const node = { kind, to, connect: (next) => (to.add(next), next), disconnect: (next) => (next ? to.delete(next) : to.clear()) };
    for (const [name, value] of Object.entries(params)) node[name] = new Param(this, value);
    return node;
  }
  createGain() {
    return this.#node('gain', { gain: 1 });
  }
  createBiquadFilter() {
    const filter = this.#node('filter', { frequency: 350, gain: 0, Q: 1 });
    filter.frequency.maxValue = this.sampleRate / 2;
    return filter;
  }
  createStereoPanner() {
    return this.#node('pan', { pan: 0 });
  }
  createBufferSource() {
    const source = Object.assign(this.#node('source', { playbackRate: 1 }), { loop: false, until: Infinity });
    source.start = (when = 0, offset = 0) => {
      source.from = Math.max(when, this.heardTime);
      if (!source.loop) source.until = source.from + source.buffer.duration - offset;
      this.sources.add(source);
    };
    source.stop = (when = 0) => (source.until = Math.min(source.until, Math.max(when, this.heardTime)));
    return source;
  }
  advance(seconds) {
    this.heardTime += seconds;
    for (const source of this.sources) {
      if (source.until > this.heardTime) continue;
      this.sources.delete(source);
      source.onended?.();
    }
  }
  /** The gain from a node to the speakers, over every way there. */
  gainFrom(node) {
    let sum = node === this.destination ? 1 : 0;
    for (const next of node.to) sum += (next.gain && next.kind === 'gain' ? next.gain.value : 1) * this.gainFrom(next);
    return sum;
  }
  /** How loud everything playing is at the speakers, its recordings taken as equally loud. */
  get heard() {
    return [...this.sources].reduce((sum, source) => sum + this.gainFrom(source), 0);
  }
}

/** A recording: a steady 100 Hz tone. */
export function recording(seconds, sampleRate = 48000) {
  const samples = Float32Array.from({ length: seconds * sampleRate }, (_, i) => Math.sin((2 * Math.PI * 100 * i) / sampleRate));
  return { duration: seconds, length: samples.length, sampleRate, numberOfChannels: 1, getChannelData: () => samples };
}
