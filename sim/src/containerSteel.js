// The steel of the Port of Oakland's containers. blender/landmarks_west_port.py draws each one as a painted box
// with its doors, in the landmark material lm_container. A box has no room for its ribs: a 40 ft side has about
// 44 of them (corrugation pitch 278 mm on the usual ISO 668 dry box). So they are shaded here, from where the pixel
// lies along the wall, with no textures and no more triangles. Its paint also weathers: dust settles toward the
// bottom of every tier, rust runs down from the top rail in streaks, and no two boxes fade alike. All of it fades
// out with distance, before a rib is thinner than a pixel.

const STEEL = /^lm_container$/;
const PITCH_M = 0.278;
const RIB_TILT = 0.55; // how far a rib's face turns from the wall's
const FADE_PITCHES = [0.25, 0.6]; // ribs fade out between these many ribs to a pixel

const VERTEX = /* glsl */ `
	vSteelAt = ( modelMatrix * vec4( transformed, 1.0 ) ).xyz;
	vSteelUp = normalize( mat3( modelMatrix ) * objectNormal );`;

const PARS = /* glsl */ `
	varying vec3 vSteelAt; // world metres
	varying vec3 vSteelUp; // the face's world normal
	float steelHash( vec2 p ) { return fract( sin( dot( p, vec2( 127.1, 311.7 ) ) ) * 43758.5453 ); }
	float steelNoise( vec2 p ) {
		vec2 i = floor( p ), f = fract( p );
		f = f * f * ( 3.0 - 2.0 * f );
		return mix( mix( steelHash( i ), steelHash( i + vec2( 1.0, 0.0 ) ), f.x ), mix( steelHash( i + vec2( 0.0, 1.0 ) ), steelHash( i + 1.0 ), f.x ), f.y );
	}
	vec3 steelAlong; // along the wall, level
	float steelWall, steelRibs, steelU;
	void readSteel() {
		vec3 n = normalize( vSteelUp );
		steelWall = 1.0 - smoothstep( 0.5, 0.8, abs( n.y ) ); // walls and doors, not roofs
		steelAlong = normalize( vec3( - n.z, 0.0, n.x ) + 1e-5 );
		steelU = dot( vSteelAt, steelAlong ) / ${PITCH_M.toFixed(3)};
		steelRibs = steelWall * ( 1.0 - smoothstep( ${FADE_PITCHES[0].toFixed(2)}, ${FADE_PITCHES[1].toFixed(2)}, fwidth( steelU ) ) );
	}
	vec3 weathered( vec3 paint ) {
		float tier = fract( ( vSteelAt.y + 0.3 ) / 2.75 ); // 0 at the foot of a tier, 1 at its top rail
		float dust = 0.10 * ( 1.0 - smoothstep( 0.0, 0.45, tier ) ) * steelWall;
		float streak = steelNoise( vec2( steelU * 0.35, vSteelAt.y * 0.4 ) ) * steelNoise( vec2( steelU * 0.08, 7.0 ) );
		float rust = 0.22 * smoothstep( 0.35, 0.8, streak ) * smoothstep( 0.2, 0.95, tier ) * steelWall;
		float fade = 0.12 * ( steelNoise( vSteelAt.xz * 0.15 ) - 0.5 );
		vec3 shade = paint * ( 1.0 - 0.07 * steelRibs * cos( 6.2832 * steelU ) );
		shade = mix( shade, vec3( 0.20, 0.17, 0.13 ), dust );
		shade = mix( shade, vec3( 0.16, 0.06, 0.025 ), rust );
		return shade * ( 1.0 + fade );
	}`;

const NORMAL = /* glsl */ `
	normal = normalize( normal + ${RIB_TILT.toFixed(2)} * steelRibs * clamp( 1.6 * sin( 6.2832 * steelU ), -1.0, 1.0 ) * ( viewMatrix * vec4( steelAlong, 0.0 ) ).xyz );`;

/** Give the containers their ribs and weather. @param {Iterable<import('three').Material>} materials */
export function addContainerSteel(materials) {
  for (const material of materials) {
    if (!STEEL.test(material.name)) continue;
    material.onBeforeCompile = (shader) => {
      shader.vertexShader = `varying vec3 vSteelAt;\nvarying vec3 vSteelUp;\n${shader.vertexShader}`.replace('#include <project_vertex>', `#include <project_vertex>${VERTEX}`);
      shader.fragmentShader = `${PARS}\n${shader.fragmentShader}`
        .replace('#include <color_fragment>', '#include <color_fragment>\n\treadSteel();\n\tdiffuseColor.rgb = weathered( diffuseColor.rgb );')
        .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>${NORMAL}`);
    };
    material.customProgramCacheKey = () => 'container steel';
    material.needsUpdate = true;
  }
}
