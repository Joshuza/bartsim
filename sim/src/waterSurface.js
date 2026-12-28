// The Bay as seen from far off. The water is one material in sf/ground_red/water.glb
// (blender/build_red_ground.py): a dark body under a mirror of the sky, with one wave picture that repeats every
// 64 m. From a high camera at West Oakland it was a band nearly as white as the horizon (sRGB 210 to 220 against the
// sky's 225), whiter than the land beside it. A flat mirror seen at a few degrees reflects the haze right at the
// horizon, and at that angle a mirror returns nearly all the light. Real water is not flat. Its waves tilt toward the
// eye and show sky from higher up, which is bluer, and their backs hide part of the mirror. In a light breeze (5 m/s)
// the waves' slopes spread by about 0.17 (Cox and Munk, "Measurement of the roughness of the sea surface from photographs
// of the sun's glitter", JOSA 44, 1954), so the faces the eye sees lean about 10 degrees toward it: the sky they show
// lies about 17 degrees up, and they meet the eye at about 77 degrees, where a mirror returns about 0.3. A photo of the
// Oakland Estuary on a clear day agrees: the far water is about 45% as bright as the sky at the horizon, and bluer.
// Three changes here:
//   1. the sky is read from at least MIN_UP above the horizon, as the wave faces turned to the eye would show it;
//   2. the mirror returns at most MIRROR_MOST of the light, however flat the angle;
//   3. the waves are read at two sizes and angles so their repeat does not show, and fade with distance, where a
//      pixel covers many waves and a sharp normal only twinkles.
// The sun's own glint stays as three.js draws it. Cranes and ships are not mirrored: that needs a second view of the
// scene each frame.
import { ShaderChunk } from 'three';

const WATER = /^bay_water$/;
const MIN_UP = 0.3; // sine of 17.5 degrees: the lowest sky a wave face shows the eye
const MIRROR_MOST = 0.3;
const WAVES_FADE_M = [120, 1500]; // full waves up to the first, WAVES_FAR of them past the second
const WAVES_FAR = 0.25;
const SECOND_SIZE = 0.37; // the second reading of the waves is this much larger, and turned

const NORMAL_READ = 'vec3 mapN = texture2D( normalMap, vNormalMapUv ).xyz * 2.0 - 1.0;';
const WAVES = ShaderChunk.normal_fragment_maps.replace(NORMAL_READ, /* glsl */ `
	vec3 mapN = ( texture2D( normalMap, vNormalMapUv ).xyz + texture2D( normalMap, mat2( 0.8, -0.6, 0.6, 0.8 ) * vNormalMapUv * ${SECOND_SIZE.toFixed(2)} ).xyz ) - 1.0;
	mapN.xy *= mix( 1.0, ${WAVES_FAR.toFixed(2)}, smoothstep( ${WAVES_FADE_M[0].toFixed(1)}, ${WAVES_FADE_M[1].toFixed(1)}, length( vViewPosition ) ) );`);
if (!WAVES.includes('vNormalMapUv * ')) console.error('waterSurface: three.js normal_fragment_maps changed; the Bay keeps one size of waves');

const MIRROR = /* glsl */ `
	#ifdef USE_ENVMAP
	{
		vec3 waterUp = normalize( ( viewMatrix * vec4( 0.0, 1.0, 0.0, 0.0 ) ).xyz );
		vec3 seen = reflect( - geometryViewDir, normal );
		seen = normalize( seen + waterUp * max( 0.0, ${MIN_UP.toFixed(2)} - dot( seen, waterUp ) ) );
		float mirror = min( 0.02 + 0.98 * pow( 1.0 - saturate( dot( normal, geometryViewDir ) ), 5.0 ), ${MIRROR_MOST.toFixed(2)} );
		vec3 sky = getIBLRadiance( geometryViewDir, normalize( geometryViewDir + seen ), 0.05 );
		outgoingLight = reflectedLight.directDiffuse + reflectedLight.indirectDiffuse + reflectedLight.directSpecular + mirror * sky;
	}
	#endif`;

/** Give the Bay's water its waves and its mirror. @param {Iterable<import('three').Material>} materials */
export function addWaterSurface(materials) {
  for (const material of materials) {
    if (!WATER.test(material.name)) continue;
    material.onBeforeCompile = (shader) => {
      shader.fragmentShader = shader.fragmentShader
        .replace('#include <normal_fragment_maps>', WAVES)
        .replace('#include <opaque_fragment>', `${MIRROR}\n\t#include <opaque_fragment>`);
    };
    material.customProgramCacheKey = () => 'bay water';
    material.needsUpdate = true;
  }
}
