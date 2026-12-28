// Real light from the other trains' lamps. The cars' headlight and tail-light meshes
// glow (their materials are emissive, from blender/build_fotf_car.py) but a glowing mesh lights
// nothing round it, so a train coming the other way lit neither its rails nor the tunnel. This
// keeps a small fixed set of three.js lights and gives them, each frame, to the train ends nearest
// the camera: a spot light like the player's own headlight (config.js LOOK) on each of the
// nearest fronts, and a dim point light on the nearest end of all: red at a tail, amber at the lamp
// over a front's door (the player's own too, seen from outside). The set never grows, because
// adding a light to the scene makes three.js recompile every lit material, and no light casts a
// shadow, so each costs only its share of the lighting sums. Lights only: no geometry is made here.
//
// Every train's headlight, the player's too, dims in daylight to LOOK.headlightDaylightShare
// (headlightCd): environment.js leaves the daylight at the camera in scene.userData.daylight.
// The glowing lenses go by the daylight where they are (glare), so a train still inside a tunnel
// mouth glares at a camera out in the open.
import * as THREE from 'three';
import { LOOK } from './config.js';
import './placeLight.js'; // daylightAt and the hour uniform, which the lens shader reads
import { IN_TUBE, setTube } from './tubeWalls.js'; // no headlight through the walls of its own tunnel

// Every spot light in the sim is a headlight, so its beam has the headlight's shape: three.js's
// narrow cone plus a wide, dim spill (LOOK.headlightSpill). One more line in the shader costs
// next to nothing, where a second light for the spill would be paid for at every lit pixel.
const BEAM = 'return smoothstep( coneCosine, penumbraCosine, angleCosine );';
const { share, angleRad } = LOOK.headlightSpill;
if (!THREE.ShaderChunk.lights_pars_begin.includes(BEAM)) throw new Error('three.js changed getSpotAttenuation: the headlight spill needs a new place');
THREE.ShaderChunk.lights_pars_begin = THREE.ShaderChunk.lights_pars_begin.replace(
  BEAM,
  `return max( smoothstep( coneCosine, penumbraCosine, angleCosine ), ${share.toFixed(4)} * smoothstep( ${Math.cos(angleRad).toFixed(4)}, 1.0, angleCosine ) );`,
);

// One point light midway between the two tail lamps stands right by the coupler and lit it far brighter than anything round the
// lamps themselves. Lamps shine away from their own car, so this light starts past the coupler and the bumper. The range
// tells the tail's light from the others.
const FROM_LAMP = 'light.color *= getDistanceAttenuation( lightDistance, pointLight.distance, pointLight.decay );';
if (!THREE.ShaderChunk.lights_pars_begin.includes(FROM_LAMP)) throw new Error('three.js changed getPointLightInfo: the tail light needs a new place');
const [darkM, fullM] = LOOK.tailLightStartsM;
THREE.ShaderChunk.lights_pars_begin = THREE.ShaderChunk.lights_pars_begin.replace(FROM_LAMP, `${FROM_LAMP}
		if ( pointLight.distance == ${LOOK.tailLightRangeM.toFixed(1)} ) light.color *= smoothstep( ${darkM.toFixed(2)}, ${fullM.toFixed(2)}, lightDistance );`);

// A beam that skims along shiny tile is mirrored in it hundreds of times brighter than the tile beside it, and burnt a white
// band over the mosaics. The mirrored part of a beam now comes to at most MIRRORED_MOST; a faint one stays as it was.
const MIRRORED_MOST = 0.6;
// On a wall, a poster or a sign much less: seen along the wall, a coming train's lamps turned the black letters of the station
// names beige. Metal keeps its shine, and so do floors and the track.
const MIRRORED_ON_WALLS = 0.05;
const WALL = `float mirroredMost = ${MIRRORED_MOST.toFixed(2)};
		#ifdef STANDARD
			float upright = 1.0 - smoothstep( 0.5, 0.8, abs( dot( geometryNormal, viewMatrix[ 1 ].xyz ) ) );
			mirroredMost = mix( mirroredMost, ${MIRRORED_ON_WALLS.toFixed(2)}, upright * ( 1.0 - metalnessFactor ) );
		#endif`;
const SPOTS = 'getSpotLightInfo( spotLight, geometryPosition, directLight );';
const LIT = 'RE_Direct( directLight, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight );';
// What stands behind a passing train's windshield takes a share of every lamp (passingCab.js).
const BEHIND = `#ifdef BEHIND_WINDSHIELD
			directLight.color *= BEHIND_WINDSHIELD;
			#endif`;
const chunk = THREE.ShaderChunk.lights_fragment_begin.replace(LIT, `${BEHIND}
		${LIT}`); // the first of them is the point lights' own
