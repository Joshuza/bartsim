// The lawns behind the houses beside the track (blender/house_yards.py) are painted faces in the house walls' material: one flat
// mustard each, every triangle in its own shade, next to ground with real grass. They are told by their paint, which no
// wall comes near, and by facing up, and get the ground's own grass (groundDetail.js): its colours, its tufts and its even light.
// The yards of bare earth (house_yards.py EARTHS) were one flat tan each and get the ground's stones and dirt the same way.
import { GRASS_GLSL, groundCloseUp } from './groundDetail.js';

const WALLS = /^oa_facade_house/;
// Linear, as the painted ground's grass comes out (pipeline/open_air_ground.py CABCAM green and dry after MODELS.paintGain).
const GREEN = 'vec3( 0.075, 0.098, 0.042 )', DRY = 'vec3( 0.135, 0.125, 0.060 )';
const EARTH = 'vec3( 0.200, 0.165, 0.140 )'; // brown enough for groundDetail to give it stones and not dry grass

const LAWN_GLSL = /* glsl */ `
  varying float vLawnUp; // how far the face looks up, 1 for level ground
  // A lawn's paint is olive: blue under half of green, green about level with red (house_yards.py LAWNS). No wall paint is.
  bool isLawn( vec3 paint ) {
    return vLawnUp > 0.8 && paint.b < 0.5 * paint.g && paint.g > 0.85 * paint.r && paint.g < 1.35 * paint.r;
  }
  // Measured over all house models: the yards' tans lie in this window and next to no other face that looks up does.
  bool isEarth( vec3 paint ) {
    vec2 tint = paint.gb / max( paint.rg, vec2( 1e-4 ) );
    return vLawnUp > 0.8 && paint.r > 0.178 && paint.r < 0.30 && tint.x > 0.76 && tint.x < 0.83 && tint.y > 0.64 && tint.y < 0.745;
  }
  vec3 yard( vec3 paint, bool earth, vec2 dx, vec2 dy ) {
    groundNear = 2.0 * textureGrad( groundCloseUp, vGroundM / GROUND_NEAR_M, dx / GROUND_NEAR_M, dy / GROUND_NEAR_M ).rgb - 1.0;
    groundWide = 2.0 * textureGrad( groundCloseUp, GROUND_TURNED * vGroundM / GROUND_WIDE_M, GROUND_TURNED * dx / GROUND_WIDE_M, GROUND_TURNED * dy / GROUND_WIDE_M ).rgb - 1.0;
    return groundDetail( earth ? ${EARTH} * paint.r / 0.23 : mix( ${DRY}, ${GREEN}, smoothstep( 0.9, 1.15, paint.g / paint.r ) ) );
  }`;

/** Give the lawns and bare yards among the house walls the ground's grass and earth. @param {Iterable<import('three').Material>} materials */
export function addLawns(materials) {
  for (const material of materials) {
    if (!WALLS.test(material.name) || !material.vertexColors || material.defines?.LAWNS !== undefined) continue;
    material.defines = { ...material.defines, LAWNS: '', GROUND_STRENGTH: '1.0', GROUND_PALE: 'vec3( 1.0 )', GROUND_PAVED: '0.0' };
    const before = material.onBeforeCompile;
    const key = material.customProgramCacheKey;
    material.onBeforeCompile = (shader, renderer) => {
      before?.call(material, shader, renderer);
      shader.uniforms.groundCloseUp = groundCloseUp();
      shader.vertexShader = `varying vec2 vGroundM;\nvarying float vGroundUpM;\nvarying float vLawnUp;\n${shader.vertexShader}`.replace(
        '#include <project_vertex>',
        '#include <project_vertex>\n\tvGroundM = ( modelMatrix * vec4( transformed, 1.0 ) ).xz;\n\tvGroundUpM = ( modelMatrix * vec4( transformed, 1.0 ) ).y;\n\tvLawnUp = normalize( mat3( modelMatrix ) * objectNormal ).y;',
      );
      shader.fragmentShader = shader.fragmentShader
        .replace('#include <color_pars_fragment>', `#include <color_pars_fragment>\n${GRASS_GLSL}\n${LAWN_GLSL}`)
        .replace('#include <color_fragment>', '#include <color_fragment>\n\tvec2 lawnDx = dFdx( vGroundM ), lawnDy = dFdy( vGroundM );\n\tbool onEarth = isEarth( vColor.rgb ), onYard = onEarth || isLawn( vColor.rgb );\n\tif ( onYard ) diffuseColor.rgb = yard( vColor.rgb, onEarth, lawnDx, lawnDy );')
        .replace('#include <normal_fragment_maps>', '#include <normal_fragment_maps>\n\tif ( onYard ) normal = normalize( ( viewMatrix * vec4( 0.0, 1.0, 0.0, 0.0 ) ).xyz );');
      if (!shader.fragmentShader.includes('lawnDx') || !shader.fragmentShader.includes('if ( onYard ) normal')) console.error(`lawns: no place for the grass in ${material.name}`);
    };
    material.customProgramCacheKey = () => `${key?.call(material) ?? ''}lawns`;
    material.needsUpdate = true;
  }
}
