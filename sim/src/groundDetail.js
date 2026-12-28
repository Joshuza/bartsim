// Fine detail on the open-air ground. Its colour map has 0.6 m to the pixel (pipeline/open_air_ground.py), so
// from the cab a verge was a smear of green and brown. This lays a drawn close-up over it: tufts of grass where
// the map is green or straw, stones where it is gravel or earth, grit and cracks where it is paved. The close-up
// is one small picture that repeats (pipeline/ground_tile.py), laid twice at two sizes and angles so the repeat
// does not show, and its mipmaps fade it out before it is finer than a pixel. It also frays the edges between
// the map's surfaces, which were soft bands a metre wide. The concrete trackbed of the aerials, one flat colour
// in its model, gets the paving as stains. No geometry changes.
import { DataTexture, RepeatWrapping, ShaderChunk, TextureLoader } from 'three';

const TILE_URL = '/sf/ground_tile.jpg';
const TILE_M = 2.56; // ground_tile.py TILE_M

// Which materials, how strongly the close-up shows on them, what pale bare ground is multiplied by, and whether
// all of it is paving. Other ground is sorted by its colour, and stained concrete is the colour of dry grass.
const GROUNDS = [
  // Streets and sidewalks have their own clean surfaces (street_surfaces.py): at full strength they looked like the bare earth beside them.
  { name: /^red_ground_near_street/, strength: 0.45, pale: 'vec3(1.0)', paved: 1 },
  { name: /^(red_ground_(near|far)|far_ground|ag_ortho|oa_bank_ground)/, strength: 1, pale: 'vec3(0.6, 0.62, 0.7)', paved: 0 },
  { name: /^(concrete_open|stn_lt_concrete)/, strength: 0.7, pale: 'vec3(1.0)', paved: 1 },
];

// Middle grey until the picture is in, which changes nothing.
const closeUp = { value: new DataTexture(new Uint8Array([128, 128, 128, 255]), 1, 1) };
closeUp.value.needsUpdate = true;
let asked = false;
function loadCloseUp() {
  if (asked || typeof document === 'undefined') return; // the tests have no page to load a picture into
  asked = true;
  new TextureLoader().load(
    TILE_URL,
    (texture) => {
      texture.wrapS = texture.wrapT = RepeatWrapping;
      texture.anisotropy = 8;
      closeUp.value = texture;
    },
    undefined,
    () => console.error(`groundDetail: ${TILE_URL} did not load, so the ground stays plain close up`),
  );
}

