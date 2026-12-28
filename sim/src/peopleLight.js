import { SUN_SHADOW } from './sunShadows.js';

// The light the people carry with them. The stations carry their light baked into their textures, and the scene's only
// real-time light is a faint fill (scene.js), so the people on a platform get a light of their own: their colour lit
// from above, as by the station's ceiling lamps, falling off softly round the body, since the lamps and the pale floor
// reach a platform's people from all sides. Chosen by eye against the film frames.
export const STATION_LIGHT = { fill: 0.22, overhead: 0.6 };

// A rider in a car (riders.js, the RIDER define) is lit by the car's own lamps already (placeLight.js). The whole
// station light on top of them washed their faces out flat and pale; with none, their hands and undersides
// went black. This share, by eye in the saloon, keeps the shading.
export const RIDER_LIGHT = { fill: 0.05, overhead: 0.2 };

// The share of the open sky's light that reaches a rider through the windows (riders.js), by eye. With all of it, and the
// sun through the roof, black hair was grey by day and faces had no eyes.
export const RIDER_SKY = 0.25;

const share = ({ fill, overhead }) => `(${fill.toFixed(3)} + ${overhead.toFixed(3)} * (0.5 + 0.5 * dot(normal, upInView)))`;

/**
 * GLSL put after emissivemap_fragment; upInView is "up" in view space. Someone going through a doorway (BOARDING,
 * people.js) goes from the station's light to a rider's by `boarded`, 0 on the platform to 1 in the car.
 */
export const PEOPLE_LIGHT = `#ifdef RIDER
	totalEmissiveRadiance += diffuseColor.rgb * ${share(RIDER_LIGHT)};
#elif defined( BOARDING )
	totalEmissiveRadiance += diffuseColor.rgb * mix( ${share(STATION_LIGHT)}, ${share(RIDER_LIGHT)}, boarded );
#else
	totalEmissiveRadiance += diffuseColor.rgb * ${share(STATION_LIGHT)};
#endif`;

/**
 * GLSL put after opaque_fragment: how much of someone's light on a platform the sun's shadow takes, as -1 - share in the
 * frame's alpha (ambientOcclusion.js occlusionAt). It is an open-air surface's share, but by the smooth facing the body
 * is lit with. The shadow pass knows only each triangle's own flat one, and by that faces and shirts in the shade broke
 * into light and dark triangles. A rider's share, and that of one all the way in, comes from placeLight.js.
 */
export const PEOPLE_SHADE = `#if !defined( RIDER ) && defined( OPAQUE ) && NUM_DIR_LIGHTS > 0
	#ifdef BOARDING
		bool onPlatform = boarded < 1.0;
	#else
		const bool onPlatform = true;
	#endif
	if ( onPlatform && wetFilm <= 0.02 && gl_FragColor.a <= 1.0 ) {
		float sunOverSky = ${SUN_SHADOW.sunToSky.toFixed(2)} * saturate( dot( normal, directionalLights[ 0 ].direction ) );
		gl_FragColor.a = -1.0 - sunOverSky / ( sunOverSky + 1.0 );
	}
#endif`;

/**
 * The people's material with more defines, for riders (riders.js) and those in a doorway (people.js). A clone leaves out
 * onBeforeCompile and the defines, the one that turns sRGB colours to linear among them (textures.js): without it they
 * were drawn pale and grey.
 * @param {import('three').Material} material
 * @param {Record<string, string>} defines
 */
export function peopleCopy(material, defines) {
  const copy = material.clone();
  copy.onBeforeCompile = material.onBeforeCompile;
  copy.defines = { ...material.defines, ...defines };
  return copy;
}
