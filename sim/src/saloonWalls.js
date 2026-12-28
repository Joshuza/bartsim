// What the side walls of the Fleet of the Future saloon are made of: beige panels with grooves between them, satin metal
// window frames held by screws, and at the foot a brushed steel strip with grilles over a riveted aluminium rail,
// and door leaves of brushed steel. Drawn for
// each pixel from its place in the car: the baked light has 4 cm to a pixel, too coarse for a groove or a screw.
// [PHOTO] looked at and measured only: "Interior of BART's Fleet of the Future", Reddit, vencsm5s0nof1 and sj4cum5s0nof1; Wikimedia Commons
// 149504860 and 90399746.
import { Box3, ShaderChunk, Vector3 } from 'three';

// Which colour of the saloon's picture a surface has (blender/fotf_saloon_parts.py SWATCHES, in that order).
const WALL = 0, PANEL = 2, DUCT = 14, METAL = 24;
// How much of its baked light each surface gives back, against the photos' wall, floor and lamps. The kick strip's is the light
// itself: the baked picture has the holes of its grilles as black blots there.
const TONE = { wall: [0.85, 0.83, 0.825], metal: [0.94, 1.00, 1.08], kick: [0.177, 0.168, 0.158], rail: [1.36, 1.34, 1.38] };
const rgb = (c) => `vec3( ${c.map((v) => v.toFixed(3)).join(', ')} )`;

/** Where the doorways of a car stand, for the shader: the middle one, metres behind the car's front, and from one to the next. */
export function doorways(car) {
  const at = [1, 2].map((n) => {
    const box = new Box3();
    for (const leaf of 'ab') {
      const node = car.getObjectByName(`door_left_${n}${leaf}`);
      if (!node) return NaN;
      box.expandByObject(node);
    }
    return -box.getCenter(new Vector3()).z;
  });
  const pitch = at[1] - at[0];
  return pitch > 0 ? `vec2( ${at[1].toFixed(3)}, ${pitch.toFixed(3)} )` : null;
}

ShaderChunk.fog_pars_vertex += '\n#ifdef SALOON_WALLS\n\tvarying vec3 vFacing;\n#endif\n';
ShaderChunk.fog_vertex += '\n#ifdef SALOON_WALLS\n\tvFacing = normal;\n#endif';
ShaderChunk.fog_pars_fragment += /* glsl */ `
#ifdef SALOON_WALLS
	varying vec3 vFacing;
#endif
#if defined( SALOON_WALLS ) || defined( SALOON_DOORS )
	// 1 on a line this half width wide. Seen from afar, where it is thinner than a pixel, it fades instead of flickering.
	float wallLine( float from, float halfWidth ) {
		float px = max( fwidth( from ), 1e-5 );
		return clamp( ( halfWidth - abs( from ) ) / px + 0.5, 0.0, 1.0 ) * min( 1.0, 2.0 * halfWidth / px );
	}
	// Distance from the edge of a box with round corners: less than 0 inside.
	float wallBox( vec2 from, vec2 half_, float r ) {
		vec2 d = abs( from ) - half_ + r;
		return length( max( d, 0.0 ) ) + min( max( d.x, d.y ), 0.0 ) - r;
	}
	// A screw's head: its light upper edge and its dark lower one.
	float wallScrew( vec2 from, float r ) {
		float px = max( fwidth( from.y ), 1e-5 ), far = min( 1.0, r / px );
		return far * far * clamp( ( r - length( from ) ) / px + 0.5, 0.0, 1.0 ) * clamp( from.y / r, - 1.0, 1.0 ) * 0.9;
	}
	float wallNoise( float x ) {
		float i = floor( x ), f = smoothstep( 0.0, 1.0, x - i );
		float value = mix( fract( sin( i * 12.9898 ) * 43758.5453 ), fract( sin( ( i + 1.0 ) * 12.9898 ) * 43758.5453 ), f );
		return mix( value, 0.5, smoothstep( 0.35, 0.9, fwidth( x ) ) );
	}
#endif`;

