// Tests for the other trains' headlights and tail lights (src/trainLights.js) and the
// headlight settings they share with the player's train (config.js LOOK).
// Run with: npm test
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import * as THREE from 'three';
import { LOOK } from '../src/config.js';
import { createTrainLights, headlightCd, nearestEnds } from '../src/trainLights.js';
import { BLOCKS, IN_TUBE, setTube, TUBES } from '../src/tubeWalls.js';
import { NORTH as NORTH_BLOCKS, SOUTH as SOUTH_BLOCKS } from '../src/tubeBlocksData.js';
import { NORTH, SOUTH } from '../src/tubeWallsData.js';
import { lookOf } from '../src/weather.js';

const end = (x, z = 0) => ({ position: new THREE.Vector3(x, 1, z), forward: new THREE.Vector3(0, 0, -1) });

test('nearestEnds keeps the ends nearest the camera, nearest first', () => {
  const ends = [end(50), end(5), end(300), end(-20)];
  const picked = nearestEnds(ends, new THREE.Vector3(0, 1, 0), 2);
  assert.deepEqual(picked.map((e) => e.position.x), [5, -20]);
  assert.equal(nearestEnds([], new THREE.Vector3(), 2).length, 0);
});

test('the scene keeps a fixed set of lights and gives them to the nearest train ends', () => {
  const scene = new THREE.Scene();
  const lights = createTrainLights(scene);
  const spots = scene.children.filter((o) => o.isSpotLight);
  const points = scene.children.filter((o) => o.isPointLight);
  assert.equal(spots.length, LOOK.otherTrainLights.fronts);
  assert.equal(points.length, LOOK.otherTrainLights.tails);
  assert.ok(spots.every((l) => !l.castShadow) && points.every((l) => !l.castShadow), 'no light casts a shadow');

  const camera = new THREE.Vector3(0, 1, 0);
  lights.update([end(30), end(10), end(LOOK.otherTrainLights.rangeM + 50)], [end(0, 8)], camera);
  assert.deepEqual(spots.map((l) => l.intensity), [LOOK.headlightCd, LOOK.headlightCd]);
  assert.equal(spots[0].position.x, 10, 'the nearest front gets the first light');
  // Aimed down the track ahead of the front, at the rails.
  assert.ok(spots[0].target.position.z < spots[0].position.z && spots[0].target.position.y < spots[0].position.y);
  assert.equal(points[0].intensity, LOOK.tailLightCd);

  // A train beyond the range, and no tails at all: those lights go dark, and none is added.
  lights.update([end(LOOK.otherTrainLights.rangeM + 50)], [], camera);
  assert.ok(spots.every((l) => l.intensity === 0) && points[0].intensity === 0);
  assert.equal(scene.children.filter((o) => o.isLight).length, spots.length + points.length);
});

test('headlight and tail-light levels keep the real ratio between them', () => {
  // 49 CFR 229.125: a headlight's peak is at least 200,000 cd. 49 CFR 221.14: a rear marker
  // gives 100 to 1,000 cd. The sim scales both by the same factor (config.js LOOK).
  const ratio = LOOK.tailLightCd / LOOK.headlightCd;
  assert.ok(ratio >= 100 / 200000 && ratio <= 1000 / 200000, `tail/head ratio ${ratio}`);
});

test('the headlight beam has a dim spill round it, in the shader of every lit material', () => {
  const { share, angleRad } = LOOK.headlightSpill;
  assert.ok(share > 0 && share < 0.1 && angleRad > LOOK.headlightAngleRad, 'wider and much dimmer than the beam');
  assert.ok(THREE.ShaderChunk.lights_pars_begin.includes(`${share.toFixed(4)} * smoothstep(`));
});