const DETAIL_GLSL = /* glsl */ `
  #define GROUND_FAR vec3(0.3, 0.34, 0.32) // what ground over 1.8 km off is multiplied by
  #define GROUND_TURNED mat2(0.8, -0.6, 0.6, 0.8) // so the two layers never line up
  #define GROUND_NEAR_M ${TILE_M.toFixed(2)} // the size of the two layers' picture on the ground, metres
  #define GROUND_WIDE_M ${(TILE_M * 5.3).toFixed(2)}
  varying vec2 vGroundM; // metres east and south, for the detail below
  varying float vGroundUpM; // its height
  uniform sampler2D groundCloseUp; // grass, gravel and paving, each -1 to 1 once the middle is taken off
  vec3 groundNear, groundWide;
  void readGround() {
    groundNear = 2.0 * texture2D(groundCloseUp, vGroundM / GROUND_NEAR_M).rgb - 1.0;
    groundWide = 2.0 * texture2D(groundCloseUp, GROUND_TURNED * vGroundM / GROUND_WIDE_M).rgb - 1.0;
  }
  // How much of GROUND_FAR ground gets that lies so far along the ground from the eye and so far below it. The shade stands
  // in front of the ground only where one looks along it: all of it up to 10 degrees (sine 0.17), none from 30 (sine 0.5).
  // Without the angle, the ground right under a camera high up was a bright disc.
  float farShare(float along, float above) {
    return smoothstep(250.0, 1800.0, along) * (1.0 - smoothstep(0.17, 0.5, above / max(sqrt(along * along + above * above), 1.0)));
  }
  vec3 groundDetail(vec3 colour) {
    float most = max(colour.g, 0.001);
    float green = smoothstep(0.02, 0.22, (colour.g - 0.5 * (colour.r + colour.b)) / most);
    // Dry grass is warm with nearly as much green as red. The rubber of a running track has a third of it, and is paving.
    float rubber = 1.0 - smoothstep(0.42, 0.6, colour.g / max(colour.r, 0.001));
    float straw = (1.0 - green) * (1.0 - rubber) * smoothstep(0.32, 0.52, (colour.r - colour.b) / max(colour.r, 0.001));
    float grass = (1.0 - GROUND_PAVED) * (green + straw);
    float paving = (1.0 - grass) * max(max(GROUND_PAVED, rubber), 1.0 - smoothstep(0.14, 0.17, colour.r)); // asphalt is the darkest of the bare grounds
    float stones = 1.0 - grass - paving;
    vec3 share = GROUND_STRENGTH * vec3(grass, stones, paving);
    float light = 1.0 + dot(share, vec3(0.95, 0.6, 0.35) * groundNear) + dot(share, vec3(0.6, 0.22, 0.3) * groundWide);
    // Grass is drier and yellower in some clumps than in others.
    vec3 dry = mix(vec3(1.0), vec3(1.3, 1.1, 0.72), green * 0.5 * smoothstep(-0.2, 0.5, groundWide.b));
    // Bare earth and paving: the map, lifted so that the grass reads right, left these a chalky
    // beige (189, 184, 158), where the Cab Cam has a grey (160, 151, 138) down to (129, 125, 118).
    float pale = (1.0 - green) * smoothstep(0.10, 0.34, dot(colour, vec3(0.2126, 0.7152, 0.0722)));
    vec3 paved = mix(vec3(1.0), GROUND_PALE, pale);
    // Far off, the trees, walls and shade too small to draw darken the ground: the hills of the Cab Cam
    // are (110, 125, 130) at 3 km, where the bare photo stood nearly white.
    vec3 distant = mix(vec3(1.0), GROUND_FAR, farShare(distance(vGroundM, cameraPosition.xz), cameraPosition.y - vGroundUpM));
    return colour * max(light, 0.25) * dry * paved * distant;
  }`;

// The colour map is read up to FRAY of its pixels to one side, as the close-up goes, so surfaces meet in tufts and stones.
const FRAY = 1.6;
const FRAYED_MAP = ShaderChunk.map_fragment.replace('vMapUv', `vMapUv + ${FRAY} * vec2( groundNear.r + groundWide.b, groundNear.g + groundWide.r ) / vec2( textureSize( map, 0 ) )`);
if (!FRAYED_MAP.includes('groundNear')) console.error('groundDetail: three.js map_fragment changed; the surfaces of the ground will meet in soft bands');

/** The close-up as a uniform, for grass on something other than the ground (lawns.js), whose shader takes GRASS_GLSL. */
export const groundCloseUp = () => {
  loadCloseUp();
  return closeUp;
};
export const GRASS_GLSL = DETAIL_GLSL;

/** Give a model's ground materials their fine detail. @param {Iterable<import('three').Material>} materials */
export function addGroundDetail(materials) {
  loadCloseUp();
  for (const material of materials) {
    const ground = GROUNDS.find(({ name }) => name.test(material.name));
    if (!ground) continue;
    material.defines = { ...material.defines, GROUND_STRENGTH: ground.strength.toFixed(2), GROUND_PALE: ground.pale, GROUND_PAVED: ground.paved.toFixed(1) };
    material.onBeforeCompile = (shader) => {
      shader.uniforms.groundCloseUp = closeUp;
      shader.vertexShader = `varying vec2 vGroundM;\nvarying float vGroundUpM;\n${shader.vertexShader}`.replace('#include <project_vertex>', '#include <project_vertex>\n\tvGroundM = ( modelMatrix * vec4( transformed, 1.0 ) ).xz;\n\tvGroundUpM = ( modelMatrix * vec4( transformed, 1.0 ) ).y;');
      shader.fragmentShader = `${DETAIL_GLSL}\n${shader.fragmentShader}`
        .replace('#include <map_fragment>', `readGround();\n${FRAYED_MAP}`)
        .replace('#include <color_fragment>', '#include <color_fragment>\n\tdiffuseColor.rgb = groundDetail( diffuseColor.rgb );');
    };
    material.customProgramCacheKey = () => 'ground detail';
    material.needsUpdate = true;
  }
}