ShaderChunk.emissivemap_fragment += /* glsl */ `
#ifdef SALOON_WALLS
if ( vInCar.y < 2.95 && abs( vInCar.x ) > 1.0 ) {
	float swatch = vMapUv.y < 0.03125 ? floor( vMapUv.x * 32.0 ) : - 1.0;
	bool kick = vMapUv.x < 0.5 && vMapUv.y > 0.789 && vMapUv.y < 0.883; // the picture "vent"
	bool wall = swatch == ${WALL.toFixed(1)}, metal = swatch == ${METAL.toFixed(1)}, rail = swatch == ${DUCT.toFixed(1)} && vInCar.y < 1.2, post = swatch == ${PANEL.toFixed(1)};
	if ( wall || metal || kick || rail || post ) {
		float along = - vInCar.z - SALOON_WALLS.x, pitch = SALOON_WALLS.y, up = vInCar.y;
		float door = clamp( floor( along / pitch + 0.5 ), - 1.0, 1.0 );
		float u = abs( along - door * pitch ); // from the middle of the nearest doorway
		bool atEnd = abs( along ) > pitch; // past the last doorway
		vec3 tone = vec3( 1.0 );
		float sheen = 0.0;
		if ( wall || post ) {
			tone = ${rgb(TONE.wall)};
			if ( wall && up < 2.86 ) {
				// The raised panel between the door post and the window: a groove with a round corner, light on its far lip.
				float panel = wallBox( vec2( u - 0.90, up - 2.60 ), vec2( 0.68, 0.79 ), 0.07 );
				tone *= 1.0 - 0.5 * wallLine( panel, 0.0028 ) + 0.16 * wallLine( panel - 0.007, 0.003 );
				tone *= 1.0 - 0.06 * smoothstep( 0.05, 0.0, abs( panel ) );
				// The ledge along the foot, 13 cm high, standing a little out of the wall.
				float ledge = up - 1.49;
				tone *= 1.0 + 0.22 * wallLine( ledge + 0.006, 0.006 ) - 0.16 * step( 0.0, ledge ) * smoothstep( 0.05, 0.0, ledge );
				tone *= 1.0 - 0.18 * wallLine( up - 1.455, 0.0015 ) - 0.5 * wallLine( up - 1.363, 0.004 );
			} else if ( wall ) {
				tone *= 1.0 - 0.45 * wallLine( u - 1.0, 0.002 ) - 0.45 * wallLine( u - 0.5 * pitch, 0.002 ) - 0.4 * wallLine( up - 2.895, 0.002 );
			}
		} else if ( metal ) {
			tone = ${rgb(TONE.metal)};
			tone *= 0.95 + 0.28 * vFacing.y; // the sill of the frame catches the lamps, its head is in shade
			sheen = 0.14;
			if ( u > 1.5 ) {
				// Two screws up each side of a window frame, 14 mm in from its edge (blender/fotf_layout.py window_frames).
				vec4 sides = atEnd ? ( pitch > 5.3 ? vec4( 1.64, 2.83, 2.855, 4.13 ) : along < 0.0 ? vec4( 1.60, 2.58, 9.0, 9.0 ) : vec4( 1.60, 2.78, 2.805, 4.07 ) )
					: vec4( 0.5 * pitch - 1.005, 0.5 * pitch - 0.049, 9.0, 9.0 );
				vec4 off = abs( u - sides - vec4( 0.014, - 0.014, 0.014, - 0.014 ) );
				float beside = min( min( off.x, off.y ), min( off.z, off.w ) );
				float high = abs( up - 2.27 ) - 0.24;
				tone *= 1.0 + wallScrew( vec2( beside, high * sign( up - 2.27 ) ), 0.0065 );
			}
		} else if ( kick ) {
			// Bare steel, brushed upright, darker close under the ledge.
			totalEmissiveRadiance = ${rgb(TONE.kick)} * ( 1.0 - 0.35 * smoothstep( 1.30, 1.36, up ) );
			diffuseColor.rgb = vec3( 0.15, 0.14, 0.12 );
			tone *= 0.80 + 0.26 * wallNoise( along * 5.0 ) + 0.10 * wallNoise( along * 60.0 ) + 0.10 * wallNoise( along * 340.0 );
			sheen = 0.16;
			// Three plates under the window, each with its grille of round holes and a screw at either side.
			vec2 plate = vec2( mod( u - 1.69, 0.30 ) - 0.15, up - 1.248 );
			if ( u > 1.69 && u < 2.59 ) {
				float edge = wallBox( plate, vec2( 0.142, 0.085 ), 0.01 );
				tone *= 1.0 - 0.45 * wallLine( edge, 0.0015 ) + 0.15 * wallLine( edge + 0.004, 0.0015 );
				tone *= 1.0 + wallScrew( vec2( abs( plate.x ) - 0.125, plate.y ), 0.005 );
				if ( wallBox( plate, vec2( 0.090, 0.050 ), 0.002 ) < 0.0 ) {
					vec2 cell = plate / vec2( 0.0085, 0.0074 );
					cell.x += 0.5 * mod( floor( cell.y ), 2.0 );
					float hole = length( ( fract( cell ) - 0.5 ) * vec2( 1.15, 1.0 ) ), soft = max( fwidth( plate.x ) / 0.0085, 1e-4 );
					tone *= mix( 1.0 - 0.80 * clamp( ( 0.36 - hole ) / soft + 0.5, 0.0, 1.0 ), 0.66, smoothstep( 0.3, 0.9, soft ) );
				}
			}
		} else {
			tone = ${rgb(TONE.rail)};
			sheen = 0.08;
			if ( abs( vFacing.y ) < 0.5 ) {
				tone *= 1.0 + 0.2 * wallLine( up - 1.113, 0.005 ) - 0.35 * wallLine( up - 1.098, 0.0015 ) - 0.5 * wallLine( up - 1.0, 0.004 );
				tone *= 1.0 + wallScrew( vec2( mod( u, 0.27 ) - 0.135, up - 1.05 ), 0.006 );
			}
		}
		// Metal shows the ceiling's lamps, blurred: where the ray from the eye goes on to off the metal, at the ceiling's height.
		float light = dot( totalEmissiveRadiance, vec3( 0.2126, 0.7152, 0.0722 ) );
		if ( sheen > 0.0 ) {
			vec3 ray = reflect( normalize( vFromEye ), normalize( vFacing ) );
			float across = abs( vInCar.x + ray.x * ( 2.95 - up ) / max( ray.y, 0.05 ) );
			float lamps = smoothstep( 0.35, 0.8, across ) * ( 1.0 - smoothstep( 1.0, 1.6, across ) ) * smoothstep( 0.05, 0.3, ray.y );
			totalEmissiveRadiance += sheen * lamps * smoothstep( 0.02, 0.15, light ) * vec3( 1.0, 0.98, 0.94 );
		}
		totalEmissiveRadiance *= tone;
		diffuseColor.rgb *= tone;
	}
}
#endif`;