const spotAt = chunk.indexOf(SPOTS);
const litAt = chunk.indexOf(LIT, spotAt);
if (spotAt < 0 || litAt < 0) throw new Error('three.js changed its spot light loop: the mirrored part of the headlights needs a new place');
THREE.ShaderChunk.lights_fragment_begin = `${chunk.slice(0, litAt)}{
		${IN_TUBE}
		${BEHIND}
		vec3 mirroredBefore = reflectedLight.directSpecular;
		${LIT}
		vec3 mirrored = reflectedLight.directSpecular - mirroredBefore;
		${WALL}
		reflectedLight.directSpecular = mirroredBefore + mirrored / ( 1.0 + max( mirrored.r, max( mirrored.g, mirrored.b ) ) / mirroredMost );
		}${chunk.slice(litAt + LIT.length)}`;

/** A headlight's level with `daylight` (0 in a tunnel to 1 in the open air, and more under a bright grey sky) at the camera. */
export const headlightCd = (daylight) => LOOK.headlightCd * (1 - (1 - LOOK.headlightDaylightShare) * Math.min(1, daylight));

/**
 * The `count` ends nearest `from`, nearest first.
 * @template {{position: {distanceToSquared: (p: any) => number}}} End
 * @param {End[]} ends
 * @param {any} from a THREE.Vector3
 * @param {number} count
 * @returns {End[]}
 */
export function nearestEnds(ends, from, count) {
  return ends
    .map((end) => ({ end, d: end.position.distanceToSquared(from) }))
    .sort((a, b) => a.d - b.d)
    .slice(0, count)
    .map(({ end }) => end);
}

const point = new THREE.Vector3(); // scratch, so that nothing is made each frame

const LAMPS = { headlight_left: 'headlights', headlight_right: 'headlights', marker_bar: 'amber' };
const GLARE = new THREE.Color(LOOK.headlightGlareColour);
const known = new WeakSet(); // the cars whose lamps are marked

// A lens is as bright as in the model in daylight (1) and LOOK.lampsInTheDark times that in a tunnel (0), the headlights
// turning from their colour to the glare's white. `day` is the daylight at the lens (placeLight.js) under the day's sky.
// LAMP_GLARE: the glare's colour over the lens's, so that a lens whose level is changed elsewhere keeps its share.
// The bloom's source mark (grade.js) reads `emissive` later in main(), so a local of that name, scaled alike, stands in
// for the uniform from here on: a lens in the dark gets its stronger halo where it is too. (Its initializer still reads
// the uniform, since a GLSL name's scope begins after its initializer.)
THREE.ShaderChunk.emissivemap_fragment += `
#ifdef LAMP_LENS
	float lensDay = min( daylightAt( - vViewPosition ) * hour.x, 1.0 );
	vec3 lensShare = mix( LAMP_GLARE, vec3( 1.0 ), lensDay ) * mix( LAMP_DARK, 1.0, lensDay );
	totalEmissiveRadiance *= lensShare;
	vec3 emissive = emissive * lensShare;
#endif`;

// The new train's roof lamp is 5 cm tall, less than a pixel from about 90 m on: it fell between the pixels and blinked as
// the train came near. From there it grows, up and down from its middle, to stay just over a pixel of a sharp screen.
const LAMP_M = 0.05; // blender/fotf_d_nose.py MARKER_LENS
const LEAST_OF_SCREEN = 1.4 / 1700;
THREE.ShaderChunk.project_vertex += `
#ifdef THIN_LAMP
	float lampTall = ${LAMP_M.toFixed(4)} * projectionMatrix[ 1 ][ 1 ] / gl_Position.w;
	gl_Position.y += ( 0.5 - vEmissiveMapUv.y ) * max( 0.0, ${(2 * LEAST_OF_SCREEN).toFixed(6)} - lampTall ) * gl_Position.w;
#endif`;

const glsl = (n) => n.toFixed(4);
const LEGACY_LEVEL = { headlights: 'legacyHeadlights', amber: 'legacyAmber' }; // the legacy trains' own levels (config.js)

/** Marks the front lamps of `cars` for the lens shader. Their materials are shared by all trains, so they are marked once;
 * a copy (trainSigns.js tailMarker) drops the mark with its defines, and userData.lampLevel keeps the model's level for it. */
