// Daylight by place. The light in a tunnel is its own, and the light outside is the sky's,
// but the scene has one sun, one sky and one fog. They used to be dimmed for the whole world by
// where the camera was: from inside a tunnel the hills past the portal stood in the dark until the
// last 25 m, then everything lit up at once. Here each pixel works out its own daylight:
//
//   OUTDOORS  open-air scenery is always in daylight, and fades into the day's haze
//   (others)  the trains, the track, the tunnels and the stations have full daylight in the open and
//             lose it over DAYLIGHT.rampM behind the nearest tunnel mouths
//   CAB_LIT   the cab takes its sky from cabLight.js, which eases it over time
//   CAR_LIT   the cars take a station's own light in a station (carBatch.js trainLight)
//   STEEL     the car sides' bare steel takes it greyer
//   RIDER     a passenger in a car: the sun where it comes in at a window, as on the car's own surfaces
//   STATION_HALL a station's own surface (stationProbe.js), which gets wet in the rain where the sky reaches it
//   PROBE_LIT mirrors a picture taken where it stands, as bright in a tunnel as in the open: a station's
//             polished walls their own hall (stationProbe.js), a saloon's windows the saloon (saloonGlass.js)
//   GLASS     a see-through pane, which mirrors as much as glass does
//   TUNNEL    the lining's baked light, which looks darker to an eye used to the sun, and from a seat in a lit car
//
// A tunnel mouth is a plane across the track there. Only the nearest one on either side of the
// camera counts, and only within NEAR_M: the track curves, so a far one's plane could cut through
// the place the camera is at. Seen from the open, a short tunnel ends within NEAR_M too: it is day again
// past it, and again past the one after.
//
// The eye (or the film's camera) gets used to the light over a second or so: seen from the dark the
// day outside is glaring, and seen from the day a tunnel is black. `adapt` carries that.
//
// (A station past a mouth more than NEAR_M off stays dark until the mouth comes within it.)
//
// This patches three.js's shader chunks, so it must be imported before any material compiles
// (environment.js imports it). Light levels only: no geometry is made here.
import { Color, CustomBlending, NormalBlending, OneFactor, OneMinusSrcAlphaFactor, ShaderChunk, ShaderLib, SrcAlphaFactor, Vector3, ZeroFactor } from 'three';
import { DAYLIGHT } from './config.js';
import { LAMP_GLSL, LAMPS } from './lampLight.js';
import { HALL_GLSL } from './sfoHall.js';
import { COVER_SHAPE } from './coverMap.js';

const NEAR_M = 400;
const STEEL_TINT = 0.25; // the share of a station light's colour that bare steel shows (see STEEL below)
const IN_THE_OPEN = -1e4; // a depth into a tunnel that is certainly outside it
const DEEP = 1e4; // and one that is certainly deep inside
const NO_END = 1e6; // farther in than any point
const LAMPS_INSIDE = 0.2; // the share of the street and station lamps' light that comes in at the windows of a cab or a car, by eye
const WINDOW_BAND_M = 1.2; // how far over and under the windows their light fades on the lining, by eye

// The numbers every material reads, shared by all of them. three.js copies a material's uniforms
// when it compiles, but leaves a typed array alone, so writing here reaches them all.
export const PLACE = {
  mouthA: new Float32Array(4), // a tunnel mouth: the way into the tunnel (world), and its offset
  mouthB: new Float32Array(4),
  // how deep behind a mouth its tunnel ends (x), the next one begins (y), and that one ends (z)
  beyondA: new Float32Array(3).fill(NO_END),
  beyondB: new Float32Array(3).fill(NO_END),
  // x: 1 while the camera is in a tunnel (a pixel is in daylight if it is out of either mouth), else 0
  // y: how bright the day looks; z: 1 while the cars take a station's light; w: how bright a lining looks
  dayLevels: new Float32Array([0, 1, 0, 1]),
  // x: how much of its own light a lining shows (LOOK.tunnelWalls); y: what the car's windows throw on it, or less than 0
  // where the fill light is not the windows' (every view but a seat); z: what the car's own surfaces take of the fill
  // light, so that from a seat they keep a tunnel's in the open air
  wallLevels: new Float32Array([1, -1, 1]),
  // x: 1 at the quality levels where the trains' windows and saloon floors look as in photos (qualityLevels.js saloonLook), else 0
  // y: how bright a lining looks to an eye that is not used to a platform's lamps
  saloonLook: new Float32Array([0, 1]),
  // The time of day (dayTime.js): the colour of the haze; and the sky's strength, how far the lamps are on, the sun's strength, and how much brighter a train's saloon looks from outside.
  haze: new Float32Array(new Color(DAYLIGHT.hazeColour).toArray()),
  // Where the haze of the open air begins and where it hides everything, in metres: the day's, or the weather's (weather.js).
  hazeRange: new Float32Array([DAYLIGHT.hazeNearM, DAYLIGHT.hazeFarM]),
  // The weather (weather.js, environment.js): x how wet the open air is, y the rain on the cab's glass, z the clock, w the wind.
  weather: new Float32Array(4),
  hour: new Float32Array([1, 0, 1, 0]),
  // In a station, the hall that the trains' windows mirror (carBatch.js trainLight): where its picture was
  // taken, and w 2 with its own box (stationHalls.js), 1 with the assumed one, else 0; and the way along its track, level.
  hall: new Float32Array(4),
  hallAlong: new Float32Array([0, 0, 1]),
  // and its box round where the picture was taken: [across, up, along] in metres, the near sides and the far ones
  hallMin: new Float32Array(3),
  hallMax: new Float32Array(3),
};

const IN_SHADERS = Object.keys(PLACE);
// The operator's wiper, which only the cab's glass reads (cabRain.js): how long ago the last wipe set off, how long
// ago the one before it did (0 while it rests), how hard it rains and how far it sweeps (weather.js wiperAt).
PLACE.wiper = new Float32Array(4);
// The unit vector toward the sun, for the shadows (sunShadows.js, ambientOcclusion.js), which no material reads.
PLACE.sunToward = new Float32Array(new Vector3(...DAYLIGHT.sunDirection).normalize().toArray());

