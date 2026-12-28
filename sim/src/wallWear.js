// Walls and flat roofs of the buildings beside the track, as weather leaves them. The landmarks are painted faces with no
// picture at all, and a flat roof wears the same roofing from edge to edge, so from the train a large one read as card. What real ones show
// (the Daly City walk uTXzJitenEo; the cab-view film at s -3100 and 18950): painted stucco nearly even in colour, bare concrete with
// broad patches, dark runs down from its top and a splashed foot, and on a roof the laps of its membrane, the squares where it was mended
// and the rings where water stood. The runs under a painted wall's sills are in its model (blender/landmark_faces.py). It all comes out of the one picture builtWear.js uses, with no geometry.
import { DETAIL } from './qualityLevels.js';
import { wearPicture } from './builtWear.js';

// How strong it is on each. Only bare concrete is stained; the walls people live behind are painted and kept up. A pitched roof has its courses.
const SURFACES = [
  { name: /^lm_concrete/, wall: 1, roof: 1, bare: true },
  { name: /^lm_matte/, wall: 1, roof: 1, courses: true },
  { name: /^oa_plaster/, wall: 1, roof: 1 },
  { name: /^oa_facade_house/, wall: 1, roof: 0, panes: true, courses: true },
  { name: /^oa_coloured/, wall: 1, roof: 1, courses: true },
];

// A flat roof lies square to the noon sun, and the models paint a pale one 0.4 to 0.6: from above the malls at San Bruno and El Cerrito
// Plaza burned to plain white, 3 times their car parks' light where the aerial photos (USDA NAIP) read 1.6 to 2.3. An old white
// roof is grey with dirt: the grade lifts bright paint, and 0.21 came
// out as the aerial shows Ross's roof; a white roof there reads 200 to 205 of 255, about paint 0.28. Paint up to `from` stays as it is, and what is paler closes in on `most`. Walls and pitched roofs keep theirs.
export const PALE_ROOF = { from: 0.21, most: 0.28 };

/** The light a flat roof's paint gives back, 0 to 1, for the paint in its model. The shader below does the same. @param {number} paint */
export const roofPaint = (paint, { from, most } = PALE_ROOF) => (paint <= from ? paint : from + (most - from) * (1 - Math.exp((from - paint) / (most - from))));

const ROOF_GLSL = /* glsl */ `
  vec3 roofPaint( vec3 colour, float up ) {
    float paint = dot( colour, vec3( 0.2126, 0.7152, 0.0722 ) ), over = paint - ${PALE_ROOF.from.toFixed(3)}, room = ${(PALE_ROOF.most - PALE_ROOF.from).toFixed(3)};
    if ( over <= 0.0 ) return colour;
    return colour * mix( 1.0, ( ${PALE_ROOF.from.toFixed(3)} + room * ( 1.0 - exp( - over / room ) ) ) / paint, smoothstep( 0.9, 0.985, up ) );
  }`;

/** How much a material weathers, or undefined. @param {string} name */
export const wallSurface = (name = '') => SURFACES.find((s) => s.name.test(name));

