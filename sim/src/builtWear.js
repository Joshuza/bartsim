// Weather and use on what people built beside the track: the aerials and their columns, freeway decks,
// retaining walls, streets and freeways. Each had one small, nearly even picture, repeated for kilometres, so all of it
// read as clean grey card. Here the shader adds what the real ones show (the Daly City walk uTXzJitenEo, the cab-view film
// at s -4000, -2750 and 23750): runs and rust down a face, the lines and tones of each pour, a painted-over band at the
// foot of a column and patches on a wall, dark undersides, the squares a sidewalk is scored into; on asphalt broad stains,
// sealed cracks and the patches over dug-up trenches, and on a freeway the
// oil and wheel paths of every lane. All of it comes from one drawn picture (pipeline/built_wear.py, 40 KB) laid at several
// sizes, a map of which way the streets run (pipeline/street_grid.py) and one of how far the track is (pipeline/trackside_map.py),
// with no geometry. The track's own gravel gets the browns and greys it changes between, and the same gravel lies between the
// tracks and out to the fence, with weeds, where the ground's picture had dry grass right up to the rails.
// The picture's mipmaps, and the lines' own width in pixels, fade it out before it shimmers.
import { DataTexture, LinearFilter, NearestFilter, RepeatWrapping, TextureLoader } from 'three';
import { DETAIL } from './qualityLevels.js';
import { PAINT_FRAGMENT, PAINT_VERTEX, WALL_PAINT_URL } from './wallPaint.js';

const WEAR_URL = '/sf/built_wear.webp';
const RUNS_M = [16, 8], ROAD_M = 20; // built_wear.py: what the runs' and the cracks' channels cover
const GRID_URL = '/sf/street_grid.png';
const GRID = { west: -6400, south: -17600, cellM: 32, wide: 704, high: 1312 }; // street_grid.py
const TRACKSIDE_URL = '/sf/trackside.png'; // laid over the same ground as the street map
const LANE_M = 3.6576, OUTSIDE_M = 3.048, INSIDE_M = 1.524; // pipeline/street_bridges.py

// Which surfaces, and how many metres one repeat of their picture covers along and across (each builder's own UV scale).
const BUILT = [
  { name: /^wo_column_concrete/, kind: 'COLUMN', uvM: [3, 3] }, // build_red_aerial.py column()
  { name: /^wo_board_formed_concrete/, kind: 'GIRDER', uvM: [3, 1] },
  { name: /^oa_freeway_concrete/, kind: 'DECK', uvM: [4, 4], barrier: true }, // build_open_air_freeway.py TEX_M
  { name: /^(oa_wall_concrete|oa_port_concrete)/, kind: 'WALL', uvM: [21.95, 14] }, // build_open_air_walls.py PANELS x PANEL_M, DOWN_M
  { name: /^oa_port_column/, kind: 'COLUMN', uvM: [3, 3], bare: true }, // build_port.py's columns (box_up, 3 m a repeat): no paint, the walls' ran halfway up a pier
  { name: /^oa_wall_screen/, kind: 'SCREEN', uvM: [0.4, 0.4] }, // the brown mesh at the Berkeley subway's mouths, build_open_air_walls.py SCREEN_M
  { name: /^tunnel_headwall/, kind: 'HEADWALL', uvM: [8, 8] }, // blender/tunnel_materials.py HEADWALL_TILE_M; runs, pours and paint
  { name: /^ag_wall_grime/, kind: 'WALL', uvM: [12, 6] }, // the cut north of Balboa Park, build_above_ground.py terrain()
  { name: /^ag_wall/, kind: 'DECK', uvM: [3, 3] },
  { name: /^stn_cast_concrete_street/, kind: 'DECK', uvM: [10, 10], even: true }, // Balboa Park's outer walls, blender/balboa_dims.py OUT_TILE
  { name: /^(oa|ag)_freeway_road_\d(?!\d)/, kind: 'FREEWAY' },
  { name: /^red_ground_near_street\w*_concrete/, kind: 'WALK', uvM: [6, 6] },
  { name: /^(oa_rail_|oa_fill_)?ballast/, kind: 'BALLAST', uvM: [1, 1] },
  { name: /(^|_)ties/, kind: 'TIES', uvM: [1, 1] },
  { name: /^(concrete_open|stn_lt_concrete)/, kind: 'SLAB', uvM: [1, 1], flat: true }, // the aerial's trackbed and the third rail's cover board are one colour, with no picture
  { name: /^fiberglass_(skirt_)?open/, kind: 'BOARD', uvM: [1, 1], flat: true },
  { name: /^(red_ground_near_(?!street)|red_ground_far_39000|ag_ortho|oa_bank_ground)/, kind: 'TRACKSIDE', uvM: [1, 1] },
  { name: /^(red_ground_near_street\w*_asphalt|oa_freeway_road_street)/, kind: 'STREET', uvM: [1, 1] },
];

