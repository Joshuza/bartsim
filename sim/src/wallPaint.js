// The pale and grey paint rolled over what was written on the walls beside the track: from the foot up to about as high
// as an arm with a roller reaches, its top edge soft and uneven, and bare concrete above. No letters are drawn. The cab-view film
// shows it all along the cut north of Balboa Park, on the ramp under Oakland and round the tunnel mouths by MacArthur; the walls
// from Colma to Daly City have none. The coats and patches
// are one small picture (pipeline/wall_paint.py); builtWear.js puts these lines into the walls' shader, so it costs two reads and no draw calls.

// [x, z, rail height] at both ends of a straight piece of track, in the scene's metres (centerline_red.json), and how much of the wall is painted.
export const PAINTED = [
  [-2422.1, 6066.9, 48.0, -2568.8, 5931.0, 47.5, 0.35], // s -5440 to -5240, south of Colma
  [-978.8, 1304.2, 61.4, -895.4, 1168.0, 62.3, 0.75], // s 800 to 1470, the cut to Glen Park
  [-895.4, 1168.0, 62.3, -787.8, 1049.9, 59.0, 0.75],
  [-787.8, 1049.9, 59.0, -652.6, 947.2, 52.5, 0.75],
  [-652.6, 947.2, 52.5, -494.8, 860.7, 46.3, 0.75],
  [13724.8, -6928.5, 9.5, 13795.5, -6881.3, 6.3, 0.85], // s 21180 to 21436, the ramp down under Oakland
  [13795.5, -6881.3, 6.3, 13873.2, -6847.7, 3.1, 0.85],
  [13873.2, -6847.7, 3.1, 13958.3, -6835.7, 1.6, 0.85],
  [14569.1, -8402.7, 1.7, 14519.6, -8489.2, 5.1, 0.85], // s 23360 to 23460, the mouth south of MacArthur
  [14894.0, -10726.0, 31.3, 14864.4, -10857.3, 34.2, 0.85], // s 25745 to 25880, the mouths north of it
];
const REACH_M = 24, FADE_M = 4; // walls this far from the middle of our track, and how softly the paint ends along it

const number = (v) => v.toFixed(2);

/** GLSL for the vertex shader: vPaint, the height over the rail and how much of the wall there is painted. It reads vWearAt. */
export const PAINT_VERTEX = `{
    float nearest = 1e6; vPaint = vec2( 0.0 ); vec2 a, b, at; float along, off;
${PAINTED.map(([x0, z0, y0, x1, z1, y1, much]) => `
    a = vec2( ${number(x0)}, ${number(z0)} ); b = vec2( ${number(x1)}, ${number(z1)} ) - a; at = vWearAt.xz - a;
    along = dot( at, b ) / dot( b, b ); off = length( at - clamp( along, 0.0, 1.0 ) * b );
    if ( off < nearest ) { nearest = off; vPaint = vec2( vWearAt.y - mix( ${number(y0)}, ${number(y1)}, clamp( along, 0.0, 1.0 ) ), ${number(much)} ); }`).join('')}
    vPaint.y *= 1.0 - smoothstep( ${number(REACH_M)}, ${number(REACH_M + FADE_M)}, nearest );
  }`;

const LONG_M = 204.8, HIGH_M = 3.2; // what the picture covers: pipeline/wall_paint.py
const FLAKES_M = 2.6; // one turn of builtWear.js's grain picture
/** The picture: red how light the paint is, green how thick it lies. The walls stay bare until it is in. */
export const WALL_PAINT_URL = '/sf/wall_paint.webp';

/** GLSL for the fragment shader: the wall's shade with the paint on it. along: metres along the wall. */
export const PAINT_FRAGMENT = /* glsl */ `
  varying vec2 vPaint;
  uniform sampler2D wallPaintPicture;
  vec3 wallPaint( vec3 shade, float along ) {
    vec2 at = vec2( along, vPaint.x ) / vec2( ${LONG_M.toFixed(1)}, ${(2 * HIGH_M).toFixed(1)} ), across = dFdx( at ), upward = dFdy( at );
    if ( vPaint.y < 0.02 || vPaint.x > ${(HIGH_M - 0.05).toFixed(2)} ) return shade;
    // The walls left and right of the track differ; no wall of PAINTED turns through this direction.
    at.x += 0.2 * step( 0.0, vWearUp.z - 0.15 * vWearUp.x );
    at.y = max( at.y, 0.004 ) + 0.5 * step( 0.5, vPaint.y ); // the picture's upper half is for walls painted nearly all along
    vec2 paint = textureGrad( wallPaintPicture, at, across, upward ).rg;
    // Old paint flakes: where it is thin, and along its edges, the hollows of the concrete are bare. Close by the flakes are centimetres small.
    // The grain lies at an angle, so that it never lines up along the wall.
    float rough = wearPatch( mat2( 0.83, 0.557, -0.557, 0.83 ) * vec2( along, vPaint.x ) / ${FLAKES_M.toFixed(1)} );
    float hides = smoothstep( 0.42, 0.58, paint.g + 0.25 * min( 2.0 * paint.g, 1.0 ) * rough ) * smoothstep( 0.02, 0.3, vPaint.y ) * ( 1.0 - smoothstep( 2.85, 3.05, vPaint.x ) ); // none at the picture's edge, where its halves blend
    float tone = ( paint.r + 0.03 * rough ) * mix( 0.8, 1.0, smoothstep( 0.0, 0.7, vPaint.x ) ); // dirty at the foot
    float grey = dot( shade, vec3( 0.333 ) );
    return mix( shade, mix( tone, grey, 0.35 ) * vec3( 1.02, 1.0, 0.955 ), 0.95 * hides ); // a warm off-white
  }`;