/** The daylight at a depth behind each mouth, in GLSL; ambientOcclusion.js uses it too. */
export const DAY_GLSL = /* glsl */ `
  float dayBehind(float depthM) { return 1.0 - smoothstep(0.0, ${DAYLIGHT.rampM.toFixed(1)}, depthM); }
  // Metres into a tunnel, for a point this far behind its near mouth.
  float depthIn(float behindM, vec3 beyond) {
    return max(min(behindM, beyond.x - behindM), min(behindM - beyond.y, beyond.z - behindM));
  }
  float dayBetween(float depthA, float depthB, float inTunnel) {
    float a = dayBehind(depthIn(depthA, beyondA)), b = dayBehind(depthIn(depthB, beyondB));
    return inTunnel > 0.5 ? max(a, b) : min(a, b);
  }`;

function patch(chunk, find, replacement) {
  if (!ShaderChunk[chunk].includes(find)) throw new Error(`three.js changed ${chunk}: daylight by place needs a new anchor`);
  ShaderChunk[chunk] = ShaderChunk[chunk].replace(find, () => replacement);
}

// The shares of the sun and of the sky this pixel gets. textures.js multiplies the sky's by skyHere.
ShaderChunk.common += '\nfloat sunHere = 1.0, skyHere = 1.0, steelGrey = 0.0, wetLow = -1.0;\nvec3 sunLight = vec3( 0.0 ); // what the sun gives this pixel straight\n';

// The share of the open sky a point under a deck does not see, baked offline (sky_cover.py). A mesh without it reads 0: open.
// Or, with COVER_MAP, read from the station's roof map by the pixel's place (coverMap.js): only between a little under the
// floor and the roof's underside, and a little out along the pixel's facing, so the roof's top and the deck's outer side stay open.
const VARYING_COVER = '#if defined( SKY_COVER ) && !defined( COVER_MAP )';
ShaderChunk.uv_pars_vertex += `\n${VARYING_COVER}\n\tattribute float _cover;\n\tvarying float vCover;\n#endif\n`;
ShaderChunk.uv_pars_fragment += `
${VARYING_COVER}
	varying float vCover;
#elif defined( COVER_MAP )
	uniform sampler2D coverMap;
	uniform vec2 coverOrigin, coverAlong, coverAcross;
	uniform vec4 coverLevel, coverTune;
	float vCover = 0.0, coverShare = 0.0; // the light's cover; the share of the sky the roof hides, which keeps the rain off
	float coverHere( vec3 fromEye, vec3 facing ) {
		vec3 world = cameraPosition + fromEye * mat3( viewMatrix );
		vec2 d = world.xz + ( facing * mat3( viewMatrix ) ).xz * ${COVER_SHAPE.lookM.toFixed(2)} - coverOrigin;
		vec2 uv = vec2( dot( d, coverAlong ), dot( d, coverAcross ) );
		if ( coverLevel.w < 0.5 ) { coverShare = 1.0; return 0.0; } // no wet floor before its roof is known
		if ( any( lessThan( uv, vec2( 0.0 ) ) ) || any( greaterThan( uv, vec2( 1.0 ) ) ) ) return 0.0;
		vec2 here = texture2D( coverMap, uv ).rg; // the share covered, the roof's underside
		float over = world.y - coverLevel.x - coverLevel.y * uv.x; // over the platform floor
		if ( over > here.g * 255.0 * coverLevel.z + ${COVER_SHAPE.overM.toFixed(2)} ) return 0.0;
		coverShare = here.r;
		return over < - ${COVER_SHAPE.belowM.toFixed(2)} ? 0.0 : here.r * coverTune.x;
	}
#endif
`;
ShaderChunk.uv_vertex += `\n${VARYING_COVER}\n\tvCover = _cover;\n#endif\n`;
ShaderChunk.normal_fragment_maps += '\n#ifdef COVER_MAP\n\tvCover = coverHere( - vViewPosition, normal );\n#endif\n';

// Where the point is from the camera, for the haze's height.
ShaderChunk.fog_pars_vertex += '\n#ifdef USE_FOG\n\tvarying vec3 vHazeView;\n#endif\n';
patch('fog_vertex', 'vFogDepth = - mvPosition.z;', 'vFogDepth = - mvPosition.z;\n\tvHazeView = mvPosition.xyz;');

ShaderChunk.fog_pars_fragment += `
#ifdef USE_FOG
varying vec3 vHazeView;
// How much haze a path between heights a and b holds for its length, against one at sea level.
float hazeDensity(float a, float b) {
  float low = max(min(a, b), 0.0), high = max(max(a, b), 0.0), H = ${DAYLIGHT.hazeScaleM.toFixed(1)};
  float atLow = exp(-low / H);
  return high - low < 1.0 ? atLow : H * (atLow - exp(-high / H)) / (high - low);
}
#endif
uniform vec4 dayLevels;
uniform vec3 wallLevels;
uniform vec2 saloonLook;
uniform vec3 haze;
uniform vec2 hazeRange;
uniform vec4 weather;
uniform vec4 hour;`;

ShaderChunk.lights_pars_begin = `
#define NIGHT_GLOW vec3( ${DAYLIGHT.nightGlow.map((v) => v.toFixed(3)).join(', ')} )
uniform vec4 mouthA, mouthB;
uniform vec3 beyondA, beyondB;
${DAY_GLSL}
${LAMP_GLSL}
#ifdef ROOFED
#define HALL_LAMPS vec3( 1.08, 1.03, 0.88 ) // on the track deck in the hall, by eye beside the platform's edge
bool underRoof = false;
${HALL_GLSL}
#endif
float daylightAt(vec3 viewPoint) {
  vec3 away = viewPoint * mat3(viewMatrix); // from the camera to the point, in the world
  return dayBetween(dot(mouthA.xyz, away + cameraPosition) + mouthA.w, dot(mouthB.xyz, away + cameraPosition) + mouthB.w, dayLevels.x);
}
float windowLight(vec3 viewPoint, vec3 normal) {
  if (wallLevels.y < 0.0) return 1.0;
  float up = (viewPoint * mat3(viewMatrix)).y / ${WINDOW_BAND_M.toFixed(1)}; // from the eye, which is at the windows' height
  return wallLevels.y * exp(-up * up) / max(abs(dot(viewPoint, normal)), 1.0);
}
${ShaderChunk.lights_pars_begin}`;