const GROUND_DONE = 'diffuseColor.rgb = groundDetail( diffuseColor.rgb );'; // groundDetail.js

/** The surface a material is, or undefined. @param {string} name */
export const builtSurface = (name = '') => {
  const found = BUILT.find((b) => b.name.test(name));
  if (found?.kind !== 'FREEWAY') return found;
  const lanes = Number(name.match(/_road_(\d)/)[1]);
  const wide = lanes * LANE_M + OUTSIDE_M + INSIDE_M; // its picture is one square of the road, as long as it is wide
  return { ...found, lanes, uvM: [wide, wide] };
};

// No runs, no cracks and middle grey until the picture is in, which changes nothing.
const picture = { value: new DataTexture(new Uint8Array([0, 0, 128, 255]), 1, 1) };
picture.value.needsUpdate = true;
const gridAngles = { value: new DataTexture(new Uint8Array([0, 0, 0, 255]), 1, 1) }; // streets run east and north until the map is in
gridAngles.value.needsUpdate = true;
const trackside = { value: new DataTexture(new Uint8Array([128, 0, 0, 255]), 1, 1) }; // no track anywhere until the map is in
trackside.value.needsUpdate = true;
const wallPaint = { value: new DataTexture(new Uint8Array([0, 0, 0, 255]), 1, 1) }; // no paint until the picture is in
wallPaint.value.needsUpdate = true;
let asked = false;
function loadPictures() {
  if (asked || typeof document === 'undefined') return; // the tests have no page to load a picture into
  asked = true;
  const load = (url, into, setUp, without) =>
    new TextureLoader().load(url, (texture) => { setUp(texture); into.value = texture; }, undefined, () => console.error(`builtWear: ${url} did not load, so ${without}`));
  load(WEAR_URL, picture, (texture) => {
    texture.wrapS = texture.wrapT = RepeatWrapping;
    texture.anisotropy = 8;
  }, 'concrete and asphalt stay clean');
  load(WALL_PAINT_URL, wallPaint, (texture) => {
    texture.wrapS = RepeatWrapping;
    texture.anisotropy = 4;
  }, 'the walls beside the track stay bare');
  load(TRACKSIDE_URL, trackside, (texture) => {
    texture.minFilter = LinearFilter;
    texture.generateMipmaps = false;
  }, 'dry grass grows up to the rails');
  load(GRID_URL, gridAngles, (texture) => {
    texture.magFilter = texture.minFilter = NearestFilter; // an angle halfway between two cells means nothing
    texture.generateMipmaps = false;
  }, 'sidewalk joints lie north to south');
}

/** The wear's picture as a uniform, for the walls of buildings (wallWear.js): it is loaded once for both. */
export function wearPicture() {
  loadPictures();
  return picture;
}

