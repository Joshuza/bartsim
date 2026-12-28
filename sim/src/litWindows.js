// Lit windows at night, worked out in the shader: the pictures on the houses (blender/build_open_air.py) and on the
// far city (blender/build_far_city.py) have dark blue-grey panes, which nothing else in them is. A pane glows if its window's
// number, made from its place in the picture, its storey and its house's own tint, falls under the share that is lit at this hour.

// The picture's windows across and up, the share of windows lit, and the mean of pane over wall once the picture is too small to see.
const FACADES = [
  { name: /^oa_facade_house/, cells: [16, 24], storeyM: 3, share: 0.34, mean: 0.1, mirror: true },
  { name: /^far_city/, cells: [1, 1], storeyM: 0, share: 0.3, mean: 0.2 },
];
const GLOW = 0.85;

// By day the same panes mirror the sky. Each window hangs a little out of true, so neighbours catch different parts of it;
// a ray that leaves near the horizon would meet the houses across the way, so it brings back less. Far off, where the picture is
// too small to tell panes from wall, there is no mirror.
const PANE_ROUGHNESS = 0.12;
const PANE_MIRROR = 0.12; // two sheets of glass, four faces, straight on
const OUT_OF_TRUE = 0.035;
const paneGlsl = (cells) => `
        vec2 paneCell = floor( vMapUv * vec2( ${cells} ) );
        float paneMirror = ( 1.0 - smoothstep( 0.035, 0.1, sampledDiffuseColor.r ) ) * smoothstep( 0.0, 0.004, sampledDiffuseColor.b - sampledDiffuseColor.r );
        vec2 paneWide = fwidth( vMapUv * vec2( ${cells} ) );
        paneMirror *= 1.0 - smoothstep( 0.2, 0.7, max( paneWide.x, paneWide.y ) );`;

// A lit room shows through its blinds and curtains too, softer and in their colour. They are the only pale warm paint above the
// foot of a storey, where the dirt is; doors and brown garages are far redder, and the splash on the garages of the two top rows
// and on the plain walls of the bottom ones reaches higher. The picture's v runs down, so a storey's foot is where its fraction nears 1.
const CLOTH = `float warm = ( paint.r - paint.b ) / max( paint.r, 0.001 );
          pane += paint.r * smoothstep( 0.04, 0.09, warm ) * ( 1.0 - smoothstep( 0.55, 0.66, warm ) ) * smoothstep( 0.12, 0.2, paint.r ) * step( abs( vMapUv.y - 0.5 ) > 0.41 ? 0.4 : 0.27, 1.0 - fract( vMapUv.y * 24.0 ) );`;

/** @param {Iterable<import("three").Material>} materials */
export function lightWindows(materials) {
  for (const material of materials) {
    const facade = FACADES.find(({ name }) => name.test(material.name));
    if (!facade || !material.map) continue;
    const before = material.onBeforeCompile;
    material.onBeforeCompile = (shader, renderer) => {
      before?.call(material, shader, renderer);
      shader.vertexShader = `varying float vWindowUpM;\n${shader.vertexShader}`.replace('#include <project_vertex>', '#include <project_vertex>\n  vWindowUpM = ( modelMatrix * vec4( transformed, 1.0 ) ).y;');
      const cells = facade.cells.map((v) => v.toFixed(1)).join(', ');
      if (facade.mirror) shader.fragmentShader = shader.fragmentShader
        .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>${paneGlsl(cells)}
        roughnessFactor = mix( roughnessFactor, ${PANE_ROUGHNESS}, paneMirror );`)
        .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
        normal = normalize( normal + paneMirror * ${OUT_OF_TRUE} * ( fract( sin( vec3( dot( paneCell, vec2( 12.99, 78.23 ) ), dot( paneCell, vec2( 39.35, 11.14 ) ), dot( paneCell, vec2( 73.16, 52.24 ) ) ) + floor( vWindowUpM / 3.0 ) ) * 4375.85 ) - 0.5 ) );`)
        .replace('#include <lights_physical_fragment>', `#include <lights_physical_fragment>
        float paneSky = smoothstep( -0.05, 0.3, inverseTransformDirection( reflect( - normalize( vViewPosition ), normal ), viewMatrix ).y );
        material.specularColor = mix( material.specularColor, vec3( ${PANE_MIRROR} ) * mix( 0.35, 1.0, paneSky ), paneMirror );
        material.specularColorBlended = mix( material.specularColorBlended, material.specularColor, paneMirror );`);
      shader.fragmentShader = `varying float vWindowUpM;\n${shader.fragmentShader}`.replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>
        if ( hour.y > 0.0 ) {
          vec2 cell = floor( vMapUv * vec2( ${facade.cells.map((v) => v.toFixed(1)).join(', ')} ) );
          vec3 own = vec3( 0.0 );
          #if defined( USE_COLOR ) || defined( USE_COLOR_ALPHA )
            own = floor( vColor.rgb * 61.0 );
          #endif
          float storey = ${facade.storeyM ? `floor( vWindowUpM / ${facade.storeyM.toFixed(1)} )` : '0.0'};
          vec2 chance = fract( sin( vec2( dot( cell, vec2( 12.99, 78.23 ) ) + dot( own, vec3( 3.7, 9.1, 5.3 ) ) + storey * 17.3, dot( cell, vec2( 39.35, 11.14 ) ) + dot( own, vec3( 7.9, 2.3, 8.7 ) ) + storey * 4.1 ) ) * 4375.85 );
          vec3 paint = sampledDiffuseColor.rgb;
          float pane = ( 1.0 - smoothstep( 0.035, 0.1, paint.r ) ) * smoothstep( 0.0, 0.004, paint.b - paint.r );
          ${facade.mirror ? CLOTH : ''}
          vec2 wide = fwidth( vMapUv * vec2( ${facade.cells.map((v) => v.toFixed(1)).join(', ')} ) );
          float small = smoothstep( 0.35, 1.2, max( wide.x, wide.y ) ); // far off a wall takes the mean of its windows, and half the houses have any
          float house = fract( sin( dot( own, vec3( 5.1, 11.7, 2.9 ) ) ) * 917.3 );
          float glow = mix( pane * step( chance.x, ${facade.share.toFixed(2)} ) * ( 0.45 + 0.9 * chance.y ), ${(facade.share * facade.mean * 1.5).toFixed(3)} * step( house, 0.5 ), small );
          totalEmissiveRadiance += hour.y * ${GLOW} * glow * mix( vec3( 1.0, 0.62, 0.3 ), vec3( 0.95, 0.9, 0.8 ), step( 0.75, chance.y ) );
        }`);
    };
    material.customProgramCacheKey = () => `lit windows ${facade.name}`;
    material.needsUpdate = true;
  }
}
