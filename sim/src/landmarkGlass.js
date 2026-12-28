// The glass of the landmark towers (lm_glass, blender/landmark_kit.py), as it looks from the freeway. Lit by the sun, the
// glass's own blue-green came out nearly as bright as the sky, about (110, 200, 222) on 601 and 555 City Center in the menu
// film's Oakland view, flat and cyan. Real curtain walls are dark grey-blue glass that shows what it mirrors: in the photos the
// landmarks cite (Commons "601_City_Center,_Oakland.jpg", "Askcomheadquarters.jpg") the lower floors are dark slate and the upper
// ones catch the sky, and neighbouring panes, each a little out of true, differ. So here the glass keeps only a part of its own
// colour, a little greyer, each pane a little darker or paler than the next, and it mirrors more sky the higher it stands.
// It is worked out in the shader from the place in the world: no picture, no extra draw call.

export const GLASS = /^lm_glass$/;
const BODY = 0.38; // the share of the glass's own colour it shows: at 0.35 to 0.5 both towers read as glass (in-page trials)
const GREY = 0.4; // how far that colour goes towards its own grey: the photos' glass is a grey blue-green
const PANE_M = [1.6, 4.1]; // a pane's width and height: the curtain walls' bays and storeys in landmarks_east_city.py
const PANE_TONE = 0.12; // the spread of one pane's tone against its neighbours': at 0.22 a tower was a checkerboard
const PANE_MIRROR = 0.15; // and of what it mirrors
const SKY = [0.8, 1.5]; // what the glass mirrors at its foot and high up, times the sky's picture (ASSUMED, by eye against the photos)
const SKY_FROM_M = 8; // over the foot of the building
const SKY_TO_M = 70;

const f = (x) => x.toFixed(3);
const PARS = /* glsl */ `
  varying vec3 vGlassAt; // the point in the world, metres
  varying vec3 vGlassUp; // which way the glass faces
  varying float vGlassFoot; // metres over the foot of the building
  float glassPane; // this pane's own number, -1 to 1, or 0 where panes are under a pixel
  float glassHash( vec2 p ) { return fract( sin( dot( p, vec2( 127.1, 311.7 ) ) ) * 43758.5453 ); }`;

const BODY_GLSL = /* glsl */ `
  {
    vec3 n = normalize( vGlassUp );
    vec2 along = normalize( vec2( - n.z, n.x ) + 1e-5 );
    vec2 p = vec2( dot( vGlassAt.xz, along ), vGlassAt.y ) / vec2( ${f(PANE_M[0])}, ${f(PANE_M[1])} );
    vec2 size = fwidth( p );
    // A pane under about a pixel takes no number of its own, or the wall would sparkle as the camera moves.
    float seen = abs( n.y ) < 0.5 ? 1.0 - smoothstep( 0.3, 0.9, max( size.x, size.y ) ) : 0.0;
    glassPane = seen * ( 2.0 * glassHash( floor( p ) ) - 1.0 );
    float grey = dot( diffuseColor.rgb, vec3( 0.2126, 0.7152, 0.0722 ) );
    diffuseColor.rgb = mix( diffuseColor.rgb, vec3( grey ), ${f(GREY)} ) * ${f(BODY)} * ( 1.0 + ${f(PANE_TONE)} * glassPane );
  }`;

const SKY_GLSL = /* glsl */ `
  #if defined( RE_IndirectSpecular )
    radiance *= mix( ${f(SKY[0])}, ${f(SKY[1])}, smoothstep( ${f(SKY_FROM_M)}, ${f(SKY_TO_M)}, vGlassFoot ) ) * ( 1.0 + ${f(PANE_MIRROR)} * glassPane );
  #endif`;

/** Give the landmarks' glass its look from the freeway. @param {Iterable<import('three').Material>} materials */
export function addLandmarkGlass(materials) {
  for (const material of materials) {
    if (!GLASS.test(material.name) || material.userData.landmarkGlass) continue;
    material.userData.landmarkGlass = true;
    const before = material.onBeforeCompile;
    const key = material.customProgramCacheKey;
    material.onBeforeCompile = (shader, renderer) => {
      before?.call(material, shader, renderer);
      shader.vertexShader = `varying vec3 vGlassAt;\nvarying vec3 vGlassUp;\nvarying float vGlassFoot;\n${shader.vertexShader}`.replace(
        '#include <project_vertex>',
        '#include <project_vertex>\n\tvGlassAt = ( modelMatrix * vec4( transformed, 1.0 ) ).xyz;\n\tvGlassUp = mat3( modelMatrix ) * objectNormal;\n\tvGlassFoot = vGlassAt.y - modelMatrix[ 3 ].y;',
      );
      shader.fragmentShader = shader.fragmentShader
        .replace('#include <map_pars_fragment>', `#include <map_pars_fragment>\n${PARS}`)
        .replace('#include <color_fragment>', `#include <color_fragment>\n${BODY_GLSL}`)
        .replace('#include <lights_fragment_maps>', `#include <lights_fragment_maps>\n${SKY_GLSL}`);
      if (!shader.fragmentShader.includes('glassPane = seen')) console.error(`landmarkGlass: no place for the glass in ${material.name}`);
    };
    material.customProgramCacheKey = () => `${key?.call(material) ?? ''}landmark glass`;
    material.needsUpdate = true;
  }
}