const WEAR_GLSL = /* glsl */ `
  varying vec3 vWearAt; // the point in the world, metres
  varying vec3 vWearUp; // which way the surface faces
  uniform sampler2D wearGrain; // red runs, green cracks, blue soft patches
  #define WEAR_TURNED mat2( 0.8, -0.6, 0.6, 0.8 )
  float wearPatch( vec2 at ) { return 4.0 * texture2D( wearGrain, at ).b - 2.0; } // about -1 to 1
  float wearHash( vec2 p ) { return fract( sin( dot( p, vec2( 127.1, 311.7 ) ) ) * 43758.5453 ); }
  // A line this wide where x passes a whole number of steps: never thinner than a pixel, but fainter instead.
  float wearLine( float x, float step_, float wide, float px ) {
    float off = abs( fract( x / step_ + 0.5 ) - 0.5 ) * step_, w = max( wide, px );
    return ( 1.0 - smoothstep( 0.5 * w, 0.5 * w + px, off ) ) * min( 1.0, wide / w );
  }
  #if defined( WEAR_STREET ) || defined( WEAR_WALK ) || defined( WEAR_FREEWAY ) || defined( WEAR_SLAB )
  // How low paving lies, about -1.5 to 1.5, for the rain's puddles (placeLight.js): hollows some metres wide, long along the road.
  float rainNow(); // placeLight.js, further down the shader
  float lieAt( vec2 along, float mid ) { return rainNow() > 0.0 ? wearPatch( along / vec2( 97.0, 53.0 ) ) + 0.3 * mid : -1.0; } // a dry day reads no picture for it
  #endif
  #if defined( WEAR_STREET ) || defined( WEAR_WALK )
  uniform sampler2D streetGrid; // which way the streets run, a pixel to ${GRID.cellM} m
  // The point in metres along and across the streets there.
  vec2 alongStreets( vec2 east ) {
    float turn = texture2D( streetGrid, ( east - vec2( ${GRID.west}.0, ${GRID.south}.0 ) ) / vec2( ${GRID.cellM * GRID.wide}.0, ${GRID.cellM * GRID.high}.0 ) ).r * ${(255 * Math.PI / 180).toFixed(6)};
    float c = cos( turn ), s = sin( turn );
    return vec2( c * east.x + s * east.y, c * east.y - s * east.x );
  }
  #endif
  #if defined( WEAR_BALLAST ) || defined( WEAR_TRACKSIDE ) || defined( WEAR_TIES )
  uniform sampler2D trackMap; // trackside_map.py
  vec3 trackAt( vec2 p ) {
    return texture2D( trackMap, ( vec2( p.x, - p.y ) - vec2( ${GRID.west}.0, ${GRID.south}.0 ) ) / vec2( ${GRID.cellM * GRID.wide}.0, ${GRID.cellM * GRID.high}.0 ) ).rgb * 255.0;
  }
  // Trains shed rust between the rails, and the gravel beside them stays grey. BART's Cab Cam has it on the whole open line,
  // red to green 1.1 to 1.3 on screen, but for the straight past El Cerrito del Norte (s 38700 to 40600), which is grey.
  const vec3 TRACK_RUST = vec3( 0.98, 0.83, 0.81 );
  vec3 trackRust( vec2 p, float share ) {
    float grey = smoothstep( 21300.0, 21500.0, - p.y ) * smoothstep( 8200.0, 8500.0, p.x );
    return mix( vec3( 1.0 ), TRACK_RUST, share * ( 1.0 - grey ) * ( 0.9 + 0.2 * wearPatch( p / 23.0 ) ) );
  }
  #endif
  #if defined( WEAR_BALLAST ) || defined( WEAR_TRACKSIDE )
  // The gravel's own shade at a place: rusty in some stretches and grey in others, sooty in patches. 1 is the ballast's picture.
  vec3 gravelTone( vec2 p ) {
    float stretch = wearPatch( p / 910.0 ) + 0.5 * wearPatch( WEAR_TURNED * p / 230.0 ), mid = wearPatch( p / 37.0 );
    vec3 tint = mix( vec3( 0.72, 0.78, 0.80 ), vec3( 0.725, 0.785, 0.755 ), smoothstep( -0.8, 0.8, stretch ) );
    return tint * ( 1.0 + 0.16 * mid + 0.12 * wearPatch( WEAR_TURNED * p / 9.0 ) );
  }
  #endif
  // How stained a kind of concrete is: its patches, its dark runs, its rust. The pier caps at Daly City run brown
  // (walk video uTXzJitenEo). Freeway decks and the girders carry a few grey runs and no rust to be seen (the Cab Cam and the
  // film, s -14500, 20250, 24250, 24500), and at the airport, open since 2003, all of it is clean (photos of the terminal from 2006
  // to 2026 on Wikimedia Commons, the Cab Cam at s -17050 to -14350).
  #if defined( WEAR_DECK )
    #define WEAR_STAIN vec3( 0.6, 0.35, 0.1 )
  #elif defined( WEAR_GIRDER )
    #define WEAR_STAIN vec3( 0.7, 0.5, 0.25 )
  #elif defined( WEAR_COLUMN )
    #define WEAR_STAIN vec3( 0.8, 0.7, 0.5 )
  #elif defined( WEAR_HEADWALL ) // a mouth's face: dark runs from its top, some brown, as the walls beside it
    #define WEAR_STAIN vec3( 0.5, 0.6, 0.3 )
  #else // the walls from Colma to Daly City: nearly even, a few grey runs, brown only here and there (the film, s -4480 to -3510)
    #define WEAR_STAIN vec3( 0.3, 0.4, 0.25 )
  #endif
  #define WEAR_NEW_SOUTH 8600.0 // metres south of the map's middle, in the subway at South San Francisco
  #if defined( WEAR_WALL ) || defined( WEAR_HEADWALL )
  ${PAINT_FRAGMENT}
  #endif
  vec3 builtWear( vec3 colour ) {
  #if defined( WEAR_SLAB ) || defined( WEAR_BOARD )
    vec2 p = vWearAt.xz;
    float broad = wearPatch( p / 37.0 ), mid = wearPatch( WEAR_TURNED * p / 11.0 ), small = wearPatch( p / 3.1 );
    #ifdef WEAR_SLAB // rust from the rails in some stretches, grey dust in others (the Cab Cam, s 26500 and 36500), and dark drips
      float stretch = wearPatch( p / 910.0 ) + 0.5 * wearPatch( WEAR_TURNED * p / 230.0 );
      float drips = smoothstep( 0.5, 1.1, small + 0.4 * mid );
      wetLow = lieAt( p, small ) - 0.2;
      vec3 tint = mix( vec3( 1.0, 1.02, 1.12 ), vec3( 1.05, 0.94, 0.84 ), smoothstep( -0.8, 0.8, stretch ) );
      return colour * tint * ( 1.0 + 0.14 * broad + 0.12 * mid + 0.08 * small ) * ( 1.0 - 0.3 * drips );
    #else // brake dust lies on the board in patches
      float dust = smoothstep( -0.4, 1.0, mid + 0.6 * small );
      return colour * ( 1.0 + 0.06 * broad ) * mix( vec3( 1.0 ), vec3( 0.70, 0.66, 0.61 ), 0.2 + 0.75 * dust );
    #endif
  #else
    vec2 at = vMapUv * WEAR_UV_M;
  #if defined( WEAR_SCREEN )
    // Expanded metal, rusted dull brown (the Cab Cam at both mouths). Up close its holes are open; before they are finer than
    // the screen's pixels can show, they close and the mesh turns into its own mean colour, so it cannot shimmer.
    // rust_screen.py ACROSS, UP, doubled: its second row of diamonds sits between the first, so the holes stand half as far apart
    vec2 cells = fwidth( vMapUv ) * vec2( 16.0, 32.0 ); // holes to a pixel
    float even = smoothstep( 0.10, 0.30, max( cells.x, cells.y ) );
    vec4 whole = textureLod( map, vMapUv, 10.0 );
    #ifdef DECODE_VIDEO_TEXTURE // textures.js: the pictures are sent as they are, and the shader makes them linear
      whole = sRGBTransferEOTF( whole );
    #endif
    vec3 mean = diffuse * whole.rgb;
    if ( colour.r < 0.6 * mean.r * ( 1.0 - even ) ) discard;
    float high = WEAR_UV_M.y - at.y; // metres over the wall's top: glTF counts a picture down
    float panel = floor( at.x / 2.0 ), shade = wearHash( vec2( panel, 5.0 ) ); // a post every 2 m, and each panel has rusted its own way
    float runs = texture2D( wearGrain, vec2( at.x / 9.7 + 0.37 * panel, high / 8.0 ) ).r;
    float blotch = wearPatch( vec2( at.x / 13.0 + shade, high / 9.0 ) );
    vec3 rust = mix( vec3( 0.86, 0.90, 0.98 ), vec3( 1.10, 1.04, 0.96 ), shade );
    return mix( colour, mean, even ) * rust * ( 1.0 + 0.16 * blotch ) * ( 1.0 - 0.35 * runs ) * ( 0.84 + 0.16 * smoothstep( 0.0, 0.5, high ) );
  #elif defined( WEAR_BALLAST )
    vec3 track = trackAt( vWearAt.xz );
    float aside = abs( abs( track.r - 128.0 ) / 2.0 - track.g / 8.0 ); // metres from the middle of the nearer track
    return colour * gravelTone( vWearAt.xz ) * trackRust( vWearAt.xz, 1.0 - smoothstep( 0.9, 2.1, aside ) );
  #elif defined( WEAR_TIES )
    return colour * trackRust( vWearAt.xz, 1.0 );
  #elif defined( WEAR_TRACKSIDE )
    vec2 p = vWearAt.xz;
    vec3 track = trackAt( p );
    if ( track.b < 1.0 ) return colour;
    float past = abs( track.r - 128.0 ) / 2.0 - track.g / 8.0; // metres outside our two tracks, or less than none between them
    float off = past > 0.0 ? past : - 0.55 * past; // the trackbed goes on from one track to the other
    float inOpen = smoothstep( 90.0, 190.0, track.b );
    float mid = wearPatch( WEAR_TURNED * p / 23.0 ), small = wearPatch( p / 6.1 );
    vec3 bare = diffuse * texture2D( map, vMapUv ).rgb; // the ground's picture alone: its dark greys are asphalt, which stays
    float asphalt = ( 1.0 - smoothstep( 0.15, 0.175, bare.r ) ) * ( 1.0 - smoothstep( 0.08, 0.2, ( bare.g - 0.5 * ( bare.r + bare.b ) ) / max( bare.g, 0.001 ) ) );
    float out_ = off + 1.3 * mid + 0.7 * small; // the gravel's edge wanders
    float gravel = 1.0 - smoothstep( 4.6, 6.2, out_ ), trodden = 1.0 - smoothstep( 8.0, 15.0, out_ );
    // Weeds stand in the gravel in clumps, more of them away from the rails.
    float weeds = smoothstep( 0.55, 0.95, small + 0.45 * mid ) * smoothstep( 2.6, 4.2, off ) * 0.75;
    // Grass that was there stays in clumps, thinner toward the rails.
    float grassy = max( smoothstep( 0.34, 0.5, ( bare.r - bare.b ) / max( bare.r, 0.001 ) ), smoothstep( 0.08, 0.2, ( bare.g - 0.5 * ( bare.r + bare.b ) ) / max( bare.g, 0.001 ) ) );
    float kept = 0.85 * grassy * smoothstep( -0.4, 0.4, small + 0.7 * mid ) * smoothstep( 2.4, 4.4, abs( past ) );
    gravel *= 1.0 - kept;
    trodden *= 1.0 - 0.7 * kept;
    // Dustier and greyer than the bed between the rails: linear red over green is 1.1 to 1.2 there in the Cab Cam (s -2250, 24000,
    // 24250), where the bed has 1.25 and more. With the ground's close-up of stones (groundDetail.js, which has read it by now).
    vec3 dust = mix( vec3( 0.146, 0.133, 0.118 ), vec3( 0.153, 0.130, 0.108 ), smoothstep( -0.7, 0.7, wearPatch( p / 230.0 ) + 0.6 * mid ) );
    dust *= 1.0 + 0.14 * wearPatch( p / 37.0 ) + 0.12 * wearPatch( WEAR_TURNED * p / 9.0 ) + 0.08 * small;
    vec3 stones = mix( vec3( 0.205, 0.168, 0.145 ) * gravelTone( p ), dust, smoothstep( 1.8, 3.0, abs( past ) + 0.3 * small ) ) * ( 1.0 + 0.6 * groundNear.g + 0.22 * groundWide.g );
    vec3 weed = vec3( 0.115, 0.125, 0.055 ) * max( 1.0 + 0.95 * groundNear.r + 0.6 * groundWide.r, 0.25 );
    vec3 earth = mix( colour * vec3( 0.72, 0.70, 0.72 ), stones, 0.5 * smoothstep( 0.0, 0.8, mid ) );
    vec3 beside = mix( mix( colour, earth, trodden ), mix( stones, weed, weeds ), gravel );
    return mix( colour, beside, inOpen * ( 1.0 - asphalt ) );
  #else
  #if defined( WEAR_FREEWAY ) || defined( WEAR_STREET )
    vec2 p = vWearAt.xz;
    #ifdef WEAR_STREET
      vec2 q = alongStreets( vec2( vWearAt.x, - vWearAt.z ) );
    #else
      vec2 q = WEAR_TURNED * p;
    #endif
    float broad = wearPatch( p / 71.0 );
    vec3 near_ = texture2D( wearGrain, q / ${ROAD_M.toFixed(1)} ).rgb; // cracks, and patches of a metre or two
    float mid = 4.0 * near_.b - 2.0;
    float tone = 1.0 + 0.15 * broad + 0.10 * mid;
    tone *= 1.0 - 0.45 * near_.g * smoothstep( -0.5, 0.3, broad ); // the older stretches are cracked
    #ifdef WEAR_STREET // trenches dug up and filled again, one here and there, along the street or across it
      vec2 plot = floor( q / 13.0 ), in13 = q - 13.0 * plot;
      float dice = wearHash( plot );
      vec2 size = dice < 0.08 ? vec2( 3.0 + 80.0 * dice, 1.1 ) : vec2( 1.3, 2.0 + 40.0 * ( dice - 0.08 ) );
      vec2 to = in13 - vec2( 1.0 + 3.0 * wearHash( plot + 5.0 ), 1.0 + 6.0 * wearHash( plot + 9.0 ) ), soft = max( fwidth( p ).xy + fwidth( p ).yx, vec2( 0.03 ) );
      vec2 edge = smoothstep( vec2( 0.0 ), soft, min( to, size - to ) );
      float filled = step( dice, 0.16 ) * edge.x * edge.y;
      wetLow = lieAt( q, mid ) + 0.4 * filled; // rain stands in the hollows and the sunk patches
      tone *= 1.0 + filled * ( wearHash( plot + 2.0 ) < 0.7 ? -0.24 : 0.16 );
    #endif
    #ifdef WEAR_FREEWAY
      float lane = ( at.y * -1.0 + WEAR_UV_M.y - ${OUTSIDE_M} ) / ${LANE_M};
      float on = step( 0.0, lane ) * step( lane, WEAR_LANES );
      float side = ( fract( lane ) - 0.5 ) * ${LANE_M};
      float wheel = abs( side ) - 0.9;
      float streaks = wearPatch( vec2( at.y / 23.0, at.x / 290.0 ) ), worn = exp( -wheel * wheel / 0.07 );
      tone *= 1.0 - on * ( 0.17 * exp( -side * side / 0.10 ) + 0.09 * worn ) * ( 1.0 + 0.5 * streaks );
      tone *= 1.0 + 0.10 * ( 1.0 - on ) + 0.06 * streaks; // dust lies on the shoulders
      float gutter = min( mod( at.y, WEAR_UV_M.y ), WEAR_UV_M.y - mod( at.y, WEAR_UV_M.y ) );
      tone *= 1.0 - 0.28 * ( 1.0 - smoothstep( 0.35, 1.1, gutter ) ); // and dirt along the barrier's foot
      wetLow = lieAt( at, mid ) + 0.4 * on * worn + 0.9 * ( 1.0 - smoothstep( 0.2, 1.0, gutter ) ) - 0.3; // rain stands in the wheel paths and the gutter
    #endif
    return colour * clamp( tone, 0.5, 1.4 ) * mix( vec3( 1.0 ), vec3( 1.04, 1.0, 0.94 ), 0.5 + 0.5 * broad );
  #elif defined( WEAR_WALK )
    // Scored into squares of 5 ft, each its own shade, some darker from a tree or a drain.
    vec2 q = alongStreets( vec2( vWearAt.x, - vWearAt.z ) ), px = vec2( max( length( fwidth( vWearAt.xz ) ), 1e-4 ) );
    float level = smoothstep( 0.6, 0.85, normalize( vWearUp ).y ), shown = level * ( 1.0 - smoothstep( 0.1, 0.45, px.x ) );
    float small = wearPatch( WEAR_TURNED * q / 9.0 ), tone = 1.0 + 0.10 * wearPatch( q / 47.0 ) + 0.10 * small;
    wetLow = lieAt( q, small ) - 0.2; // a sidewalk drains to its gutter, but for a few hollows
    tone *= 1.0 + shown * 0.16 * ( wearHash( floor( q / 1.524 ) ) - 0.5 );
    tone *= 1.0 - 0.42 * level * max( wearLine( q.x, 1.524, 0.018, px.x ), wearLine( q.y, 1.524, 0.018, px.y ) );
    return colour * tone;
  #else
    vec3 n = normalize( vWearUp );
    float face = 1.0 - smoothstep( 0.55, 0.85, abs( n.y ) ), under = smoothstep( 0.55, 0.85, -n.y );
    #ifdef WEAR_COLUMN
      vec2 p = vec2( vWearAt.x + vWearAt.z, vWearAt.y ); // so no two columns are the same
    #else
      vec2 p = vec2( at.x, mix( at.y, vWearAt.y, face ) );
    #endif
    vec2 pxs = max( fwidth( p ), vec2( 1e-4 ) );
    float broad = wearPatch( p / 37.0 ), mid = wearPatch( WEAR_TURNED * p / 11.0 );
    vec3 stain = WEAR_STAIN * mix( vec3( 1.0 ), vec3( 0.6, 0.3, 0.0 ), step( WEAR_NEW_SOUTH, vWearAt.z ) );
    float tone = 1.0 + stain.x * ( 0.13 * broad + 0.10 * mid );
    // The runs twice, at two sizes, so their repeat does not show; more of them where the broad patches are dark.
    float runs = texture2D( wearGrain, vec2( p.x / ${RUNS_M[0].toFixed(1)}, p.y / ${RUNS_M[1].toFixed(1)} ) ).r;
    runs = max( runs * smoothstep( 0.9, -0.5, broad ), 0.8 * texture2D( wearGrain, vec2( p.x / 27.3 + 0.41, p.y / 13.1 ) ).r * smoothstep( 0.6, -0.8, mid ) );
    tone *= 1.0 - face * 0.55 * stain.y * runs;
    float rust = face * stain.z * runs * smoothstep( -0.1, 0.7, wearPatch( vec2( p.x / 53.0 + 0.2, 0.31 ) ) ); // some stretches run brown
    #ifndef WEAR_GIRDER // each lift of a pour dries to its own shade, and leaves a line
      vec2 lift = floor( vec2( p.x / 7.32, p.y / 2.44 ) );
      float shown = face * ( 1.0 - smoothstep( 0.1, 0.5, pxs.y / 2.44 ) );
      tone *= 1.0 + shown * 0.09 * ( wearHash( vec2( lift.y, 3.0 ) ) - 0.5 );
      tone *= 1.0 - shown * 0.30 * wearLine( p.y, 2.44, 0.025, pxs.y );
    #endif
    #ifdef WEAR_EVEN // the picture's own large blotches repeat on a long wall: divide them out and keep its grain
      tone *= textureLod( map, vMapUv, 10.0 ).g / max( textureLod( map, vMapUv, 5.0 ).g, 0.01 );
    #endif
    vec3 shade = colour * tone;
    #ifdef WEAR_BARRIER // a deck's concrete barrier: only its faces lean (above_ground_freeway.py BARRIER). Exhaust and tyres stain it
      // brown and blotchy between the pale slab under it and the grey road behind, and each pour's joint shows (the film, s 20500).
      float lean = smoothstep( 0.05, 0.09, n.y ) * ( 1.0 - smoothstep( 0.62, 0.7, n.y ) ), coping = smoothstep( 0.97, 0.99, n.y );
      float below = abs( mod( - at.y, 4.0 ) - 1.03 ) - 0.076; // metres down the face from its top
      float soot = 0.68 + 0.14 * mid + 0.18 * wearPatch( vec2( p.x / 5.3, 0.37 ) ) + 0.25 * smoothstep( 0.3, 0.9, below ) + 0.3 * runs;
      shade *= mix( vec3( 1.0 ), vec3( 0.62, 0.57, 0.515 ), max( lean, 0.7 * coping ) * clamp( soot, 0.0, 1.0 ) );
      shade *= 1.0 + lean * 0.12 * ( wearHash( vec2( floor( p.x / 6.1 ), 11.0 ) ) - 0.5 );
      shade *= 1.0 - 0.45 * max( lean, coping ) * wearLine( p.x, 6.1, 0.03, pxs.x );
    #endif
    #if defined( WEAR_COLUMN ) && !defined( WEAR_BARE ) // the foot, painted over as high as an arm reaches
      vec2 post = floor( ( vWearAt.xz - 0.75 * n.xz ) / 3.0 );
      float up = ( 1.0 - vMapUv.y ) * WEAR_UV_M.y - 0.5, reach = 1.9 + 1.0 * wearHash( post );
      float painted = step( 0.35, wearHash( post + 7.0 ) ) * ( 1.0 - smoothstep( reach, reach + max( 0.02, pxs.y ), up ) );
      shade = mix( shade, vec3( dot( shade, vec3( 0.333 ) ) ) * mix( 0.72, 1.18, wearHash( post + 3.0 ) ), 0.8 * painted );
    #endif
    #ifdef WEAR_WALL // the pale coping with the shade under its lip
      float lip = max( pxs.y, 0.02 ), coping = face * step( 0.0, at.y ) * ( 1.0 - smoothstep( 0.28, 0.28 + lip, at.y ) );
      shade *= 1.0 + 0.12 * coping - 0.42 * face * smoothstep( 0.28, 0.28 + lip, at.y ) * ( 1.0 - smoothstep( 0.34, 0.62, at.y ) );
      // The upper band of the wall from Colma to Daly City is fluted, with a dark groove under it. blender/wall_fittings.py marks
      // both by laying the picture 64 and 128 repeats to the left. Far off, the flutes even out to their own mean.
      float fluted = step( vMapUv.x, -1.0 ), groove = step( vMapUv.x, -100.0 );
      float flute = smoothstep( 0.35, 0.75, abs( fract( at.x / 0.135 ) - 0.5 ) * 2.0 );
      shade *= 1.0 - 0.34 * fluted * mix( flute, 0.45, smoothstep( 0.03, 0.09, pxs.x ) );
      shade *= mix( vec3( 1.0 ), vec3( 1.14, 1.18, 1.21 ), fluted ); // on the whole as bright as the wall under it, and a little cooler (the film, s -3510)
      shade *= 1.0 - 0.72 * groove;
    #endif
    #ifdef WEAR_WALL // and patches of paint over what was written on a wall
      if ( vPaint.y < 0.02 ) { // wallPaint.js has patches of its own
      vec2 cell = vec2( floor( p.x / 6.4 ), 1.0 );
      float x = fract( p.x / 6.4 ) * 6.4, long_ = 1.4 + 3.6 * wearHash( cell + 2.0 ), top = 1.3 + 1.5 * wearHash( cell + 4.0 );
      vec2 in_ = smoothstep( vec2( 0.0 ), max( pxs, vec2( 0.02 ) ), vec2( min( x - 0.6, 0.6 + long_ - x ), min( at.y - top, top + 1.5 - at.y ) ) );
      shade *= 1.0 + face * ( 1.0 - fluted ) * step( 0.72, wearHash( cell ) ) * in_.x * in_.y * mix( -0.20, 0.20, wearHash( cell + 6.0 ) );
      }
      shade = wallPaint( shade, p.x );
    #endif
    #ifdef WEAR_HEADWALL
      shade = wallPaint( shade, vWearAt.x - vWearAt.z );
    #endif
    shade = mix( shade, shade * vec3( 1.0, 0.70, 0.48 ), min( 1.0, 1.5 * rust ) );
    #ifdef WEAR_GIRDER // rust and brake dust lie on the deck nearly as thick as on the beds (the film, s -15226)
      shade *= mix( vec3( 1.0 ), vec3( 0.50, 0.38, 0.30 ) * ( 1.0 + 0.16 * broad + 0.14 * mid ), smoothstep( 0.85, 0.97, n.y ) );
    #endif
    return shade * ( 1.0 - 0.22 * under * ( 1.0 + 0.5 * mid ) );
  #endif
  #endif
  #endif
  }`;

