// The reel behind the main menu, cut from the trailer's takes: which takes, in what order, which part of
// each, and how it is encoded. scripts/reel.mjs filmed the earlier cut from scripts/reel-shots.mjs; these takes come
// from the trailer's filming (60 a second, 1920 x 1080 or 2560 x 1440, near lossless).
//
//   node scripts/reel-cut.mjs av1|hevc|h264 <takes folder> <out folder>   one encode, two passes, into <out>/reel_<codec>.mp4
//   node scripts/reel-cut.mjs poster <takes folder> <out folder>          the first frame as <out>/reel_poster.jpg
// Each encode reads the takes itself, so no joined master is kept on disk (one at 1440p was 230 MB even at CRF 10).
// Run each step on its own: together they take long.
import { spawnSync } from 'node:child_process';
import { renameSync, rmSync, statSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const FPS = 30;
const TAKE_FPS = 60;

// In film order. from and to are seconds of the take. held: a station or the cab. These come first, and behind the screens
// after the title only they play, so a first ride never waits over a view from outside the line (src/ui/reel.js HELD_S).
export const CUT = [
  { take: 'o4g_tail', from: 0.5, to: 4.5, held: true }, // Downtown Berkeley, the new train pulls away, about a third of the picture at first
  { take: 'v9b_cab_legacy', from: 0.5, to: 4.5, held: true }, // the legacy train's cab on the aerial in daylight
  { take: 'v6d_across', from: 1.0, to: 5.0, held: true }, // Powell St across the tracks, a train running in at the far end
  { take: 'v9c_cab_fotf', from: 0.5, to: 4.5, held: true }, // the new train's cab in daylight
  { take: 'm3f_blue_macarthur', from: 0, to: 4.0, held: true }, // MacArthur at blue hour, the new train running in (after 4.1 s it is too near)
  { take: 'v1k_legacy', from: 1.0, to: 4.0 }, // the legacy train's sloped cab end on the El Cerrito aerial, under cloud
  { take: 'v1k_fotf', from: 1.0, to: 4.0 }, // then the new train's, from the other side of the track
  { take: 'v3b_bird2', from: 0.5, to: 5.8 }, // from above, the train between the freeway's lanes
  { take: 'v8b_cab_tube', from: 0.5, to: 4.5 }, // the new train's cab in the Transbay Tube
  { take: 'm2g_dusk_ashby', from: 0.3, to: 5.5 }, // dusk at Ashby, a train passing
  { take: 'sfo_e', from: 0.2, to: 4.5 }, // SFO Airport from above, before the AirTrain ramp covers the train
  { take: 'c4b_orbit', from: 0.8, to: 4.3 }, // the camera circles the new train on the aerial; its end runs into the first clip
];

const frames = ({ from, to }) => Math.round((to - from) * FPS);
/** The held head's length in frames at 30 a second (src/ui/reel.js HELD_S). */
export const HELD_FRAMES = CUT.filter((part) => part.held).reduce((sum, part) => sum + frames(part), 0);
export const SECONDS = CUT.reduce((sum, part) => sum + frames(part), 0) / FPS;

// The AV1 and HEVC films are 1440p, so the film stays sharp when a large high-density screen draws it up (1080p
// drawn up 1.8 times looked soft, at 13 MB per 40 s 1440p scored VMAF 95 against 89). H.264, for browsers that have
// neither, stays 1080p. Rates chosen in a sweep, then lowered so that no file is larger than those of the earlier 42.4 s
// cut. On the same frames each scores under 2 VMAF below the old rate (H.264 at 2380k scored 2.2 below, so 2450k). SVT preset 4 and x264 slower keep the encode short
// (at SVT 3 a 45 s cut took 20 minutes); in the sweep preset 4 scored 0.9 VMAF below 3.
const ENCODES = {
  av1: { size: 1440, args: ['-c:v', 'libsvtav1', '-preset', '4', '-svtav1-params', 'tune=0:enable-variance-boost=1:scd=1:lp=6', '-g', '600', '-b:v', '2300k'] },
  // x265 medium: at slow one pass of the 45 s cut took 17 minutes, so the two passes outran the 25-minute small slot.
  hevc: { size: 1440, x265: 'aq-mode=3:keyint=600', args: ['-c:v', 'libx265', '-preset', 'medium', '-tag:v', 'hvc1', '-b:v', '2450k'] },
  h264: { size: 1080, args: ['-c:v', 'libx264', '-preset', 'slower', '-profile:v', 'high', '-level', '4.0', '-x264-params', 'aq-mode=3:bframes=5:keyint=600', '-b:v', '2450k'] },
};
const WIDTH = { 1440: 2560, 1080: 1920 };

/** Run ffmpeg, or stop with what it said. */
function ffmpeg(...parts) {
  const { status, stderr } = spawnSync('ffmpeg', ['-y', '-loglevel', 'error', ...parts], { encoding: 'utf8' });
  if (status) throw new Error(`ffmpeg: ${stderr}`);
}

/**
 * The takes joined at 30 a second and one size, as ffmpeg inputs and a filter graph whose output is [v]. Every second
 * 60-a-second frame is kept as it is. The mean of two sharp frames is a double exposure, not motion blur: fast shots
 * showed every edge twice.
 */
function joined(takes, size) {
  const chains = CUT.map(({ from, to }, i) => {
    const [first, last] = [Math.round(from * TAKE_FPS), Math.round(to * TAKE_FPS)];
    return `[${i}:v]trim=start_frame=${first}:end_frame=${last},setpts=PTS-STARTPTS,select='not(mod(n\\,2))',`
      + `scale=${WIDTH[size]}:${size}:flags=lanczos,setsar=1[p${i}]`;
  });
  const join = `${CUT.map((_, i) => `[p${i}]`).join('')}concat=n=${CUT.length}:v=1:a=0,setpts=N/${FPS}/TB,format=yuv420p[v]`;
  const inputs = CUT.flatMap(({ take }) => ['-i', `${takes}/${take}.mkv`]);
  return [...inputs, '-filter_complex', [...chains, join].join(';'), '-map', '[v]', '-r', String(FPS)];
}

function encode(codec, takes, out) {
  const { size, args, x265 } = ENCODES[codec];
  const input = [...joined(takes, size), '-an', ...args];
  const log = `${out}/${codec}_pass`;
  const pass = (n) => (x265 ? ['-x265-params', `${x265}:pass=${n}:stats=${log}.stats:log-level=error`] : ['-pass', String(n), '-passlogfile', log]);
  const part = `${out}/reel_${codec}.part.mp4`;
  ffmpeg(...input, ...pass(1), '-f', 'null', '/dev/null');
  ffmpeg(...input, ...pass(2), '-movflags', '+faststart', part);
  renameSync(part, `${out}/reel_${codec}.mp4`);
  for (const ending of ['-0.log', '-0.log.mbtree', '.stats', '.stats.cutree']) rmSync(log + ending, { force: true });
  console.log(`${out}/reel_${codec}.mp4: ${(statSync(`${out}/reel_${codec}.mp4`).size / 1e6).toFixed(2)} MB, ${SECONDS} s, held head ${HELD_FRAMES} frames`);
}

/** The still the menu shows before the film plays: its first frame, at the size the old one had. */
function poster(takes, out) {
  ffmpeg(...joined(takes, 1080), '-frames:v', '1', '-q:v', '3', `${out}/reel_poster.jpg`);
  console.log(`${out}/reel_poster.jpg: ${(statSync(`${out}/reel_poster.jpg`).size / 1e3).toFixed(0)} KB`);
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [step, takes, out] = process.argv.slice(2);
  if (!takes || !out) throw new Error('Use: node scripts/reel-cut.mjs av1|hevc|h264|poster <takes folder> <out folder>');
  if (step in ENCODES) encode(step, takes, out);
  else if (step === 'poster') poster(takes, out);
  else throw new Error(`No step ${step}: av1, hevc, h264 or poster`);
}