// Wet surfaces in rain, as Lagarde works them out ("Water drop 3b, physically based wet surfaces", 2013,
// https://seblagarde.wordpress.com/2013/04/14/water-drop-3b-physically-based-wet-surfaces/): water fills a rough, porous
// surface's pores, so it turns darker, down to 0.2 of its colour soaked, and smoother; metal does not darken. How porous
// a surface is he reads from its roughness, 0.5 to 0.9. Where water lies on level ground it is a film, flat and nearly
// a mirror. Rain falls on what faces up: in cab rides and platform films in the rain the paths, ballast and platforms
// turn dark and shine while walls and plants barely change, so a wall keeps
// WALL_WET of the wet and leaves none. Out of the rain (a tunnel, an underground station) nothing is wet, and the
// insides of the cab and the cars never are. The first try at this read as snow because the wet
// roofs mirrored the clear day's sky; under cloud they now mirror a grey one (skyPhoto.js overcastLight).
const WALL_WET = 0.3; // by eye against stills of those films
const FILM_ROUGHNESS = 0.06; // water lying on level ground: the sky's sheen as sharp as on the 2018 rain ride's platforms
// Rain leaves an even film on all paving, and puddles only where the ground lies low. On the 2018 ride (I6tJzi9FQKY at 182.5
// to 285.5 s) and the 2022 one (8tB4wf7Bnds at 131.5 to 153.5 s) an open platform is one dark, dull sheen from end to end, with long
// soft reflections; a crosswalk photographed in the rain (Commons, "Liquid crosswalk", fotogail) is the same, with water in a sunk joint.
// The film is the same at every quality level. builtWear.js says how low the ground lies (wetLow) from pictures it reads anyway.
const FILM_SHEEN = 0.24; // the film's roughness: the paving's grain still breaks it
const FILM_MIRROR = 0.5; // how much of a puddle's mirror it has, by eye
const PUDDLE_FROM = 0.85, PUDDLE_FULL = 1.35; // the lowest 10% of a street or so has water in a storm, 3% of it deep; the shore between is soft
const LIGHT_RAIN = 0.3; // how much lower the ground must lie with no rain than in a storm
const SOAKED_GROUND = 0.12; // gravel, earth and grass drain: hardly any film
const DAMP_DARK = 0.85; // how far wet paving darkens, of what its pores could take
const RINGS_M = 0.45, RINGS_TO_M = 0.02; // the drops' rings: one to a square this wide, and gone where a pixel covers this much
const PUDDLE_GLSL = /* glsl */ `
float rainNow() { return weather.x; } // for builtWear.js, whose lines stand above the uniform
float wetHash( ivec2 at ) { // by whole numbers, so it is as fine 20 km from the map's middle
	uvec2 q = uvec2( at ) * uvec2( 1597334673u, 3812015801u );
	return float( ( ( q.x ^ q.y ) * 1597334673u ) >> 8 ) / 16777215.0;
}
// How the rings of falling drops tilt the water at a place (metres): two layers of squares, each with a ring that grows and fades.
vec2 dropRings( vec2 ground ) {
	vec2 tilt = vec2( 0.0 );
	for ( int i = 0; i < 2; i ++ ) {
		vec2 p = ground / ${RINGS_M.toFixed(2)} + 0.37 * float( i ), cell = floor( p );
		ivec2 at = ivec2( cell ) + 57 * i;
		float t = 1.3 * weather.z + wetHash( at ), drop = floor( t ), age = t - drop;
		ivec2 dice = at + ivec2( 31, 17 ) * int( drop );
		vec2 off = p - cell - 0.3 - 0.4 * vec2( wetHash( dice ), wetHash( dice + 101 ) );
		float r = length( off ), wave = clamp( 36.0 * ( r - 0.3 * age ), - PI, PI );
		tilt += off / max( r, 0.01 ) * sin( wave ) * ( 1.0 - age ) * ( 1.0 - age );
	}
	return tilt;
}`;
ShaderChunk.lights_physical_pars_fragment = `${PUDDLE_GLSL}\n${ShaderChunk.lights_physical_pars_fragment}`;
// The film's share is kept for the frame's alpha (WET_MARK below), where the reflection pass (wetReflection.js) finds it.
ShaderChunk.lights_physical_fragment = `float wetFilm = 0.0;
#if !defined( CAB_LIT ) && !defined( CAR_LIT ) && !defined( RIDER ) && !defined( GLASS ) && !defined( LEAF_GLOW ) && ( !defined( PROBE_LIT ) || defined( STATION_HALL ) )
{
	float faceUp = clamp( dot( normal, viewMatrix[ 1 ].xyz ), 0.0, 1.0 ); // the world's up, turned into view space
	#ifdef OUTDOORS
		float wetHere = weather.x;
	#else
		float wetHere = weather.x * daylightAt( - vViewPosition );
	#endif
	#if defined( CLOSED_STATION ) || defined( IN_HALL )
		wetHere = 0.0; // no rain comes in, also where the line outside counts as open air: SFO, an end of San Bruno and of Balboa Park
	#elif defined( COVER_MAP )
		wetHere *= 1.0 - smoothstep( 0.15, 0.55, coverShare ); // dry under the roof, whatever the light's cover
	#elif defined( SKY_COVER )
		wetHere *= 1.0 - vCover;
	#endif
	#ifdef BOARDING
		wetHere *= 1.0 - boarded; // in a car's doorway, on the way to a rider's light, which takes no rain (people.js)
	#endif
	wetHere *= mix( ${WALL_WET.toFixed(2)}, 1.0, faceUp );
	float level = pow( faceUp, 8.0 );
	float paving = 1.0, puddle = 0.0; // the film lies on paving, puddles in its low places
	#if defined( MOVES )
		puddle = 1.0; // a car's roof
	#elif defined( WEAR_BALLAST ) || defined( WEAR_TIES ) || defined( WEAR_BOARD ) // gravel drains, the contact rail's cover is round
		paving = 0.0;
	#else
		#ifdef GROUND_PAVED // earth and grass (groundDetail.js)
			paving = GROUND_PAVED;
		#endif
		if ( metalnessFactor > 0.3 ) paving = 0.0; // water runs off a rail
		if ( wetHere * level * paving > 0.02 ) {
			puddle = smoothstep( ${PUDDLE_FROM.toFixed(2)}, ${PUDDLE_FULL.toFixed(2)}, wetLow - ${LIGHT_RAIN.toFixed(2)} * ( 1.0 - weather.x ) );
			vec2 ground = ( cameraPosition - vViewPosition * mat3( viewMatrix ) ).xz, groundStep = fwidth( ground );
			float near = 1.0 - smoothstep( ${(0.3 * RINGS_TO_M).toFixed(3)}, ${RINGS_TO_M.toFixed(3)}, max( groundStep.x, groundStep.y ) );
			vec3 flat_ = viewMatrix[ 1 ].xyz;
			if ( near > 0.0 ) {
				vec2 tilt = near * mix( 0.03, 0.14, puddle ) * dropRings( ground );
				flat_ = normalize( flat_ + mat3( viewMatrix ) * vec3( tilt.x, 0.0, tilt.y ) );
			}
			normal = normalize( mix( normal, flat_, wetHere * level * mix( 0.4, 1.0, puddle ) ) ); // the water is flatter than what it lies on
		}
	#endif
	float porosity = clamp( ( roughnessFactor - 0.5 ) / 0.4, 0.0, 1.0 );
	float soaked = mix( 1.0, 0.2, ( 1.0 - metalnessFactor ) * porosity );
	diffuseColor.rgb *= mix( 1.0, soaked, wetHere * mix( 1.0, mix( ${DAMP_DARK.toFixed(2)}, 1.0, puddle ), level ) );
	roughnessFactor *= mix( 1.0, soaked, 0.5 * wetHere ); // his gloss, 1 - roughness, toward water's
	float sheen = mix( min( roughnessFactor, ${FILM_SHEEN.toFixed(2)} ), ${FILM_ROUGHNESS.toFixed(2)}, puddle );
	roughnessFactor = mix( roughnessFactor, sheen, wetHere * level * mix( ${SOAKED_GROUND.toFixed(2)}, 1.0, max( paving, puddle ) ) ); // the film on level ground, smooth or porous (Lagarde)
	wetFilm = wetHere * level * paving * mix( ${FILM_MIRROR.toFixed(2)}, 1.0, puddle ); // how much of it the film covers: water's own reflectance is Fresnel's (wetReflection.js)
}
#endif
${ShaderChunk.lights_physical_fragment}`;