test('in the dark the front lamps glare and the amber lamp over the door gets the point light; by day they are as modelled', () => {
  const scene = new THREE.Scene();
  const lights = createTrainLights(scene);
  const point = scene.children.find((o) => o.isPointLight);
  const lens = new THREE.MeshStandardMaterial({ emissive: 0xe4eaff, emissiveIntensity: 6 });
  const amber = new THREE.MeshStandardMaterial({ emissive: 0xff961e, emissiveIntensity: 5 });
  const front = new THREE.Group();
  front.add(Object.assign(new THREE.Mesh(new THREE.BoxGeometry(), lens), { name: 'headlight_left' }));
  front.add(Object.assign(new THREE.Mesh(new THREE.BoxGeometry(), amber), { name: 'marker_bar' }));
  front.position.set(0, 0, -20);
  const camera = new THREE.Vector3(0, 1, 0);
  const tail = end(0, 60); // farther off than the front

  scene.userData.daylight = 0;
  lights.update([], [tail], camera, [front]);
  // What the lens shader gives (LAMP_LENS in emissivemap_fragment) with `day` the daylight where the lens is.
  const shown = (material, day) => {
    const { LAMP_DARK, LAMP_GLARE } = material.defines;
    const glare = LAMP_GLARE.slice(LAMP_GLARE.indexOf('(') + 1, -1).split(',').map(Number); // vec3( r, g, b )
    return material.emissive.toArray().map((c, i) => c * material.emissiveIntensity * THREE.MathUtils.lerp(glare[i], 1, day) * THREE.MathUtils.lerp(Number(LAMP_DARK), 1, day));
  };
  const white = new THREE.Color(LOOK.headlightGlareColour).toArray();
  const near = (a, b) => Math.abs(a - b) <= 1e-3 * Math.max(Math.abs(b), 1); // the defines carry four decimals
  shown(lens, 0).forEach((c, i) => assert.ok(near(c, white[i] * 6 * LOOK.lampsInTheDark.headlights), 'in the dark the glare is white'));
  shown(amber, 0).forEach((c, i) => assert.ok(near(c, amber.emissive.toArray()[i] * 5 * LOOK.lampsInTheDark.amber), 'the amber lamp keeps its colour'));
  shown(lens, 1).forEach((c, i) => assert.ok(near(c, new THREE.Color(0xe4eaff).toArray()[i] * 6), 'by day as modelled'));
  assert.equal(point.intensity, LOOK.markerLamp.cd, 'the nearer end of the two is the amber lamp');
  assert.equal(point.color.getHex(), new THREE.Color(LOOK.markerLamp.colour).getHex());

  scene.userData.daylight = 1;
  lights.update([], [tail], camera, []);
  const byDay = LOOK.tailLightCd * LOOK.headlightDaylightShare;
  assert.ok(Math.abs(point.intensity - byDay) < 1e-9, 'with no front in view the tail has it again, as dim by day as a headlight');
  scene.userData.daylight = 0;
  lights.update([], [tail], camera, []);
  assert.equal(point.intensity, LOOK.tailLightCd, 'and at full strength in a tunnel');
});

test('the lamps of the player\'s train get their lens shader as it loads, not after its saloon is photographed', () => {
  const car = readFileSync(new URL('../src/car.js', import.meta.url), 'utf8');
  const marked = car.indexOf('glare([exterior]);');
  assert.ok(marked > car.indexOf('tailMarker(car);'), 'marked while loading, once the tail has a material of its own');
  assert.ok(marked < car.indexOf('return {', marked) && marked < car.indexOf('mirrorSaloon'));
});

test('a lens glares by the daylight where the train is, not where the camera is', () => {
  // From the open air, a train still inside a tunnel mouth showed its lamps at their daytime level: two faint dots.
  const scene = new THREE.Scene();
  const lights = createTrainLights(scene);
  const lens = new THREE.MeshStandardMaterial({ emissive: 0xe4eaff, emissiveIntensity: 6 });
  const front = new THREE.Group();
  front.add(Object.assign(new THREE.Mesh(new THREE.BoxGeometry(), lens), { name: 'headlight_right' }));
  const camera = new THREE.Vector3(0, 1, 0);
  for (const daylight of [1, 0, 0.5]) {
    scene.userData.daylight = daylight;
    lights.update([], [], camera, [front]);
    assert.equal(lens.emissiveIntensity, 6, 'the camera\'s daylight leaves the shared lens alone');
    assert.equal(lens.emissive.getHex(), 0xe4eaff);
  }
  assert.ok('LAMP_LENS' in lens.defines && lens.defines.STANDARD === '', 'the lens shader takes it, and stays a standard one');
  const chunk = THREE.ShaderChunk.emissivemap_fragment;
  const block = chunk.slice(chunk.indexOf('#ifdef LAMP_LENS'));
  assert.match(block, /daylightAt\( - vViewPosition \) \* hour\.x/, 'the daylight at the lens, under the day\'s sky');
  assert.match(block, /lensDay = min\( .*, 1\.0 \);/, 'a bright grey sky counts as full daylight');
  assert.match(block, /vec3 emissive = emissive \* lensShare/, 'the bloom mark (grade.js) follows it too');
  // A copy made for a tail lamp (trainSigns.js tailMarker) is red and modelled, so it must not take the glare along.
  assert.ok(!('LAMP_LENS' in lens.clone().defines));
});

