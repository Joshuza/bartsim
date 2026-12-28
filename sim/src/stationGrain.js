// Wear on a station's surfaces. A pale wall, ceiling or floor drew as one flat colour, white card where the real
// one is patchy paint or concrete. That held for walls with a picture of their own too: Powell's white panels have one,
// but it varies by 4 levels in 255. This lays one drawn picture of wear over every lit surface but pictures, signs and
// glass (pipeline/station_grain.py): patches and runs down a wall, soot on a ceiling, scuffs and specks on a floor. It
// goes by the place in the world and the way the surface faces, since the models' own UVs are in no common scale, and it
// shows in full on pale surfaces and hardly at all on dark ones. No geometry or model changes.
import { DataTexture, RepeatWrapping, TextureLoader } from 'three';

const GRAIN_URL = '/sf/station_grain.jpg';
const GRAIN_M = 4.0; // station_grain.py TILE_M
// How far the light moves for the picture's full swing (-1 to 1) on a pale surface. The picture's own spread is about a
// third of that, so a typical patch is 13 % lighter or darker. ASSUMED, judged against the walk-through stills.
const GRAIN_STRENGTH = 0.4;
// Ceilings and floors take this part of it. In full, soot and patches lay as dark clouds over the smooth concrete of Colma, Millbrae
// and the airport, and repeated every 4 m (photos of all three on Commons, 2018 to 2026).
const CEILING_SHARE = 0.35;
const FLOOR_SHARE = 0.6;
// The painted panels of the track walls at 12th and 19th Street are clean in the photos (Commons, November 2025 and April 2024),
// where the full wear drew dark clouds and runs on them.
const KEPT_CLEAN = /^stn_wall_white/;
const CLEAN_STRENGTH = 0.08;
// What is never worn this way: glass, light, sky, signs and the like, the rails, and columns the photos show smooth and clean; and the pictures with words or
// drawings on them (posters, maps, symbols, notices, art), which are kept clean and would show a smudge across a picture.
// Steel is spared by its name too: baked steel is often given little metalness, and worn it read as marble. Rust is patchy.
const NOT_WORN = /glass|lamp|light|tube|sky|window|panes?(?![a-z])|(^|_)led|sign|plate|screen|decal|water|mirror|rail|chrome|stainless|steel(?!_rust)|escalator_(?:side|ends)|column_smooth/i;
const METAL = 0.5; // from this metalness on it is bare metal, which has no patches of paint or concrete: a steel lift door looked poured
const PICTURE = /advert|poster|print|map|symbol|picture|mural|wall_art|notice|board(?!_formed)|arrow|warning|way_|view|pylon_mark/i;

// Middle grey until the picture is in, which changes nothing.
const grain = { value: new DataTexture(new Uint8Array([128, 128, 128, 255]), 1, 1) };
grain.value.needsUpdate = true;
let asked = false;
function loadGrain() {
  if (asked || typeof document === 'undefined') return; // the tests have no page to load a picture into
  asked = true;
  new TextureLoader().load(
    GRAIN_URL,
    (texture) => {
      texture.wrapS = texture.wrapT = RepeatWrapping;
      texture.anisotropy = 8;
      grain.value = texture;
    },
    undefined,
    () => console.error(`stationGrain: ${GRAIN_URL} did not load, so plain station surfaces stay flat`),
  );
}

const GRAIN_GLSL = /* glsl */ `
  varying vec3 vGrainAt; // the point in the world, metres
  varying vec3 vGrainUp; // which way the surface faces
  uniform sampler2D stationGrain; // red walls, green ceilings, blue floors, each about middle grey
  vec3 stationWear(vec3 colour) {
    vec3 up = normalize(vGrainUp);
    vec3 across = abs(up);
    bool level = across.y > 0.7;
    // A wall is read with height down the picture, so its runs hang straight; floors and ceilings from above.
    vec2 at = level ? vGrainAt.xz : vec2(across.x > across.z ? vGrainAt.z : vGrainAt.x, vGrainAt.y);
    vec3 wear = 2.0 * texture2D(stationGrain, at / ${GRAIN_M.toFixed(1)}).rgb - 1.0;
    float swing = level ? (up.y > 0.0 ? ${FLOOR_SHARE.toFixed(2)} * wear.b : ${CEILING_SHARE.toFixed(2)} * wear.g) : wear.r;
    float pale = smoothstep(0.10, 0.35, dot(colour, vec3(0.2126, 0.7152, 0.0722)));
    return colour * clamp(1.0 + STATION_GRAIN * pale * swing, 0.6, 1.25);
  }`;

/** Whether a station material wears: lit, opaque, with no glow of its own, and not glass, a sign, a picture or bare metal. */
export function wears(material) {
  if (!material?.isMeshStandardMaterial || material.transparent || material.emissiveMap || material.metalness >= METAL) return false;
  if (material.emissive && Math.max(material.emissive.r, material.emissive.g, material.emissive.b) > 0.01) return false;
  const name = material.name ?? '';
  return !NOT_WORN.test(name) && !PICTURE.test(name);
}

/** Lay the wear over a station model's plain surfaces. @param {Iterable<import('three').Material>} materials */
export function addStationGrain(materials) {
  loadGrain();
  for (const material of materials) {
    if (!wears(material) || material.defines?.STATION_GRAIN) continue;
    material.defines = { ...material.defines, STATION_GRAIN: (KEPT_CLEAN.test(material.name) ? CLEAN_STRENGTH : GRAIN_STRENGTH).toFixed(2) };
    const before = material.onBeforeCompile;
    const key = material.customProgramCacheKey;
    material.onBeforeCompile = (shader, renderer) => {
      before?.call(material, shader, renderer);
      shader.uniforms.stationGrain = grain;
      shader.vertexShader = `varying vec3 vGrainAt;\nvarying vec3 vGrainUp;\n${shader.vertexShader}`.replace(
        '#include <project_vertex>',
        '#include <project_vertex>\n\tvGrainAt = ( modelMatrix * vec4( transformed, 1.0 ) ).xyz;\n\tvGrainUp = mat3( modelMatrix ) * objectNormal;',
      );
      shader.fragmentShader = `${GRAIN_GLSL}\n${shader.fragmentShader}`.replace(
        '#include <color_fragment>',
        '#include <color_fragment>\n\tdiffuseColor.rgb = stationWear( diffuseColor.rgb );',
      );
    };
    material.customProgramCacheKey = () => `${key?.call(material) ?? ''}station grain`;
    material.needsUpdate = true;
  }
}