// A pixel of the film writes -WET_MARK times its share into the frame's alpha: between a car's mark (below -0.5) and
// everything else's (1, or above it for a light source), so wetReflection.js mirrors the scene in it and nothing else.
export const WET_MARK = 0.45;
ShaderChunk.opaque_fragment += `
#if defined( OPAQUE ) && defined( STANDARD )
	if ( wetFilm > 0.02 && abs( gl_FragColor.a - 1.0 ) < 0.01 ) gl_FragColor.a = - ${WET_MARK.toFixed(2)} * wetFilm;
#endif`;

// The red that the door lamps throw on the car's side (carBatch.js) is lost in daylight: photos with the lamps lit show two sharp
// points and hardly any red on the steel by day (Commons 67927187, 67933123), and a real glow at dusk (80644044).
const LAMP_ON_PAINT_LOST_BY_DAY = 0.85;
const FIRST = 'vec3 geometryPosition = - vViewPosition;';
patch('lights_fragment_begin', FIRST, `${FIRST}
vec3 lampsHere = vec3( 0.0 );
#ifdef OUTDOORS
	sunHere = skyHere = dayLevels.y;
#else
	float day = daylightAt( geometryPosition );
	sunHere = day * dayLevels.y;
	#if defined( CAB_LIT ) || defined( PROBE_LIT )
		skyHere = 1.0;
	#elif defined( CAR_LIT )
		skyHere = mix( sunHere, 1.0, dayLevels.z );
	#else
		skyHere = sunHere;
	#endif
#endif
#ifdef ROOFED // no sun comes into a closed hall
	underRoof = insideHall( geometryPosition * mat3( viewMatrix ), cameraPosition );
	if ( underRoof ) {
		sunHere = 0.0;
		#ifdef OUTDOORS // nor any sky onto the track deck that runs into it
			skyHere = 0.0;
		#endif
	}
#endif
#ifdef IN_HALL // the hall under an aerial station: the shadow took the sun's light there but left its shine, and floors burned out white
	sunHere = 0.0;
#endif
#ifdef LAMP_ON_PAINT
	diffuseColor.a *= 1.0 - ${LAMP_ON_PAINT_LOST_BY_DAY.toFixed(2)} * sunHere * hour.x;
#endif
#ifdef STEEL
	steelGrey = ${(1 - STEEL_TINT).toFixed(2)} * dayLevels.z;
#endif
#ifdef SKY_COVER
	skyHere *= 1.0 - vCover;
#endif`);

