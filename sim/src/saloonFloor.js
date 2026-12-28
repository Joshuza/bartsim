// The soft shine of the ceiling lamps on the hard saloon floor, worked out per pixel for both trains.
import { ShaderChunk } from 'three';

// The lamps of each train as (inner edge, outer edge, how much of that band is lamp): metres either side of the car's middle.
// The Fleet of the Future has two unbroken strips (blender/fotf_saloon.py LED_IN, LED_OUT). The legacy cars' lamps lie
// across the car with ceiling between them (blender/legacy_saloon.py), so at the floor they run together at half the strength.
export const FLOOR_LAMPS = { fotf: 'vec3( 0.75, 1.08, 1.0 )', legacy: 'vec3( 0.50, 1.18, 0.5 )' };

const FLOOR_TOP_M = 1.005; // just over the floor's height in the car, 0.99 m
const LAMPS_ABOVE_M = 2.0; // from the floor up to the lamps
// By eye and by measuring photos: along the lamps the floor is 1.3 to 1.4 times as bright as between them, more toward the far
// end, with no sharp edge anywhere (Commons 90399746 and 117345939; Interior of BART B car, September 2021).
const STRENGTH = 2.0;

ShaderChunk.fog_pars_vertex += '\n#ifdef FLOOR_LAMPS\n\tvarying vec3 vInCar, vFromEye;\n#endif\n';
ShaderChunk.fog_pars_fragment += '\n#ifdef FLOOR_LAMPS\n\tvarying vec3 vInCar, vFromEye;\n#endif\n';
ShaderChunk.fog_vertex += `
#ifdef FLOOR_LAMPS
	mat4 carToEye = modelViewMatrix;
	#ifdef USE_INSTANCING
		carToEye = carToEye * instanceMatrix;
	#endif
	vInCar = position;
	vFromEye = mvPosition.xyz * mat3( carToEye ); // from the eye to the point, along the car's own axes
#endif`;
// Only at High and up: filling the view it took 0.2 to 0.3 ms a frame on an M5 at 3456 by 2000 (qualityLevels.js saloonLook).
// The ray goes from the eye to the floor and up to the ceiling. The farther it still has to go, the softer the lamps' edges.
// Where the baked light is low, under the seats, the seats are in the way of the lamps.
ShaderChunk.emissivemap_fragment += `
#ifdef FLOOR_LAMPS
	if ( saloonLook.x > 0.5 && vInCar.y < ${FLOOR_TOP_M.toFixed(3)} && dot( normal, viewMatrix[ 1 ].xyz ) > 0.9 ) {
		vec3 ray = normalize( vFromEye );
		float slant = max( - ray.y, 0.02 );
		float reach = ${LAMPS_ABOVE_M.toFixed(1)} / slant;
		float across = abs( vInCar.x + ray.x * reach );
		float soft = 0.12 + 0.10 * reach;
		float lamps = smoothstep( FLOOR_LAMPS.x - soft, FLOOR_LAMPS.x + soft, across ) * ( 1.0 - smoothstep( FLOOR_LAMPS.y - soft, FLOOR_LAMPS.y + soft, across ) );
		float mirrored = 0.04 + 0.41 * pow( 1.0 - slant, 5.0 );
		float unblocked = smoothstep( 0.01, 0.05, dot( totalEmissiveRadiance, vec3( 0.2126, 0.7152, 0.0722 ) ) );
		totalEmissiveRadiance += ${STRENGTH.toFixed(1)} * mirrored * unblocked * ( 0.12 + FLOOR_LAMPS.z * lamps ) * vec3( 1.0, 0.97, 0.9 );
	}
#endif`;