const GLSL = /* glsl */ `
  varying vec3 vWallAt; // the point in the world, metres
  varying vec3 vWallUp; // which way the surface faces
  varying float vWallFoot; // metres over the ground the building stands on
  uniform sampler2D wallGrain; // red runs, green cracks, blue soft patches (pipeline/built_wear.py)
  #define WALL_TURNED mat2( 0.8, -0.6, 0.6, 0.8 )
  float wallPatch( vec2 at ) { return 4.0 * texture2D( wallGrain, at ).b - 2.0; } // about -1 to 1
  float wallHash( vec2 p ) { return fract( sin( dot( p, vec2( 127.1, 311.7 ) ) ) * 43758.5453 ); }
  float wallLine( float x, float every, float wide, float px ) { // never thinner than a pixel, but fainter instead
    float off = abs( fract( x / every + 0.5 ) - 0.5 ) * every, w = max( wide, px );
    return ( 1.0 - smoothstep( 0.5 * w, 0.5 * w + px, off ) ) * min( 1.0, wide / w );
  }
  vec3 wallWear( vec3 colour ) {
    vec3 n = normalize( vWallUp );
    float up = abs( n.y );
    #ifdef WALL_COURSES
      const float WALL_LEAN = 0.3; // a gable as steep as 70 degrees is still a roof
    #else
      const float WALL_LEAN = 0.5;
    #endif
    if ( up < WALL_LEAN ) {
      vec2 along = normalize( vec2( - n.z, n.x ) + 1e-5 ), p = vec2( dot( vWallAt.xz, along ), vWallAt.y );
      vec2 px = max( fwidth( p ), vec2( 1e-4 ) );
      float broad = wallPatch( p / 41.0 );
      #ifndef WALL_BARE // paint: a large, very faint change of tone and nothing else
        return colour * ( 1.0 + 0.025 * WALL_ON * broad );
      #endif
      float mid = wallPatch( WALL_TURNED * p / 13.0 ), near_ = 1.0 - smoothstep( 0.03, 0.12, px.y );
      float tone = 1.0 + 0.045 * broad + 0.03 * mid;
      tone += near_ * ( 0.018 * wallPatch( p / 2.3 ) + 0.035 * wallPatch( WALL_TURNED * p / 0.71 ) ); // the trowel's marks and the grain
      // Runs at two sizes, so their repeat does not show, more of them where the wall is dark.
      float runs = max( texture2D( wallGrain, vec2( p.x / 16.0, p.y / 8.0 ) ).r * smoothstep( 0.9, -0.4, broad ), 0.8 * texture2D( wallGrain, vec2( p.x / 27.3 + 0.41, p.y / 13.1 ) ).r * smoothstep( 0.6, -0.7, mid ) );
      tone *= 1.0 - 0.20 * runs;
      vec3 shade = colour;
      // Splashed by rain at the foot and bleached above that, higher in some places than in others.
      float reach = 0.55 + 0.45 * wallPatch( vec2( p.x / 9.0, 0.37 ) );
      float splash = 1.0 - smoothstep( 0.1, 0.35 + max( reach, 0.05 ), vWallFoot );
      float bleached = smoothstep( 0.4, 1.0, vWallFoot ) * ( 1.0 - smoothstep( 1.6, 3.4 + 1.5 * mid, vWallFoot ) );
      shade = mix( shade, vec3( dot( shade, vec3( 0.3, 0.6, 0.1 ) ) ) * vec3( 1.06, 1.03, 0.98 ), WALL_ON * 0.30 * bleached );
      tone *= 1.0 - 0.34 * splash;
      shade *= mix( vec3( 1.0 ), vec3( 0.98, 0.93, 0.85 ), min( 1.0, 0.9 * runs + max( 0.0, - 0.12 * broad ) ) );
      return mix( colour, shade * tone, WALL_ON );
    }
    if ( n.y > 0.985 && WALL_ROOF > 0.0 ) {
      vec2 p = vec2( 0.9563 * vWallAt.x - 0.2924 * vWallAt.z, 0.2924 * vWallAt.x + 0.9563 * vWallAt.z );
      float px = max( length( fwidth( p ) ), 1e-4 ), near_ = 1.0 - smoothstep( 0.05, 0.3, px );
      float broad = wallPatch( p / 37.0 ), mid = wallPatch( WALL_TURNED * p / 9.0 ), small = wallPatch( p / 2.1 );
      float tone = 1.0 + 0.13 * broad + 0.11 * mid + 0.09 * near_ * small + 0.10 * near_ * wallPatch( WALL_TURNED * p / 0.61 );
      tone *= 1.0 - 0.20 * ( 1.0 - smoothstep( 0.05, 0.4, px ) ) * wallLine( p.y, 1.83, 0.05, px ); // laps, two to a 12 ft sheet
      // Water stands in the hollows and leaves a dark middle with a pale rim.
      float hollow = mid + 0.5 * small;
      tone *= 1.0 - 0.20 * smoothstep( 0.55, 0.75, hollow ) + 0.10 * ( smoothstep( 0.42, 0.55, hollow ) - smoothstep( 0.55, 0.68, hollow ) );
      // Mended squares, one here and there, newer and so darker or paler than the rest.
      vec2 plot = floor( p / 6.5 ), in_ = p - 6.5 * plot, size = vec2( 0.9 + 2.6 * wallHash( plot + 3.0 ), 0.8 + 1.8 * wallHash( plot + 4.0 ) );
      vec2 to = in_ - vec2( 1.0 + 2.0 * wallHash( plot + 5.0 ), 1.0 + 2.5 * wallHash( plot + 9.0 ) ), edge = smoothstep( vec2( 0.0 ), vec2( max( px, 0.03 ) ), min( to, size - to ) );
      tone *= 1.0 + step( wallHash( plot ), 0.2 ) * edge.x * edge.y * ( wallHash( plot + 2.0 ) < 0.6 ? -0.24 : 0.26 );
      return colour * mix( 1.0, clamp( tone, 0.5, 1.45 ), WALL_ROOF );
    }
    #ifdef WALL_COURSES // a pitched roof: shingles in courses, each with its own shade
    if ( n.y > WALL_LEAN && n.y < 0.985 ) {
      float steep = sqrt( 1.0 - n.y * n.y );
      vec2 p = vec2( dot( vWallAt.xz, normalize( vec2( - n.z, n.x ) ) ), vWallAt.y / steep ); // along the eaves and up the slope
      float px = max( length( fwidth( p ) ), 1e-4 ), py = max( fwidth( p.y ), 1e-4 ), near_ = 1.0 - smoothstep( 0.04, 0.16, px );
      float course = floor( p.y / 0.3 ), slate = floor( p.x / 0.33 + 0.5 * mod( course, 2.0 ) );
      float tone = 0.96 + 0.09 * wallPatch( p / 23.0 ) + 0.07 * wallPatch( WALL_TURNED * p / 5.0 );
      tone += near_ * ( 0.16 * ( wallHash( vec2( slate, course ) ) - 0.5 ) - 0.10 * wallLine( p.x / 0.33 + 0.5 * mod( course, 2.0 ), 1.0, 0.05, px / 0.33 ) );
      tone *= 1.0 - 0.30 * ( 1.0 - smoothstep( 0.05, 0.3, py ) ) * wallLine( p.y, 0.3, 0.035, py ); // the shadow under each course
      return colour * clamp( tone, 0.5, 1.35 );
    }
    #endif
    return colour;
  }`;

