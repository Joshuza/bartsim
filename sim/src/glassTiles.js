// The wall pictures of South San Francisco: glass tiles by Rufus Seder whose "images change depending on direction looked
// at" (BART's art inventory, June 2019, page 3). Each tile is a row of upright glass ribs that show a different strip of what
// is behind them from each side, so the scene moves and turns into another as one walks or rides past.
// Ours hold two of the drawn scenes (blender/proc_south_san_francisco.py). How far one has to move is a guess.
const PICTURE = /^stn_ss_picture_([a-z]+)/;
const SECOND = { grove: 'wharf', wharf: 'grove', hills: 'grove', house: 'night', night: 'house' }; // the plain boards round them do not change
const EACH_DEG = 30; // one scene fills this much of the view, the other the next
const BLEND = 0.05; // of that, on each side of a change, where the two show through each other
const DRIFT = 0.05; // of the picture's width: how far a scene moves while it shows
// The drawn scenes are pale, and the light by the platform bleached them to blank boards. The photo of June 2018 has a strong
// blue on white, so their dark parts are made deeper: [power, gain] on the colour. The night scene is dark enough.
const DEEPER = { house: [2.5, 1.1], night: [1, 1], hills: [1.7, 1.3], wharf: [1.7, 1.3], grove: [1.7, 1.3] };

const GLSL = `
  vec3 tileFace = normalize( vNormal );
  vec3 tileAlong = normalize( cross( mat3( viewMatrix ) * vec3( 0.0, 1.0, 0.0 ), tileFace ) );
  // One picture turns as a whole, by the angle to its middle: up close half of it had been one scene and half the other.
  float tileAt = dot( vViewPosition, tileAlong );
  vec2 tileStep = vec2( dFdx( vMapUv.x ), dFdy( vMapUv.x ) );
  float tileWide = dot( vec2( dFdx( tileAt ), dFdy( tileAt ) ), tileStep ) / max( dot( tileStep, tileStep ), 1e-12 );
  tileAt += ( 0.5 - vMapUv.x ) * tileWide;
  float tileTurn = atan( tileAt, abs( dot( vViewPosition, tileFace ) ) ) / ${((EACH_DEG * Math.PI) / 180).toFixed(4)};
  // How far each scene is turned from its middle, in its own widths: from -1 to 1, and it jumps back only while the other shows.
  float tileFirst = tileTurn - 2.0 * floor( tileTurn / 2.0 + 0.5 );
  float tileNext = tileTurn - 1.0 - 2.0 * floor( ( tileTurn - 1.0 ) / 2.0 + 0.5 );
  vec3 tileOne = texture2D( map, vec2( clamp( vMapUv.x + ${DRIFT.toFixed(2)} * tileFirst, 0.0, 1.0 ), vMapUv.y ) ).rgb;
  vec3 tileTwo = texture2D( secondPicture, vec2( clamp( vMapUv.x + ${DRIFT.toFixed(2)} * tileNext, 0.0, 1.0 ), vMapUv.y ) ).rgb;
  diffuseColor.rgb *= mix(
    pow( tileOne, vec3( tileDeeper.x ) ) * tileDeeper.y,
    pow( tileTwo, vec3( tileDeeper.z ) ) * tileDeeper.w,
    smoothstep( ${(0.5 - BLEND).toFixed(2)}, ${(0.5 + BLEND).toFixed(2)}, abs( tileFirst ) ) );`;

/** @param {Iterable<import('three').Material>} materials all of one station model's */
export function changeWithAngle(materials) {
  const pictures = new Map(); // a scene -> a material that has it
  const all = [...materials].filter((m) => m.map && PICTURE.test(m.name));
  const sceneOf = (material) => PICTURE.exec(material.name)[1];
  for (const material of all) pictures.set(sceneOf(material), material);
  for (const material of all) {
    const second = pictures.get(SECOND[sceneOf(material)]);
    if (!second) continue;
    const before = material.onBeforeCompile;
    const key = material.customProgramCacheKey;
    material.onBeforeCompile = (shader, renderer) => {
      before?.call(material, shader, renderer);
      shader.uniforms.secondPicture = { get value() { return second.map; } }; // read each time: textures.js can put a smaller copy in its place
      shader.uniforms.tileDeeper = { value: [...DEEPER[sceneOf(material)], ...DEEPER[sceneOf(second)]] };
      shader.fragmentShader = `uniform sampler2D secondPicture;\nuniform vec4 tileDeeper;\n${shader.fragmentShader}`.replace('#include <map_fragment>', GLSL);
    };
    material.customProgramCacheKey = () => `${key?.call(material) ?? ''}glass tiles`;
    material.needsUpdate = true;
  }
}
