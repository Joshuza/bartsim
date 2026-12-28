// The one material every road vehicle is drawn with, so a whole car is one draw however many things it is
// made of. The model (blender/road_vehicle_kit.py, paint_vertices) says what each face is in its vertex
// colours: red, green and blue are the colour; alpha 1 marks the painted body, and any less is 0.9 times
// the roughness of the glass, rubber, metal or lamp it is.
//
// The painted parts take the copy's own colour (instanceColor) under a coat of clear lacquer, which mirrors
// the sky and the sun sharply over the softer colour below. The windows have the coat too: a pane mirrors
// the light at both its faces, so twice what one surface does. From far off the lacquer cannot be told from a
// smoother paint, so the far grade does without it, which is a cheaper shader.
//
// Wheels turn in the vertex shader: `wheel` says which points are a wheel's (wheelPoints in
// trafficPlacement.js) and `moving` how far each copy has rolled. Past a few metres a second the spokes blur
// into one grey, as they do to the eye; without that they would seem to stand still or turn backwards.
import { MeshBasicMaterial, MeshPhysicalMaterial, MeshStandardMaterial } from 'three';
import { SCATTER, leftOut } from './crossFade.js';

const PAINT = 'step( 0.95, vColor.a )'; // 1 on paint, 0 elsewhere
const GLASS = 'step( vColor.a, 0.08 )'; // 1 on the smoothest things, which are the windows
const UNDER_LACQUER = 0.5; // roughness of the colour coat (by eye)
// How much of the light a window mirrors, seen square on. Bare glass mirrors 0.04 at each face; car glass is
// tinted and curved up toward the sky, and at 0.04 the windows read as black card. Set by eye.
const WINDOW_MIRROR = 0.24;
const SPOKES_BLURRED = 0.11; // the linear grey of turning spokes: rim and gap, mixed
const BARE_PAINT = 0.3; // and of the paint drawn without its lacquer, to shine about as much

function swap(source, find, replacement) {
  if (!source.includes(find)) throw new Error(`three.js changed its shaders: the road vehicles' paint needs a new place for ${find}`);
  return source.replace(find, replacement);
}

/** Turn the points of each wheel about its axle, by the metres the copy has rolled. */
function turnWheels(shader) {
  const turned = (xy) => `${xy} = mat2( cos( turn ), -sin( turn ), sin( turn ), cos( turn ) ) * ${xy};`; // clockwise seen from the right, going forward
  let source = swap(shader.vertexShader, '#include <beginnormal_vertex>', `#include <beginnormal_vertex>
    float turn = moving.y * wheel.z;
    ${turned('objectNormal.xy')}`);
  source = swap(source, '#include <begin_vertex>', `#include <begin_vertex>
    transformed.xy -= wheel.xy;
    ${turned('transformed.xy')}
    transformed.xy += wheel.xy;
    vHub = wheel.z > 0.0 ? distance( position.xy, wheel.xy ) * wheel.w : 9.0;
    vBlur = moving.z;`);
  shader.vertexShader = `attribute vec4 wheel;\nvarying float vHub;\nvarying float vBlur;\n${source}`;
}

/** The dark under a vehicle: black, as strong as the shade's vertex colours say (blender/road_vehicle_parts.py). */
export function shadeMaterial() {
  const material = new MeshBasicMaterial({ color: 0x000000, vertexColors: true, transparent: true, opacity: 0.7, depthWrite: false });
  Object.assign(material, { name: 'road_vehicle_shade', polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -4 }); // the road is not quite flat
  return material;
}

/** @param {boolean} lacquered whether the paint has its clear coat, for the grades seen from nearby */
export function vehicleMaterial(lacquered) {
  const material = lacquered ? new MeshPhysicalMaterial({ clearcoat: 1, clearcoatRoughness: 0.04 }) : new MeshStandardMaterial();
  material.name = lacquered ? 'road_vehicle_near' : 'road_vehicle_far';
  material.vertexColors = true;
  material.onBeforeCompile = (shader) => {
    // Only the paint takes the copy's colour; the tyres stay black.
    shader.vertexShader = swap(shader.vertexShader, '#include <color_vertex>', `
      vColor = color;
      #ifdef USE_INSTANCING_COLOR
        vColor.rgb *= mix( vec3( 1.0 ), instanceColor.rgb, step( 0.95, color.a ) );
      #endif`);
    let source = swap(shader.fragmentShader, '#include <color_fragment>', `diffuseColor.rgb *= ${lacquered ? `mix( vColor.rgb, vec3( ${SPOKES_BLURRED} ), vBlur * step( vHub, 0.65 ) )` : 'vColor.rgb'};`);
    source = swap(source, '#include <roughnessmap_fragment>', `float roughnessFactor = mix( vColor.a / 0.9, ${(lacquered ? UNDER_LACQUER : BARE_PAINT).toFixed(2)}, ${PAINT} );`);
    source = swap(source, '#include <lights_physical_fragment>', `#include <lights_physical_fragment>
      material.specularColorBlended = mix( material.specularColorBlended, vec3( ${WINDOW_MIRROR} ), ${GLASS} );
      ${lacquered ? `material.clearcoat *= max( ${PAINT}, ${GLASS} );` : ''}`);
    source = swap(source, '#include <emissivemap_fragment>', `#include <emissivemap_fragment>
      if ( hour.y > 0.0 && vColor.a < 0.95 && vShown < 1.5 ) { // after dark the lamps of cars on the road are lit: the pale ones white, the red ones red
        // beam, tail and tail_lit in FINISHES of blender/road_vehicle_kit.py, by their colour and roughness
        float white = step( 0.7, vColor.r ) * step( abs( vColor.a - 0.108 ), 0.006 );
        float red = step( vColor.g * 8.0, vColor.r ) * step( 0.15, vColor.r ) * step( abs( vColor.a - 0.153 ), 0.033 );
        totalEmissiveRadiance += hour.y * ( white * vec3( 5.0, 4.6, 3.9 ) + red * vec3( 2.2, 0.05, 0.02 ) );
      }`);
    if (lacquered) turnWheels(shader);
    // A car part way in or out (traffic.js) leaves out that share of its pixels, in an even scatter (crossFade.js), and
    // so does a car part way between two grades: the same scatter, so the two ways of fading add up.
    shader.vertexShader = `attribute vec4 moving;\nvarying float vShown;\nvarying float vFade;\n${swap(shader.vertexShader, '#include <begin_vertex>', '#include <begin_vertex>\nvShown = moving.x;\nvFade = moving.w;')}`;
    shader.fragmentShader = `${lacquered ? 'varying float vHub;\nvarying float vBlur;\n' : ''}varying float vShown;\nvarying float vFade;\n${swap(source, '#include <clipping_planes_fragment>', `#include <clipping_planes_fragment>
      float scatter = ${SCATTER};
      if ( ( vShown < 1.0 && scatter >= vShown ) || ${leftOut('vFade', 'scatter')} ) discard;`)}`;
  };
  return material;
}