/** Weather buildings' walls and roofs, and hold pale flat roofs down. Light has only the second (qualityLevels.js wear). @param {Iterable<import('three').Material>} materials */
export function addWallWear(materials) {
  for (const material of materials) {
    const surface = wallSurface(material.name);
    if (!surface || material.defines?.ROOF_HELD) continue;
    const wear = DETAIL.wear;
    material.defines = { ...material.defines, ROOF_HELD: 1 };
    if (wear) material.defines = { ...material.defines, WALL_ON: surface.wall.toFixed(2), WALL_ROOF: surface.roof.toFixed(2), ...(surface.bare ? { WALL_BARE: '' } : {}), ...(surface.courses ? { WALL_COURSES: '' } : {}) };
    const before = material.onBeforeCompile;
    const key = material.customProgramCacheKey;
    material.onBeforeCompile = (shader, renderer) => {
      before?.call(material, shader, renderer);
      if (wear) shader.uniforms.wallGrain = wearPicture();
      shader.vertexShader = `varying vec3 vWallAt;\nvarying vec3 vWallUp;\nvarying float vWallFoot;\n${shader.vertexShader}`.replace(
        '#include <project_vertex>',
        '#include <project_vertex>\n\tvWallAt = ( modelMatrix * vec4( transformed, 1.0 ) ).xyz;\n\tvWallUp = mat3( modelMatrix ) * objectNormal;\n\tvWallFoot = vWallAt.y - modelMatrix[ 3 ].y;',
      );
      // Panes keep their colour: litWindows.js finds them by it, and glass does not weather.
      const held = 'roofPaint( diffuseColor.rgb, normalize( vWallUp ).y )', worn = wear ? `wallWear( ${held} )` : held;
      const pane = surface.panes ? `sampledDiffuseColor.r > 0.1 ? ${worn} : diffuseColor.rgb` : worn;
      shader.fragmentShader = shader.fragmentShader
        .replace('#include <map_pars_fragment>', `#include <map_pars_fragment>\n${wear ? GLSL : 'varying vec3 vWallUp;'}${ROOF_GLSL}`)
        .replace('#include <color_fragment>', `#include <color_fragment>\n\tdiffuseColor.rgb = ${pane};`);
      if (!shader.fragmentShader.includes(`? ${worn}`) && !shader.fragmentShader.includes(`= ${worn}`)) console.error(`wallWear: no place for the wear in ${material.name}`);
    };
    material.customProgramCacheKey = () => `${key?.call(material) ?? ''}wall wear${wear}`;
    material.needsUpdate = true;
  }
}