export function glare(cars) {
  for (const car of cars) {
    if (known.has(car)) continue;
    known.add(car);
    for (const [name, kind] of Object.entries(LAMPS)) {
      const material = car.getObjectByName(name)?.material;
      if (!material || material.defines?.LAMP_LENS !== undefined) continue;
      material.userData.lampLevel ??= material.emissiveIntensity;
      const over = kind === 'headlights' ? GLARE.toArray().map((g, i) => g / Math.max(material.emissive.toArray()[i], 1e-3)) : [1, 1, 1];
      material.defines = { ...material.defines, LAMP_LENS: '', LAMP_DARK: glsl(LOOK.lampsInTheDark[material.name.startsWith('legacy_') ? LEGACY_LEVEL[kind] : kind]), LAMP_GLARE: `vec3( ${over.map(glsl).join(', ')} )` };
      material.needsUpdate = true;
    }
  }
}

/** Writes into `at` the point just ahead of the amber lamp of the front car nearest `from`; false without cars. */
function nearestCar(cars, from, at) {
  let best = Infinity;
  for (const car of cars) {
    car.updateWorldMatrix(true, false);
    car.localToWorld(point.fromArray(LOOK.markerLamp.at));
    const d = point.distanceToSquared(from);
    if (d >= best) continue;
    best = d;
    at.copy(point);
  }
  return best < Infinity;
}

const way = new THREE.Vector3();

/** Keeps the player's own headlight in its tube: `rig` is the lead car (cameras.js), `s` where its front is on `track`. */
export function ownBeam(rig, track, s) {
  rig.updateWorldMatrix(true, false);
  way.set(0, 0, 1).transformDirection(rig.matrixWorld).setY(0).normalize();
  setTube(0, point.setFromMatrixPosition(rig.matrixWorld), way, track, s);
}

/**
 * @param {THREE.Scene} scene
 * @returns {{update: (fronts: {position: THREE.Vector3, forward: THREE.Vector3, track?: object, s?: number}[], tails: {position: THREE.Vector3}[], from: THREE.Vector3, cars?: THREE.Object3D[]) => void}}
 *   fronts: each train's headlight point and its forward direction, with its track and where its front is on it; tails: each tail-light point;
 *   from: the camera; cars: the front car of each train whose amber lamp is in view. Ends beyond
 *   LOOK.otherTrainLights.rangeM get no light.
 */
export function createTrainLights(scene) {
  const amber = { position: new THREE.Vector3(), amber: true }; // the lamp over the nearest front's door, one object for every frame
  const { fronts: frontCount, tails: tailCount, rangeM } = LOOK.otherTrainLights;
  const heads = Array.from({ length: frontCount }, () => {
    const light = new THREE.SpotLight(LOOK.headlightColour, 0, rangeM, LOOK.headlightAngleRad, LOOK.headlightPenumbra, 2);
    scene.add(light, light.target);
    return light;
  });
  const tails = Array.from({ length: tailCount }, () => {
    const light = new THREE.PointLight(LOOK.tailLightColour, 0, LOOK.tailLightRangeM, 2);
    scene.add(light);
    return light;
  });
  const near = (ends, from) => ends.filter((end) => end.position.distanceTo(from) < rangeM);

  return {
    update(frontEnds, tailEnds, from, cars = []) {
      const lit = nearestEnds(near(frontEnds, from), from, frontCount);
      const daylight = (scene.userData.daylight ?? 0) * (scene.userData.dayLevel ?? 1); // and dark under a night sky
      const level = headlightCd(daylight);
      glare(cars);
      heads.forEach((light, i) => {
        const end = lit[i];
        light.intensity = end ? level : 0;
        if (!end) return;
        light.position.copy(end.position);
        light.target.position.copy(end.position).addScaledVector(end.forward, LOOK.headlightAimAheadM);
        light.target.position.y -= LOOK.headlightHeightM;
        light.target.updateMatrixWorld();
        setTube(i + 1, end.position, end.forward, end.track, end.s); // the player's own lamp is 0
      });
      // One point light serves the nearest end of either kind, so the lamp over the door costs nothing more.
      const amberShown = nearestCar(cars, from, amber.position);
      const glowing = nearestEnds(near(tailEnds, from), from, tailCount);
      if (amberShown && amber.position.distanceTo(from) < Math.min(rangeM, glowing[0]?.position.distanceTo(from) ?? Infinity)) glowing[0] = amber;
      tails.forEach((light, i) => {
        const end = glowing[i];
        light.intensity = end ? (end.amber ? LOOK.markerLamp.cd : LOOK.tailLightCd * level / LOOK.headlightCd) : 0; // the tail dims by day as the headlights do
        if (!end) return;
        light.color.set(end.amber ? LOOK.markerLamp.colour : LOOK.tailLightColour);
        light.distance = end.amber ? LOOK.markerLamp.rangeM : LOOK.tailLightRangeM;
        light.position.copy(end.position);
      });
    },
  };
}
