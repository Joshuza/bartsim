// How Safari plays a looping recording (WebKit's AudioBufferSourceNode), so node can hear a join. Two things in it make a loop tick: a loop end between two samples plays
// one sample more, in Chrome too, and a loop played faster or slower reads the sample just past its end, not the one it jumps back to.

/** @returns {Float32Array} a source's sound from `offsetS`, at `speed` times its own, one number a sample */
export function playLoop({ buffer, loopStart, loopEnd }, { offsetS, seconds, speed = 1 }) {
  const data = buffer.getChannelData(0);
  const end = Math.min(loopEnd * buffer.sampleRate, data.length);
  const length = end - loopStart * buffer.sampleRate;
  let at = Math.round(offsetS * buffer.sampleRate);
  return Float32Array.from({ length: Math.round(seconds * buffer.sampleRate) }, () => {
    const i = Math.floor(at);
    const next = i + 1 < data.length ? i + 1 : Math.floor(i + 1 - length);
    const sample = data[i] + (data[next] - data[i]) * (at - i);
    at += speed;
    if (at >= end) at -= length;
    return sample;
  });
}

const DB = (x) => 20 * Math.log10(x + 1e-9);

/**
 * How sharply a loop bends as it jumps back, against the sharpest it bends anywhere else within half a second (dB): a
 * tick is a bend of the wave that the sound itself never has.
 * @returns {{join: number, usual: number, most: number}}
 */
export function joinOf(source, speed = 1) {
  const rate = source.buffer.sampleRate;
  const lead = Math.min(0.5, (source.loopEnd - source.loopStart) * 0.9);
  const sound = playLoop(source, { offsetS: source.loopEnd - lead, seconds: lead / speed + Math.min(0.5, lead), speed });
  const [window, joinAt] = [Math.round(0.003 * rate), Math.round((lead / speed) * rate)];
  const bend = (from) => {
    let most = 0;
    for (let i = from; i < from + 2 * window; i++) most = Math.max(most, Math.abs(sound[i + 2] - 4 * sound[i + 1] + 6 * sound[i] - 4 * sound[i - 1] + sound[i - 2]));
    return most;
  };
  const rest = [];
  for (let i = window; i < sound.length - 3 * window; i += 2 * window) if (Math.abs(i + window - joinAt) > 3 * window) rest.push(bend(i));
  rest.sort((a, b) => a - b);
  return { join: DB(bend(joinAt - window)), usual: DB(rest[rest.length >> 1]), most: DB(rest.at(-1)) };
}