test('the mirrored part of a headlight is held back, in the spot lights only', () => {
  const loops = THREE.ShaderChunk.lights_fragment_begin.split('#pragma unroll_loop_start').slice(1).map((loop) => loop.split('#pragma unroll_loop_end')[0]);
  const held = loops.filter((loop) => loop.includes('mirroredBefore'));
  assert.equal(held.length, 1);
  assert.match(held[0], /NUM_SPOT_LIGHTS/);
  assert.equal(held[0].match(/RE_Direct\(/g).length, 1, 'the light is added once');
  assert.match(held[0], /upright \* \( 1\.0 - metalnessFactor \)/, 'walls, posters and signs mirror much less, metal as before');
});

test("the legacy trains' lamps have their own, lower levels in the dark", () => {
  const scene = new THREE.Scene();
  scene.userData.daylight = 0;
  const lights = createTrainLights(scene);
  const levelOf = (name, node = 'marker_bar') => {
    const material = new THREE.MeshStandardMaterial({ name, emissive: 0xffffff, emissiveIntensity: 5 });
    const front = new THREE.Group();
    front.add(Object.assign(new THREE.Mesh(new THREE.BoxGeometry(), material), { name: node }));
    lights.update([], [], new THREE.Vector3(), [front]);
    return Number(material.defines.LAMP_DARK) * material.emissiveIntensity;
  };
  assert.equal(levelOf('emit_marker'), 5 * LOOK.lampsInTheDark.amber, "the current train's lamp is as it was");
  assert.equal(levelOf('legacy_emit_marker'), 5 * LOOK.lampsInTheDark.legacyAmber);
  assert.equal(levelOf('emit_headlight', 'headlight_left'), 5 * LOOK.lampsInTheDark.headlights);
  assert.equal(levelOf('legacy_emit_headlight', 'headlight_left'), 5 * LOOK.lampsInTheDark.legacyHeadlights);
});

test('no weather turns a headlight below its daytime level', () => {
  // Under cloud and fog the sky is brighter than on a clear day (weather.js), and the beam took light away: posts turned navy.
  for (const kind of ['clear', 'cloudy', 'fog', 'rain', 'storm']) {
    const level = headlightCd(lookOf(kind, 1).sky);
    assert.ok(level >= LOOK.headlightCd * LOOK.headlightDaylightShare - 1e-6 && level <= LOOK.headlightCd, `${kind}: ${level}`);
  }
});

test('a headlight stays in its own tube until the front nears the mouth, and then opens little by little', () => {
  // A straight track to the south (z grows) with a tube of 3 m on the left up to about s 9555 and one of 2.4 m on the right all along.
  const track = { modelDir: 1, length: 42282, at: (s, out) => ((out[0] = 0), (out[2] = s), out), endAhead: () => 42282 };
  const smooth = (a, b, v) => { const t = Math.min(1, Math.max(0, (v - a) / (b - a))); return t * t * (3 - 2 * t); };
  const lit = (s, x, sAt) => { // inTube of the shader
    setTube(1, { x: 0, y: 2, z: s }, { x: 0, z: 1 }, track, s);
    const z = sAt - s;
    const clamp = (v) => Math.min(1, Math.max(0, v));
    return [0, 1, 2, 3].reduce((all, i) => {
      const [begins, ends, wide] = [0, 4, 8].map((k) => TUBES[16 + k + i]);
      const at = Math.min(z, ends);
      const edge = 0.4 - 0.4 * clamp(z - ends);
      return all * (1 - smooth(edge - 0.3, edge, ((i < 2 ? 1 : -1) * x * at) / z - wide - 0.005 * at) * clamp(z - begins));
    }, 1);
  };
  const mouth = NORTH[0].find(([, to]) => to >= 9550 && to <= 9560)[1];
  assert.equal(lit(mouth - 40, 6, mouth + 10), 0, 'the platform beside the mouth is dark');
  assert.equal(lit(mouth - 40, 1.5, mouth + 10), 1, 'its own rails are lit');
  assert.equal(lit(mouth + 1, 6, mouth + 10), 1, 'and the platform is once the front is out');
  assert.equal(lit(mouth + 1, -6, mouth + 10), 0, 'but nothing beyond the wall on the other side');
  let before = 0;
  for (let s = mouth - 60; s <= mouth + 1; s += 0.25) {
    const now = lit(s, 6, mouth + 10);
    assert.ok(now >= before - 1e-6 && now - before < 0.35, `at s ${s} it goes from ${before} to ${now}`);
    before = now;
  }
  setTube(1, { x: 0, y: 2, z: 0 }, { x: 0, z: 1 });
  assert.equal(Math.min(...TUBES.slice(16, 20)), 1e4, 'without a track nothing holds the light');
  assert.ok(THREE.ShaderChunk.lights_fragment_begin.includes(IN_TUBE));
});

test('the walls close beside the tracks end at the platforms of every underground station', () => {
  for (const [walls, name] of [[NORTH, 'centerline_red_millbrae'], [SOUTH, 'centerline_red_toward_millbrae']]) {
    for (const side of walls) for (const [i, [from, to, wide]] of side.entries()) assert.ok(to > from && wide > 1.7 && wide <= 5.3 && (i === 0 || from > side[i - 1][1]));
    const { stations } = JSON.parse(readFileSync(new URL(`../../assets/sf/${name}.json`, import.meta.url)));
    for (const { name: station, s_platform_start: start, s_platform_end: end, platform_side: at } of stations) {
      const side = walls[at === 'right' ? 1 : 0];
      const beside = side.reduce((m, [from, to]) => m + Math.max(0, Math.min(to, end) - Math.max(from, start)), 0);
      assert.ok(beside < 45, `${station}: a wall along ${beside.toFixed(0)} m of its platform`);
    }
  }
});

test('a lift or stair block on the platform holds a headlight back, and its own face stays lit', () => {
  // The straight track of the test above, with the north track's blocks: at 24th St a block on the island from s 4866.5 to
  // 4877.5, 4.25 to 5.65 m to the left.
  const track = { modelDir: 1, length: 42282, at: (s, out) => ((out[0] = 0), (out[2] = s), out), endAhead: () => 42282 };
  const block = NORTH_BLOCKS.find(([from]) => from === 4866.5);
  assert.deepEqual(block, [4866.5, 4877.5, 4.25, 5.65]);
  const smooth = (a, b, v) => { const t = Math.min(1, Math.max(0, (v - a) / (b - a))); return t * t * (3 - 2 * t); };
  const clamp = (v) => Math.min(1, Math.max(0, v));
  const lit = (s, x, sAt) => { // the blocks' part of inTube in the shader, for lamp 1
    setTube(1, { x: 0, y: 2, z: s }, { x: 0, z: 1 }, track, s);
    const z = sAt - s;
    let through = 1;
    for (let n = 0; n < 8; n++) {
      const k = 32 + 16 * Math.floor(n / 4) + (n % 4);
      const [from, to, near, far] = [0, 4, 8, 12].map((m) => BLOCKS[k + m]);
      const a = Math.max(from, 0), b = Math.min(z, to);
      const away = near + far >= 0 ? 1 : -1; // out from the track on the block's side
      const side = (at) => away * ((x * at) / z - (TUBES[28] + TUBES[29] * at) * at);
      const [nearFace, farFace] = [Math.min(away * near, away * far), Math.max(away * near, away * far)];
      const held = smooth(nearFace, nearFace + 0.15, Math.max(side(a), side(b)) - (z <= to ? 0.1 : 0)) * (1 - smooth(farFace - 0.15, farFace, Math.min(side(a), side(b))))
        * clamp((z - from - 0.1) / 0.15) * (b >= a ? 1 : 0);
      through *= 1 - held;
    }
    return through;
  };
  assert.equal(lit(4840, 7, 4890), 0, 'the floor behind the block is dark');
  assert.equal(lit(4840, 4.5, 4860), 1, 'the floor before it is lit');
  assert.equal(lit(4840, 4.25, 4872), 1, 'and so is the face the lamp sees');
  assert.equal(lit(4840, 2, 4890), 1, 'the platform edge past it too');
  assert.equal(lit(4880, 7, 4890), 1, 'once the lamp is past the block, it holds nothing back');
  // At 24th St: lines that skim the block within the face's allowance.
  assert.equal(lit(4840, (4.45 * 50) / 37.5, 4890), 0, 'a line past the block that cuts its near corner 0.2 m deep is held');
  assert.equal(lit(4840, (5.48 * 32) / 26.5, 4872), 0, 'and one that comes in 0.17 m inside its far side');
  setTube(1, { x: 0, y: 2, z: 0 }, { x: 0, z: 1 });
  assert.equal(Math.min(...BLOCKS.slice(32, 64)), 1e4, 'without a track no block is set');
});

test('the blocks list is in order along each track, and its blocks stand clear of the track and are not walls', () => {
  for (const list of [NORTH_BLOCKS, SOUTH_BLOCKS]) {
    assert.ok(list.length > 50);
    for (const [i, [from, to, near, far]] of list.entries()) {
      assert.ok(to > from && to - from <= 41 && far - near >= 0.6 && Math.min(Math.abs(near), Math.abs(far)) >= 3.2, `${from}`);
      assert.ok(i === 0 || from >= list[i - 1][0]);
    }
  }
});

test('the tail light starts past the coupler, and only the tail light does', () => {
  const chunk = THREE.ShaderChunk.lights_pars_begin;
  const [dark, full] = LOOK.tailLightStartsM;
  assert.ok(dark < full && full < LOOK.tailLightRangeM);
  assert.ok(chunk.includes(`if ( pointLight.distance == ${LOOK.tailLightRangeM.toFixed(1)} ) light.color *= smoothstep( ${dark.toFixed(2)}, ${full.toFixed(2)}, lightDistance );`));
  assert.notEqual(LOOK.markerLamp.rangeM, LOOK.tailLightRangeM, 'the range tells the tail light from the others');
  assert.notEqual(LOOK.cabLightRangeM, LOOK.tailLightRangeM);
});
