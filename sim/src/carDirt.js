// The dirt on the bare steel sides of the Fleet of the Future cars: soft tan and grey trails that run down from
// the dark line under the windows and gather near the sill, as on the cars in the film of August 10, 2026
// (13:07 and 13:38).
//
// Every copy of a car shares one picture of its sides, so dirt painted there came back in the same place on each.
// Here it is worked out for each pixel instead: different on every car (carSeed, set in carBatch.js) and on every panel and
// door leaf, whose numbers stand in the red channel of the surface picture (blender/fotf_paint.py panel_numbers).

const SIDES = /^fotf_livery$/; // the sides, steel and paint in one picture
const SIDE = { lengthM: 20.8, topM: 3.06, heightM: 2.66 }; // what each half of that picture covers (blender/fotf_layout.py LIV_Z)
const PANEL_STEP = 21; // between two panel numbers in the surface picture (blender/fotf_paint.py)
const BELT_M = 1.595; // the foot of the dark line, where the trails begin
// How much of the light the thickest dirt lets back, measured against the film: there the dirty steel is about as bright as the
// clean, with a quarter less blue. The light and the grade here make a stain stronger, so these are paler than that. A stain
// only darkens: mixing a dust colour in made the shaded steel lighter in places.
const TAN = [0.94, 0.83, 0.69], GREY = [0.8, 0.78, 0.73];
const ON_DOORS = 0.5; // door leaves are wiped by their pockets' seals and look cleaner in the film

export const isCarSide = (material) => SIDES.test(material.name ?? '');

const VERTEX = /* glsl */ `
attribute float carSeed;
varying float vCarSeed;`;

const PARS = /* glsl */ `
varying float vCarSeed;
float dirtHash( float n ) { return fract( sin( n * 12.9898 ) * 43758.5453 ); }
// Soft random values along a line, 0 to 1. They settle at the middle where one pixel covers more than one of them.
float dirtLine( float x, float seed ) {
	float i = floor( x ), f = smoothstep( 0.0, 1.0, x - i );
	float value = mix( dirtHash( i + seed ), dirtHash( i + 1.0 + seed ), f );
	return mix( value, 0.5, smoothstep( 0.35, 0.9, fwidth( x ) ) );
}`;

const DRAW = /* glsl */ `
#if defined( USE_MAP ) && defined( USE_METALNESSMAP )
{
	float side = floor( vMapUv.y * 2.0 ); // 0 the car's left, 1 its right
	float panel = floor( texelRoughness.r * ${(255 / PANEL_STEP).toFixed(4)} + 0.5 );
	float place = mod( panel + 12.0 - 5.0 * side, 12.0 ); // end, leaf, leaf, side, leaf, leaf, side, leaf, leaf, end
	float seed = 17.0 * ( panel + 12.0 * side ) + 131.0 * vCarSeed;
	float along = vMapUv.x * ${SIDE.lengthM.toFixed(2)}, height = ${SIDE.topM.toFixed(2)} - ${SIDE.heightM.toFixed(2)} * fract( vMapUv.y * 2.0 );
	float broad = dirtLine( along * 1.7, seed ), narrow = dirtLine( along * 7.0, seed + 300.0 ), fine = dirtLine( along * 26.0, seed + 700.0 );
	float trail = broad * ( 0.35 + 0.4 * narrow + 0.25 * fine );
	float from = ${BELT_M.toFixed(3)} - 0.25 * dirtLine( along * 4.0, seed + 90.0 ); // no two trails begin at one height
	float tan = ( 1.0 - smoothstep( from - 0.35, from + 0.02, height ) ) * smoothstep( 0.08, 0.45, trail );
	float grey = ( 1.0 - smoothstep( 0.95, 1.4, height ) ) * smoothstep( 0.25, 0.7, 0.6 * dirtLine( along * 2.6, seed + 500.0 ) + 0.4 * narrow );
	float much = ( 0.55 + 0.45 * dirtHash( vCarSeed + 3.0 ) ) * ( 0.6 + 0.4 * dirtHash( seed + 40.0 ) );
	much *= mod( place, 3.0 ) > 0.5 ? ${ON_DOORS.toFixed(2)} : 1.0;
	much *= smoothstep( 0.4, 0.7, texelMetalness.b ) * step( height, ${BELT_M.toFixed(3)} ); // bare steel only, not paint
	tan *= much;
	grey *= much;
	diffuseColor.rgb *= mix( vec3( 1.0 ), vec3( ${TAN.join(', ')} ), tan ) * mix( vec3( 1.0 ), vec3( ${GREY.join(', ')} ), grey ); // the steel's mirror takes this colour too
	roughnessFactor = min( 1.0, roughnessFactor + 0.15 * max( tan, grey ) );
}
#endif`;

/** Give a car's steel sides their dirt. Its meshes need the attribute carSeed, one number a car. @param {import('three').Material} material */
export function addCarDirt(material) {
  material.onBeforeCompile = (shader) => {
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', `#include <common>${VERTEX}`)
      .replace('#include <begin_vertex>', '#include <begin_vertex>\n\tvCarSeed = carSeed;');
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', `#include <common>${PARS}`)
      .replace('#include <metalnessmap_fragment>', `#include <metalnessmap_fragment>${DRAW}`);
  };
  material.customProgramCacheKey = () => 'car dirt';
  material.needsUpdate = true;
}