// The door leaves: steel brushed level, light at the foot and darker toward the window, with the saloon's soft cloudy
// reflection in it. A leaf's points are in the car's own metres, so the pattern slides with the leaf.
ShaderChunk.emissivemap_fragment += /* glsl */ `
#ifdef SALOON_DOORS
{
	float along = vInCar.z, up = vInCar.y;
	float cloud = wallNoise( along * 3.1 + 1.7 * wallNoise( up * 2.3 ) + 5.0 * sign( vInCar.x ) );
	float steel = mix( 0.98, 0.85, smoothstep( 1.05, 1.85, up ) ) * ( 0.78 + 0.44 * cloud );
	steel *= 0.91 + 0.14 * wallNoise( along * 11.0 + 2.5 * wallNoise( up * 3.7 ) );
	steel *= 0.94 + 0.07 * wallNoise( up * 90.0 ) + 0.07 * wallNoise( up * 420.0 );
	totalEmissiveRadiance *= 1.5 * steel * vec3( 1.02, 1.0, 1.04 );
	diffuseColor.rgb *= 0.35 * steel * vec3( 1.06, 1.0, 0.90 ); // the sky and the station's lamps are behind the leaf
}
#endif`;

// The floor: smooth dark charcoal vinyl with small sparse chips. The baked picture is light times the floor's old speckled
// colour at 4 cm a pixel, which showed as pale blotches; that colour is divided out again, blurred to the same size.
ShaderChunk.emissivemap_fragment += /* glsl */ `
#ifdef SALOON_WALLS
if ( vInCar.y < 1.005 && vMapUv.x > 0.5 && vMapUv.x < 0.75 && vMapUv.y > 0.297 && vMapUv.y < 0.547 ) {
	vec3 speckled = pow( textureLod( map, clamp( vMapUv, vec2( 0.508, 0.305 ), vec2( 0.742, 0.539 ) ), max( 3.3, log2( max( 256.0 * length( fwidth( vInCar.xz ) ), 1.0 ) ) ) ).rgb, vec3( 2.2 ) );
	vec3 even = vec3( 0.152, 0.149, 0.134 ) / max( speckled, vec3( 0.05 ) );
	vec2 cell = vInCar.xz / 0.021, at = fract( cell ) - 0.5, id = floor( cell );
	float roll = fract( sin( dot( id, vec2( 12.9898, 78.233 ) ) ) * 43758.5453 );
	vec2 off = 0.3 * vec2( fract( roll * 7.13 ) - 0.5, fract( roll * 13.7 ) - 0.5 );
	float px = max( fwidth( cell.x ) + fwidth( cell.y ), 1e-4 );
	float chip = step( 0.90, roll ) * smoothstep( 0.07 + px, 0.07, length( at - off ) ) * clamp( 0.10 / px, 0.0, 1.0 );
	totalEmissiveRadiance *= even * ( 1.0 + 0.5 * chip * ( fract( roll * 290.0 ) > 0.35 ? 1.0 : - 0.8 ) );
	diffuseColor.rgb *= even;
}
#endif`;