/** Weather a model's concrete and asphalt. Light takes only the dust on the aerials' decks, which shine white without it, and the mouths' brown mesh, and none of the pictures (qualityLevels.js wear). @param {Iterable<import('three').Material>} materials */
export function addBuiltWear(materials) {
  for (const material of materials) {
    const built = builtSurface(material.name);
    if (!built || (!DETAIL.wear && built.kind !== 'GIRDER' && built.kind !== 'SCREEN') || (!material.map && !built.flat) || material.defines?.WEAR_UV_M) continue;
    if (DETAIL.wear) loadPictures();
    material.defines = { ...material.defines, [`WEAR_${built.kind}`]: '', WEAR_UV_M: `vec2( ${built.uvM.map((m) => m.toFixed(4)).join(', ')} )` };
    if (built.lanes) material.defines.WEAR_LANES = built.lanes.toFixed(1);
    if (built.even) material.defines.WEAR_EVEN = '';
    if (built.barrier) material.defines.WEAR_BARRIER = '';
    if (built.bare) material.defines.WEAR_BARE = '';
    const painted = built.kind === 'WALL' || built.kind === 'HEADWALL', screen = built.kind === 'SCREEN';
    const before = material.onBeforeCompile;
    const key = material.customProgramCacheKey;
    material.onBeforeCompile = (shader, renderer) => {
      before?.call(material, shader, renderer);
      shader.uniforms.wearGrain = picture;
      if (painted) shader.uniforms.wallPaintPicture = wallPaint;
      shader.uniforms.streetGrid = gridAngles;
      shader.uniforms.trackMap = trackside;
      shader.vertexShader = `varying vec3 vWearAt;\nvarying vec3 vWearUp;\n${painted ? 'varying vec2 vPaint;\n' : ''}${shader.vertexShader}`.replace(
        '#include <project_vertex>',
        `#include <project_vertex>\n\tvWearAt = ( modelMatrix * vec4( transformed, 1.0 ) ).xyz;\n\tvWearUp = mat3( modelMatrix ) * objectNormal;${painted ? PAINT_VERTEX : ''}`,
      );
      // after the picture's own varyings, which it reads
      shader.fragmentShader = shader.fragmentShader
        .replace('#include <map_pars_fragment>', `#include <map_pars_fragment>\n${WEAR_GLSL}`)
        // Over the ground's own detail beside the track, under it on streets.
        .replace(built.kind === 'TRACKSIDE' ? GROUND_DONE : '#include <color_fragment>', (found) => `${found}\n\tdiffuseColor.rgb = builtWear( diffuseColor.rgb );`);
      // Much of the sun goes through the open mesh, and light from the ground behind comes back, so its two sides differ less than a solid wall's.
      // Fitted to the Cab Cam at s 27474: about (100, 62, 48) on screen in the sun and (67, 45, 35) in the shade.
      if (screen) shader.fragmentShader = shader.fragmentShader.replace('#include <aomap_fragment>', '#include <aomap_fragment>\n\treflectedLight.directDiffuse *= vec3( 0.15, 0.115, 0.09 );\n\treflectedLight.indirectDiffuse *= 3.4;');
      if (!shader.fragmentShader.includes('= builtWear(')) console.error(`builtWear: no place for the wear in ${material.name}`);
    };
    material.customProgramCacheKey = () => `${key?.call(material) ?? ''}built wear`;
    material.needsUpdate = true;
  }
}
