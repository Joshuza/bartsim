// Trees and cars change to a lighter model once they stand far enough off (treeLevels.js, traffic.js). Changed in one
// frame, the outline jumps, and from the cab at speed a tree or a car seems to update itself as it goes by.
// So across a band either side of each switch distance both models are drawn, each leaving out its share of the
// pixels in one even scatter: the nearer model's share falls as the farther one's rises, and every pixel is drawn
// by exactly one of them. Game engines blend detail levels this way (Unity's LOD Group "Cross Fade",
// https://docs.unity3d.com/Manual/class-LODGroup.html). Here it goes by distance alone, so it needs no memory of
// earlier frames, and a car or tree passed at 70 mph takes about half a second to cross a band.

/** The band either side of a switch distance, as a share of that distance: 59.5 to 80.5 m round a tree's 70 m switch. */
export const BAND = 0.15;

/**
 * The model to draw at `distance`, with switches at `edges` (metres, rising), and how far into the band toward the
 * next model it is, 0 to 1. @returns {[number, number]} [level, share]
 */
export function levelAndShare(distance, edges) {
  for (let i = 0; i < edges.length; i++) {
    const from = edges[i] * (1 - BAND);
    if (distance < from) return [i, 0];
    const to = edges[i] * (1 + BAND);
    if (distance < to) return [i, (distance - from) / (to - from)];
  }
  return [edges.length, 0];
}

// A copy's fade, one number per copy: 0 draws all of it; a share s > 0 draws only the pixels whose scatter is under s
// (the farther model coming in); -s draws the rest (the nearer model going out).

/** Jimenez's interleaved gradient noise (SIGGRAPH 2014, "Next Generation Post Processing in Call of Duty"): 0 to 1, evenly scattered. */
export const SCATTER = 'fract( 52.9829189 * fract( dot( gl_FragCoord.xy, vec2( 0.06711056, 0.00583715 ) ) ) )';

/** GLSL: whether a pixel with this scatter is left out of a copy with this fade. */
export const leftOut = (fade, scatter) => `( ${fade} > 0.0 ? ${scatter} >= ${fade} : ${scatter} < -${fade} )`;

/**
 * A copy's fade as it nears `reach`, past which it is not drawn: 0 (all of it) until the last BAND of the reach, then less
 * of it the nearer the edge, so a car does not come into the picture whole where its reach ends.
 */
export function outFade(distance, reach) {
  const share = (reach - distance) / (reach * BAND);
  return share >= 1 ? 0 : Math.max(share, Number.EPSILON); // 0 would draw all of it
}

/** The same in JavaScript, for the tests. */
export const isLeftOut = (fade, scatter) => (fade > 0 ? scatter >= fade : scatter < -fade);

function swap(source, find, replacement) {
  if (!source.includes(find)) throw new Error(`three.js changed its shaders: the cross-fade needs a new place for ${find}`);
  return source.replace(find, replacement);
}

/** Let a material's copies fade by the per-copy attribute `fade` (an InstancedBufferAttribute of one number). */
export function fadeCopies(material) {
  if (material.userData.fades) return;
  material.userData.fades = true;
  const before = material.onBeforeCompile;
  const key = material.customProgramCacheKey();
  material.customProgramCacheKey = () => `${key} crossFade`;
  material.onBeforeCompile = (shader, renderer) => {
    before.call(material, shader, renderer);
    shader.vertexShader = `attribute float fade;\nvarying float vFade;\n${swap(shader.vertexShader, '#include <begin_vertex>', '#include <begin_vertex>\nvFade = fade;')}`;
    shader.fragmentShader = `varying float vFade;\n${swap(shader.fragmentShader, '#include <clipping_planes_fragment>', `#include <clipping_planes_fragment>\nif ( ${leftOut('vFade', SCATTER)} ) discard;`)}`;
  };
}
