// A train's headlight stays in its own tube until the front is out of the mouth. No light casts a shadow, so a coming
// train lit the platform's floor through the end rooms before it was in the station. The walls close beside each track are
// known (tubeWallsData.js), so the headlights' shader asks for each point whether the straight line from the lamp gets past the
// end of the wall on that side. The lit wedge then opens by itself as the front nears the mouth.
// Lift and stair blocks on the platforms (tubeBlocksData.js) hold it back the same way: a point is dark where the straight
// line to it goes through one of the next BLOCKS_AHEAD blocks.
import { ShaderChunk, ShaderLib } from 'three';
import { NORTH as NORTH_BLOCKS, SOUTH as SOUTH_BLOCKS } from './tubeBlocksData.js';
import { NORTH, SOUTH } from './tubeWallsData.js';

const LAMPS = 3; // the player's own headlight and those of the two other trains (trainLights.js), in the scene's order
const FAR_M = 150; // a wall that goes on further is taken to end here, where a headlight is faint
const RED_LINE_M = 50e3; // the way south has an arclength of its own; shorter tracks that way are other lines
const FITS_AT_M = [40, 120]; // the track's bend ahead goes through its middle at these two places

const NO_WALL = 1e4; // it begins too far off to matter
const BLOCKS_AHEAD = 8; // a platform has up to 13 on each track; the nearest 8 take nearly all of the light (check.mjs)
const BLOCK_SOFT_M = 0.15; // a block's shadow fades in over this; sharper lets less through (checked 0.3, 0.15 and 0.1)
const BLOCK_FACE_M = 0.1; // and the face of a block the lamp sees keeps this much light, beside the block only
const GROUPS = BLOCKS_AHEAD / 4;

/** For each lamp four walls, the next two on its left and the next two on its right: where they begin, where they end (metres
 * ahead) and how far from the track's middle they stand. Then the bend: the track's middle z metres ahead is a z + b z² to the left. */
export const TUBES = new Float32Array(LAMPS * 4 * 4).fill(NO_WALL);

/** For each lamp the next BLOCKS_AHEAD blocks, four at a time: where they begin and end (metres ahead), and from and to how far to
 * the left of the track's middle they stand (below zero on the right). */
export const BLOCKS = new Float32Array(LAMPS * BLOCKS_AHEAD * 4).fill(NO_WALL);

for (const { uniforms } of Object.values(ShaderLib)) if (uniforms?.spotLights) Object.assign(uniforms, { tubes: { value: TUBES }, blocks: { value: BLOCKS } });

ShaderChunk.lights_pars_begin += `
#if NUM_SPOT_LIGHTS > 0
	uniform vec4 tubes[ ${LAMPS * 4} ];
	uniform vec4 blocks[ ${LAMPS * BLOCKS_AHEAD} ];
	float inTube( const in int lamp, const in vec3 fromLamp, const in vec3 back ) {
		if ( lamp >= ${LAMPS} ) return 1.0;
		vec3 up = viewMatrix[ 1 ].xyz;
		vec3 ahead = normalize( up * dot( back, up ) - back );
		float z = dot( fromLamp, ahead );
		if ( z <= 0.0 ) return 1.0;
		float x = dot( fromLamp, cross( up, ahead ) );
		int i = 4 * lamp;
		vec4 begins = tubes[ i ], ends = tubes[ i + 1 ];
		vec2 bend = tubes[ i + 3 ].xy;
		vec4 at = min( vec4( z ), ends ); // where the light has to be inside the tube: here, or at its mouth
		vec4 off = vec4( 1.0, 1.0, - 1.0, - 1.0 ) * ( x * at / z - ( bend.x + bend.y * at ) * at ) - tubes[ i + 2 ] - 0.005 * at;
		// Inside, a little room for the wall itself; past the mouth none, as the lamps' middle must be out from behind it.
		vec4 edge = 0.4 - 0.4 * clamp( z - ends, 0.0, 1.0 );
		vec4 lit = 1.0 - smoothstep( edge - 0.3, edge, off ) * clamp( z - begins, 0.0, 1.0 );
		float through = lit.x * lit.y * lit.z * lit.w;
		// A block stops the line where, between the block's beginning and the point (or the block's end), it is beside the track
		// as far as the block stands; the line goes straight, so its least and most are at those two places.
		for ( int g = 0; g < ${GROUPS}; g ++ ) {
			int j = 4 * ( ${GROUPS} * lamp + g );
			vec4 blockFrom = blocks[ j ], blockTo = blocks[ j + 1 ], blockNear = blocks[ j + 2 ], blockFar = blocks[ j + 3 ];
			vec4 a = max( blockFrom, 0.0 ), b = min( vec4( z ), blockTo );
			// Measured out from the track on the block's own side: its near face, the one the lamp sees, and its far one.
			vec4 away = 2.0 * step( 0.0, blockNear + blockFar ) - 1.0;
			vec4 sideA = away * ( x * a / z - ( bend.x + bend.y * a ) * a ), sideB = away * ( x * b / z - ( bend.x + bend.y * b ) * b );
			vec4 nearFace = min( away * blockNear, away * blockFar ), farFace = max( away * blockNear, away * blockFar );
			// The near face keeps its light only beside the block: a line that goes on past the block's end skims its corner.
			vec4 held = smoothstep( nearFace, nearFace + ${BLOCK_SOFT_M}, max( sideA, sideB ) - ${BLOCK_FACE_M} * step( vec4( z ), blockTo ) )
				* ( 1.0 - smoothstep( farFace - ${BLOCK_SOFT_M}, farFace, min( sideA, sideB ) ) )
				* clamp( ( z - blockFrom - ${BLOCK_FACE_M} ) / ${BLOCK_SOFT_M}, 0.0, 1.0 ) * step( a, b );
			vec4 open = 1.0 - held;
			through *= open.x * open.y * open.z * open.w;
		}
		return through;
	}
#endif`;