// Bare steel in a station. The station's reflection picture (stationProbe.js) is caught over the
// trackway, where it sees mostly brick, trackbed and dark walls, so the car sides mirrored them bronze. An
// eye or a camera takes the warm lamps for white: on photos the sides read silver, warmer only at the foot,
// where they mirror the yellow strip (Wikimedia Commons 194890618 Civic Center, 187944673
// Lake Merritt, and a pair at Glen Park). So there the
// steel keeps STEEL_TINT of the light's colour, at the same brightness: steelGrey is set per pixel above,
// before three.js reads the reflection picture. Fitted by eye to those photos. In the open the sky's colour stays.
const ENV_READ = /vec4 envMapColor = textureLod\( envMap, [^;]+;/g;
if (!ENV_READ.test(ShaderChunk.envmap_physical_pars_fragment)) {
  throw new Error('three.js changed envmap_physical_pars_fragment: the steel in a station needs a new anchor');
}
ShaderChunk.envmap_physical_pars_fragment = ShaderChunk.envmap_physical_pars_fragment.replace(ENV_READ, (read) => `${read}
		#ifdef STEEL
			envMapColor.rgb = mix( envMapColor.rgb, vec3( dot( envMapColor.rgb, vec3( 0.2126, 0.7152, 0.0722 ) ) ), steelGrey );
		#endif`);

// The sun is the only directional light: what its loop adds is the sun's own light on the pixel.
patch('lights_fragment_begin', '\tDirectionalLight directionalLight;', `\tDirectionalLight directionalLight;
	vec3 beforeSun = reflectedLight.directDiffuse + reflectedLight.directSpecular;`);
const AFTER_SUN = '#if ( NUM_RECT_AREA_LIGHTS > 0 ) && defined( RE_Direct_RectArea )';
patch('lights_fragment_begin', AFTER_SUN, `#if ( NUM_DIR_LIGHTS > 0 ) && defined( RE_Direct )
	sunLight = reflectedLight.directDiffuse + reflectedLight.directSpecular - beforeSun;
#endif
${AFTER_SUN}`);

const SUN = 'getDirectionalLightInfo( directionalLight, directLight );';
patch('lights_fragment_begin', SUN, `${SUN}
		directLight.color *= sunHere;`);

// The fill light follows the camera (environment.js): stronger in a tunnel, above all for the outside
// view. The open-air scenery keeps the day's.
const linear = (colour) => `vec3(${colour.toArray().map((v) => v.toFixed(4)).join(', ')})`;
const FILL = 'irradiance += getHemisphereLightIrradiance( hemisphereLights[ i ], geometryNormal );';
// Under cover the sky's light gives way to what the sunlit ground round the deck throws in: the ground's colour times the sun's light
// on level ground, COVER_BOUNCE of it, by eye against the video's concrete under del Norte's deck. It comes from below and
// the sides, so a ceiling takes it fully and a floor half.
const COVER_BOUNCE = 0.35;
ShaderChunk.lights_pars_begin += `
#ifdef SKY_COVER
	#define SKY_SEEN ( 1.0 - vCover )
#else
	#define SKY_SEEN 1.0
#endif
#ifdef SKY_COVER
	#ifdef COVER_MAP
		#define COVER_BOUNCE coverTune.y
	#endif
	#ifndef COVER_BOUNCE
		#define COVER_BOUNCE ${COVER_BOUNCE.toFixed(2)}
	#endif
	vec3 coverBounce( vec3 normal ) {
		#if NUM_DIR_LIGHTS > 0
			vec3 up = viewMatrix[ 1 ].xyz;
			float sunOnGround = max( dot( directionalLights[ 0 ].direction, up ), 0.0 );
			float fromBelow = 0.75 - 0.25 * dot( normal, up );
			vec3 ground = ${linear(new Color().setRGB(...DAYLIGHT.groundBounce))};
			#ifdef COVER_MAP
				ground = mix( ground, vec3( dot( ground, vec3( 0.2126, 0.7152, 0.0722 ) ) ), coverTune.z );
			#endif
			return vCover * dayLevels.y * COVER_BOUNCE * fromBelow * sunOnGround * directionalLights[ 0 ].color * ground;
		#else
			return vec3( 0.0 );
		#endif
	}
#endif`;
patch('lights_fragment_begin', FILL, `#ifdef OUTDOORS
			#ifdef SKY_COVER
				irradiance += coverBounce( geometryNormal );
			#endif
			irradiance += SKY_SEEN * dayLevels.y * hour.x * ${DAYLIGHT.ambient.toFixed(3)} * mix( ${linear(new Color().setRGB(...DAYLIGHT.groundBounce))}, ${linear(new Color(DAYLIGHT.fillColour))}, 0.5 * dot( geometryNormal, hemisphereLights[ i ].direction ) + 0.5 );
			irradiance += SKY_SEEN * dayLevels.y * hour.y * NIGHT_GLOW * ( 0.75 + 0.25 * dot( geometryNormal, hemisphereLights[ i ].direction ) );
			#ifdef ROOFED // by day the hall's lamps light what is outdoors in it
				if ( underRoof ) irradiance = ( 1.0 - hour.y ) * HALL_LAMPS;
			#endif
		#elif defined( TUNNEL )
			irradiance += windowLight( geometryPosition, geometryNormal ) * getHemisphereLightIrradiance( hemisphereLights[ i ], geometryNormal );
		#elif defined( SALOON ) // the car's inside, lit by its lamps the same in a tunnel and in the open air
			irradiance += wallLevels.z * getHemisphereLightIrradiance( hemisphereLights[ i ], geometryNormal );
		#elif defined( BOARDING ) // through a doorway from the platform's light to the saloon's (people.js)
			irradiance += mix( 1.0, wallLevels.z, boarded ) * getHemisphereLightIrradiance( hemisphereLights[ i ], geometryNormal );
		#else
			${FILL}
		#endif
		if ( hour.y > 0.0 ) { // the lamps, once they are on; in a tunnel there are none of these
			#ifdef OUTDOORS
				float open = 1.0;
			#else
				float open = day;
			#endif
			#if defined( CAB_LIT ) || defined( SALOON )
				open *= ${LAMPS_INSIDE.toFixed(2)};
			#elif defined( BOARDING )
				open *= mix( 1.0, ${LAMPS_INSIDE.toFixed(2)}, boarded );
			#endif
			lampsHere = hour.y * open * lampLight( geometryPosition * mat3( viewMatrix ) + cameraPosition, dot( geometryNormal, hemisphereLights[ i ].direction ) );
			irradiance += lampsHere;
		}
		#ifdef HALL_LIT // under the roof only the hall's lamps, day and night; lamps.bin leaves them out, as the walls have them baked
			if ( underRoof ) irradiance = HALL_LAMPS * mix( 1.0, smoothstep( 0.0, 15.0, intoHall( geometryPosition * mat3( viewMatrix ), cameraPosition ) ), hour.y ); // after dark they fade out toward the hall's open end
		#endif`);

// Bare metal throws back no soft light, only what it mirrors: without this the trains' steel sides stay black beside
// a lit platform. Brushed metal blurs the lamps and the lit floor into one even light; a smooth pane or chrome would
// mirror the lamps themselves, which are not in its picture, so it gets none. Nor does what is no metal: a matt
// platform floor turned nearly white under its lamps.
const MIRRORED = 'vec3 radiance = vec3( 0.0 );';
patch('lights_fragment_begin', MIRRORED, 'vec3 radiance = lampsHere * RECIPROCAL_PI * smoothstep( 0.2, 0.4, material.roughness ) * metalnessFactor;');

// From a seat the fill light stands for the car's own windows: a band on the nearest wall at their height, fading with
// the wall's distance as a long strip's light does. The lamps keep their light: they are the only plain colours over 1.
ShaderChunk.emissivemap_fragment += `
#ifdef TUNNEL
	#ifdef USE_EMISSIVEMAP
		totalEmissiveRadiance *= wallLevels.x;
	#else
		if ( max( emissive.r, max( emissive.g, emissive.b ) ) <= 1.0 ) totalEmissiveRadiance *= wallLevels.x;
	#endif
#endif`;

// A train's window in a station. The hall's picture was taken from one point and is read as if endlessly
// far away, so the platform in the glass stood still as the train went by. Here the ray from the pane ends on the
// hall's walls, floor or ceiling, taken as a box along the track round where the picture was taken, and the picture
// is looked up toward that point, as saloonGlass.js does for the saloon. The hall's size is ASSUMED, by eye: a platform
// 700 ft long (https://vta.gov/faq/how-did-stations-get-designed-way-they-are), walls 8 m to either side of the trackway, the floor 3 m
// under the picture and the ceiling 4 m over it.
// A station with a polished floor has its own box, measured from its model (stationHalls.js).
export const HALL_BOX = { min: [-8, -3, -110], max: [8, 4, 110] };
// A polished floor outside its hall's box, as 19th St's lower platform under the hall its picture was taken in, mirrors
// only that picture's lamps and a haze of the rest: read as if endlessly far away it showed the walls in the
// wrong place, as a patch with straight edges. This many metres outside the box the change is whole.
const HALL_FADE_M = 1.5;
// A polished floor mirrors the hall rougher the farther the mirrored point lies from the floor: this much roughness
// per metre of that distance over the metres from the picture's spot to it. By eye against photos of Downtown
// Berkeley, where the ceiling's lamps lie in the floor as soft smears.
const HALL_BLUR = 0.5;
PLACE.hallMin.set(HALL_BOX.min);
PLACE.hallMax.set(HALL_BOX.max);
const FAR_AWAY = 'reflectVec = transformDirectionByInverseViewMatrix( reflectVec, viewMatrix );';
ShaderChunk.envmap_physical_pars_fragment = `#if ( defined( GLASS ) && defined( CAR_LIT ) ) || defined( POLISH )
uniform vec4 hall;
uniform vec3 hallAlong;
uniform vec3 hallMin;
uniform vec3 hallMax;
#endif
${ShaderChunk.envmap_physical_pars_fragment}`;
patch('envmap_physical_pars_fragment', FAR_AWAY, `float hallShare = 1.0; // POLISH: how much of the hall's picture this floor mirrors
			float hallRough = roughness; // POLISH: and how rough, the farther what it mirrors the rougher
			${FAR_AWAY}
			#if ( defined( GLASS ) && defined( CAR_LIT ) ) || defined( POLISH ) // a pane, or a polished floor (config.js POLISHED_FLOORS)
				if ( hall.w > 0.0 ) {
					vec3 across = normalize( cross( vec3( 0.0, 1.0, 0.0 ), hallAlong ) );
					vec3 fromEye = - vViewPosition * mat3( viewMatrix ) + cameraPosition - hall.xyz;
					vec3 paneAt = vec3( dot( fromEye, across ), fromEye.y, dot( fromEye, hallAlong ) );
					#ifdef POLISH
						if ( hall.w > 1.5 ) { // a hall whose box was measured (stationHalls.js)
							vec3 outside = max( hallMin - paneAt, paneAt - hallMax );
							hallShare = 1.0 - smoothstep( 0.0, ${HALL_FADE_M.toFixed(1)}, max( outside.x, max( outside.y, outside.z ) ) );
							paneAt = clamp( paneAt, hallMin + 0.01, hallMax - 0.01 );
						} else paneAt = hallMax + 1.0; // else the picture as before, as if endlessly far away
					#endif
					vec3 ray = vec3( dot( reflectVec, across ), reflectVec.y, dot( reflectVec, hallAlong ) );
					if ( all( greaterThan( paneAt, hallMin ) ) && all( lessThan( paneAt, hallMax ) ) ) {
						vec3 wallM = max( ( hallMin - paneAt ) / ray, ( hallMax - paneAt ) / ray );
						vec3 end = paneAt + ray * min( min( wallM.x, wallM.y ), wallM.z );
						reflectVec = end.x * across + vec3( 0.0, end.y, 0.0 ) + end.z * hallAlong;
						#ifdef POLISH
							hallRough = max( roughness, min( 1.0, ${HALL_BLUR.toFixed(2)} * length( end - paneAt ) / max( length( end ), 1.0 ) ) );
						#endif
					}
				}
			#endif`);

// No ';' in the anchor: textures.js may already have added the sky's share after it, by module order.
patch('envmap_physical_pars_fragment', 'return envMapColor.rgb * envMapIntensity', `#ifdef POLISH
				if ( hallRough > roughness ) envMapColor = textureLod( envMap, envMapRotation * reflectVec, roughnessToMip( hallRough ) ); // farther, softer
				if ( hallShare < 1.0 ) { // outside the hall: its lamps stay, the rest only as a haze with no edges
					float lamp = smoothstep( 0.6, 1.5, max( envMapColor.r, max( envMapColor.g, envMapColor.b ) ) );
					vec3 haze = textureLod( envMap, envMapRotation * reflectVec, roughnessToMip( 1.0 ) ).rgb;
					envMapColor.rgb = mix( mix( haze, envMapColor.rgb, lamp ), envMapColor.rgb, hallShare );
				}
			#endif
			return envMapColor.rgb * envMapIntensity`);

const FOG = 'gl_FragColor.rgb = mix( gl_FragColor.rgb, fogColor, fogFactor );';
patch('fog_fragment', FOG, `#ifdef OUTDOORS
		fogFactor = smoothstep( hazeRange.x, hazeRange.y, vFogDepth * hazeDensity( cameraPosition.y, cameraPosition.y + ( vHazeView * mat3( viewMatrix ) ).y ) );
		#ifdef HAZE_SHARE // the landmarks, which still stand out at the far end of it (landmarks.js)
			fogFactor *= HAZE_SHARE;
		#endif
		gl_FragColor.rgb = mix( gl_FragColor.rgb, dayLevels.y * haze, fogFactor );
	#else
		${FOG}
	#endif`);

// From outside a train in daylight, its saloon's lamps are dim against the day, and through the tinted panes it shows
// as little more than a dark grey: on an overcast day at an open-air platform the cars' windows read nearly black, with
// the seats only faintly behind them (YouTube l1UVjUey1Bw at 21.5 and 26.5 s).
// The saloon is drawn as bright as a seat sees it, so by day a train's panes let through this share of what they did.
const DAY_THROUGH = 0.3;
// Under the lamps the panes pass more than the model's tint does. At night in the open real trains' windows look
// about as bright as the car's side or up to twice that (YouTube _jC0tRPw9ZM, both trains at West Oakland), so the glass
// takes the brightening that DAYLIGHT.saloonAtNight gives the saloon between stations: at a platform the saloon itself has
// none, and riders in an open doorway keep their colours. Underground the windows are 0.2 to 0.35 of the side (Commons
// 70547502 at Embarcadero, 68069003 at Glen Park), and the tint alone left them at 0.06 to 0.09.
const UNDERGROUND_THROUGH = 2.6;
const MOST_THROUGH = 0.95; // no pane passes more than clear glass

// Such a hall sees the sky only through its entrances: at a low angle its tiles mirrored all of it and turned white.
const HALL_SKY = 0.15; // the share of the sky's picture its floor and walls still mirror, by eye against the photos
ShaderChunk.lights_fragment_maps += `
#if defined( IN_HALL ) && defined( RE_IndirectSpecular )
	radiance *= ${HALL_SKY.toFixed(2)};
#endif`;

// A window pane. three.js fades a see-through material's reflection by its opacity along with its
// colour, so clear glass mirrored almost nothing. Here the pane's own colour keeps its opacity, and
// what it mirrors lies over the view behind at full strength, hiding it by as much: 4% for each of
// the pane's two faces head on, rising to all of it at a grazing angle (Schlick).
ShaderChunk.opaque_fragment += `
#if defined( GLASS ) && defined( STANDARD )
	float oneFace = 0.04 + 0.96 * pow( 1.0 - saturate( dot( geometryNormal, geometryViewDir ) ), 5.0 );
	float mirrored = 2.0 * oneFace / ( 1.0 + oneFace );
	#ifdef CAB_LIT // the lamp that lights the console stands for no real one, so it makes no glint
		totalSpecular = reflectedLight.indirectSpecular;
	#endif
	#ifdef CAR_LIT // a train's pane, seen from outside: by how bright the day looks to the eye
		float through;
		if ( saloonLook.x > 0.5 ) { // High and up (qualityLevels.js saloonLook)
			float inTheOpen = ( mix( 1.0, ${DAY_THROUGH.toFixed(2)}, hour.x ) + ${DAYLIGHT.saloonAtNight.toFixed(2)} * hour.y ) / ( 1.0 + hour.w );
			through = min( ( 1.0 - diffuseColor.a ) * mix( ${UNDERGROUND_THROUGH.toFixed(2)}, inTheOpen, sunHere ), ${MOST_THROUGH.toFixed(2)} );
			// The sky's picture is all sky, bright near the sun, where a real pane also mirrors platforms, trees and hills: seen at a
			// slant the windows went white. In photos they stay under half the car's side, so by day their mirror levels off.
			totalSpecular /= 1.0 + 2.0 * sunHere * hour.x * dot( totalSpecular, vec3( 0.2126, 0.7152, 0.0722 ) ) / oneFace;
		} else through = ( 1.0 - diffuseColor.a ) * mix( 1.0, ${DAY_THROUGH.toFixed(2)}, dayLevels.y * hour.x );
	#else
		float through = 1.0 - diffuseColor.a;
	#endif
	float pane = 1.0 - through * ( 1.0 - mirrored );
	gl_FragColor = vec4( ( ( totalDiffuse + totalEmissiveRadiance ) * ( 1.0 - through ) + totalSpecular * mirrored / oneFace ) / pane, pane );
#endif
#ifdef SALOON // its light is baked for an eye inside it; to one in the dark outside it is bright
	gl_FragColor.rgb *= 1.0 + hour.w;
#endif
#ifdef BOARDING // the same for one boarding, as far as they are through the doorway (people.js)
	gl_FragColor.rgb *= 1.0 + boarded * hour.w;
#endif
#ifdef TUNNEL
	#ifdef BY_PLATFORM
		gl_FragColor.rgb *= saloonLook.y;
	#else
		gl_FragColor.rgb *= dayLevels.w;
	#endif
#endif
#if defined( SKY_COVER ) && defined( OPAQUE ) && defined( STANDARD ) // Under cover, the sun's shadow takes only the sun's own share
	if ( vCover > 0.01 && wetFilm <= 0.02 && gl_FragColor.a <= 1.0 ) gl_FragColor.a = -1.0 - saturate( dot( sunLight, vec3( 0.3, 0.59, 0.11 ) ) / max( dot( outgoingLight, vec3( 0.3, 0.59, 0.11 ) ), 1e-4 ) );
#endif
#if defined( ROOFED ) && defined( OPAQUE ) && defined( STANDARD ) // so a shadow from outside takes nothing off it
	if ( underRoof && gl_FragColor.a <= 1.0 ) gl_FragColor.a = -1.0;
#endif
#if defined( IN_HALL ) && defined( OPAQUE ) && defined( STANDARD ) // the same for the hall under an aerial station
	if ( gl_FragColor.a <= 1.0 ) gl_FragColor.a = -1.0;
#endif
#if ( defined( CAR_LIT ) || defined( RIDER ) ) && defined( OPAQUE ) && defined( STANDARD ) // The share of a car's light that came straight from the
	// sun, as -1 - share, for its shadow (ambientOcclusion.js occlusionAt) to take just that; a light source's bloom mark (2) stays
	if ( gl_FragColor.a <= 1.0 ) gl_FragColor.a = -1.0 - saturate( dot( sunLight, vec3( 0.3, 0.59, 0.11 ) ) / max( dot( outgoingLight, vec3( 0.3, 0.59, 0.11 ) ), 1e-4 ) );
#endif
#if defined( BOARDING ) && defined( OPAQUE ) && defined( STANDARD ) // one boarding is marked as a rider is, once all the way in (people.js)
	if ( boarded >= 1.0 && gl_FragColor.a <= 1.0 ) gl_FragColor.a = -1.0 - saturate( dot( sunLight, vec3( 0.3, 0.59, 0.11 ) ) / max( dot( outgoingLight, vec3( 0.3, 0.59, 0.11 ) ), 1e-4 ) );
#endif`;

// Panes and openings that glow because the day stands behind them (models.js DAY_PANES).
ShaderChunk.emissivemap_fragment += `
#ifdef DAY_GLOW
	totalEmissiveRadiance *= mix( 0.04, 1.0, hour.x );
	diffuseColor.rgb *= mix( 0.06, 1.0, hour.x ); // the lamps inside show no day-blue pane at night
#endif`;

for (const { uniforms } of Object.values(ShaderLib)) {
  if (!uniforms?.fogColor) continue;
  for (const name of IN_SHADERS) uniforms[name] = { value: PLACE[name] };
  for (const name of Object.keys(LAMPS)) uniforms[name] = { value: LAMPS[name] };
}

/** Mark materials with one of the names above. A clone() loses the mark with its other defines. @param {Iterable<import('three').Material>} materials */
export function lightAs(materials, name) {
  for (const material of materials) {
    if (material.defines?.[name] !== undefined) continue;
    material.defines = { ...material.defines, [name]: '' };
    material.needsUpdate = true;
  }
}

/** Whether a material is a smooth see-through pane. */
export const isPane = (material) => material.transparent && material.roughness < 0.2 && /(^|_)(glass|screen)/.test(material.name);

/**
 * How a see-through surface mixes in and leaves the frame's alpha as it is. That alpha is a mark for the tone-map pass (above):
 * a surface that blended its own alpha in took the mark off whatever it was drawn over.
 */
export const KEEPS_ALPHA = { blending: CustomBlending, blendSrc: SrcAlphaFactor, blendDst: OneMinusSrcAlphaFactor, blendSrcAlpha: ZeroFactor, blendDstAlpha: OneFactor };

/**
 * Let panes leave the alpha of what is behind them as it is. Under a roof or a deck that alpha is a mark that says how much of
 * a surface's light is the sun's (above). A pane blended its own alpha in, so the floor behind it lost the mark, and the sun's
 * shadow turned a floor dark blue that had no sun to lose.
 */
export function keepMarks(materials) {
  for (const material of materials) {
    if (!material.transparent || material.blending !== NormalBlending) continue;
    Object.assign(material, KEEPS_ALPHA);
  }
}

/** How much brighter the day looks to an eye used to the dark, and a tunnel to one used to the day, with the eye at `adapted` (0 dark to 1 day). After dark (`level` near 0) there is nothing to get used to. */
export function adapt(adapted, level = 1) {
  const { dayFromDark, tunnelFromDay } = DAYLIGHT.eye;
  return { day: 1 + (dayFromDark - 1) * (1 - adapted) * level, tunnel: 1 + (tunnelFromDay - 1) * adapted * level };
}

/** The eye's next state: quick into the light, slower into the dark. dt Infinity settles it at once. */
export function adaptStep(adapted, daylight, dt) {
  const { intoDayS, intoDarkS } = DAYLIGHT.eye;
  return adapted + (daylight - adapted) * (1 - Math.exp(-dt / (daylight > adapted ? intoDayS : intoDarkS)));
}

/**
 * Every tunnel mouth of a line, in order.
 * @param {number[][]} stretches open air, sorted [s0, s1] (environment.js openStretches)
 * @param {number} start the line's ends: an open stretch that runs to one has no mouth there
 * @param {number} end
 * @returns {{s: number, into: 1 | -1}[]} into: which way along the track the tunnel lies
 */
export const tunnelMouths = (stretches, start, end) =>
  stretches.flatMap(([a, b]) => [{ s: a, into: -1 }, { s: b, into: 1 }]).filter((m) => m.s > start + 1 && m.s < end - 1);

/**
 * The mouths nearest either side of s, and whether s is in a tunnel. `beyond`, for each of the two:
 * where its tunnel ends, if that is close by, and where the next one begins and ends.
 * @param {ReturnType<typeof tunnelMouths>} mouths
 * @param {number} s
 * @param {boolean} inTunnel
 */
export function mouthsNear(mouths, s, inTunnel) {
  // Right at the way into a tunnel, where the outside camera waits as the train goes in, that mouth is still ahead.
  const after = mouths.findIndex((m) => m.s > s || (m.s === s && m.into > 0));
  const next = after < 0 ? mouths.length : after;
  const close = (m) => (m && Math.abs(m.s - s) <= NEAR_M ? m : null);
  return {
    inTunnel,
    mouths: [close(mouths[next - 1]), close(mouths[next])],
    beyond: inTunnel ? [[], []] : [-1, 1].map((way) => {
      const first = way < 0 ? next - 1 : next;
      const end = mouths[first + way]; // counted from its near mouth, or a short tunnel seen from 310 to 400 m off had no far end
      return close(mouths[first]) && end && Math.abs(end.s - mouths[first].s) <= NEAR_M ? [1, 2, 3].map((i) => mouths[first + way * i]).filter(Boolean) : [];
    }),
  };
}

/**
 * Put the mouths where the shaders read them.
 * @param {ReturnType<typeof mouthsNear>} near
 * @param {(s: number) => number[]} at a place on the track (track.at)
 */
export function placeMouths({ inTunnel, mouths, beyond }, at) {
  PLACE.dayLevels[0] = inTunnel ? 1 : 0;
  [PLACE.mouthA, PLACE.mouthB].forEach((out, i) => {
    const mouth = mouths[i];
    const past = [PLACE.beyondA, PLACE.beyondB][i].fill(NO_END);
    if (!mouth) {
      out.set([0, 0, 0, inTunnel ? DEEP : IN_THE_OPEN]);
      return;
    }
    const [x0, , z0] = at(mouth.s - 1);
    const [x1, , z1] = at(mouth.s + 1);
    const length = Math.hypot(x1 - x0, z1 - z0) || 1;
    const nx = (mouth.into * (x1 - x0)) / length;
    const nz = (mouth.into * (z1 - z0)) / length;
    const w = -(nx * (x0 + x1) + nz * (z0 + z1)) / 2;
    out.set([nx, 0, nz, w]);
    beyond[i].forEach((m, j) => {
      const [x, , z] = at(m.s);
      past[j] = Math.max(j ? past[j - 1] : 0, nx * x + nz * z + w);
    });
  });
}