/** For the spot lights' loop in lights_fragment_begin, once directLight is known. */
export const IN_TUBE = 'if ( directLight.visible ) directLight.color *= inTube( UNROLLED_LOOP_INDEX, geometryPosition - spotLight.position, spotLight.direction );';

const wallsOf = (track) => (track.modelDir > 0 ? NORTH : track.length > RED_LINE_M ? SOUTH : null);
const blocksOf = (track) => (track.modelDir > 0 ? NORTH_BLOCKS : track.length > RED_LINE_M ? SOUTH_BLOCKS : null);
const at = [0, 0, 0];

/**
 * Says which walls stand beside a lamp's way.
 * @param {number} lamp 0 the player's own, 1 and 2 the other trains'
 * @param {{x: number, y: number, z: number}} position the lamp's place in the world
 * @param {{x: number, z: number}} forward the level way it shines, a unit long
 * @param {object} [track] the track the train is on (createTrack); without one nothing holds the light
 * @param {number} [s] where the train's front is on it
 */
export function setTube(lamp, position, forward, track, s) {
  const from = lamp * 16;
  TUBES.fill(NO_WALL, from, from + 16);
  BLOCKS.fill(NO_WALL, lamp * BLOCKS_AHEAD * 4, (lamp + 1) * BLOCKS_AHEAD * 4);
  const walls = track && wallsOf(track);
  if (!walls) return;
  const ahead = (m) => {
    track.at(s + m, at);
    const [dx, dz] = [at[0] - position.x, at[2] - position.z];
    return [dx * forward.x + dz * forward.z, dx * forward.z - dz * forward.x]; // ahead of the lamp, and to its left
  };
  const [front] = ahead(0);
  // By number and not by for...of: this goes through about a hundred walls for each lamp in every frame, and a [s0, s1, wide] for each was 23 KB of garbage.
  for (let i = 0; i < walls.length; i++) {
    const side = walls[i];
    for (let w = 0, n = 0; w < side.length && n < 2; w++) {
      const wall = side[w];
      if (wall[1] <= s) continue;
      const k = from + 2 * i + n++;
      TUBES[k] = wall[0] - s + front;
      TUBES[k + 4] = Math.min(wall[1] - s + front, FAR_M);
      TUBES[k + 8] = wall[2];
    }
  }
  setBlocks(lamp, blocksOf(track), s - front);
  TUBES.fill(0, from + 12, from + 14);
  if (s + FITS_AT_M[1] > track.endAhead(s)) return;
  const [[z1, x1], [z2, x2]] = FITS_AT_M.map(ahead);
  const b = (x2 / z2 - x1 / z1) / (z2 - z1);
  TUBES[from + 12] = x1 / z1 - b * z1;
  TUBES[from + 13] = b;
}

/** The next BLOCKS_AHEAD blocks on the lamp's way, in BLOCKS; `zero` is the s the lamp's metres ahead count from. */
function setBlocks(lamp, list, zero) {
  let n = 0;
  for (let i = list.findIndex((block) => block[1] > zero); i >= 0 && i < list.length && n < BLOCKS_AHEAD; i++) {
    const [s0, s1, near, far] = list[i];
    if (s0 - zero > FAR_M) break;
    if (s1 <= zero) continue;
    const k = lamp * BLOCKS_AHEAD * 4 + 16 * Math.floor(n / 4) + (n % 4);
    [s0 - zero, s1 - zero, near, far].forEach((v, m) => (BLOCKS[k + 4 * m] = v));
    n++;
  }
}
