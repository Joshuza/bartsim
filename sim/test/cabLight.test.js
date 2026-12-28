// The cab's baked light by place (src/cabLight.js): dim in a tunnel, brighter at a platform.
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import * as THREE from 'three';
import { cabLampTarget, cabLightTarget, createCabLight } from '../src/cabLight.js';
import { CAR, CAR_COUNTS, consistLength, DAYLIGHT, STOP, setTrain } from '../src/config.js';
import { createTrack } from '../src/track.js';

const haveAssets = existsSync(new URL('../../assets/sf/models.json', import.meta.url));
const track = {
  stations: [{ s_platform_start: 1000, s_platform_end: 1200 }],
  kindAt: (s) => (s < 3000 ? 'tunnel' : 'at_grade'),
};

test('the cab is dimmest in a tunnel and lighter at a platform and in the open air', () => {
  assert.equal(cabLightTarget(track, 500), CAR.cabLight.tunnel);
  assert.equal(cabLightTarget(track, 1100), CAR.cabLight.platform);
  assert.equal(cabLightTarget(track, 990), CAR.cabLight.platform, 'the platform light reaches in just before it');
  assert.equal(cabLightTarget(track, 4000), CAR.cabLight.open);
  assert.ok(CAR.cabLight.tunnel < CAR.cabLight.platform && CAR.cabLight.tunnel < CAR.cabLight.open, 'a tunnel is the darkest');
});

// The cab went tunnel-dark at every underground station where ten cars stopped a hand's breadth past the mark.
test('a full-length train standing at a platform has its light in the cab, wherever within the stop it stands', () => {
  for (const pastM of [0, 0.3, STOP.toleranceM, 1.53 + STOP.toleranceM]) assert.equal(cabLightTarget(track, 1200 + pastM), CAR.cabLight.platform, `${pastM} m past the end`);
  assert.equal(cabLightTarget(track, 1240), CAR.cabLight.tunnel, 'and the tunnel is dark again further on');
});

test('the baked materials ease toward the new level instead of jumping', () => {
  const material = new THREE.MeshStandardMaterial({ name: 'fotf_cab_wall_baked' });
  const cab = new THREE.Object3D();
  cab.add(new THREE.Mesh(new THREE.BufferGeometry(), material));
  const light = createCabLight(cab, track);
  light.update(500, 0);
  assert.equal(material.emissiveIntensity, CAR.cabLight.tunnel, 'the first frame is set at once');
  light.update(1100, 0.1);
  const eased = material.emissiveIntensity;
  assert.ok(eased > CAR.cabLight.tunnel && eased < CAR.cabLight.platform, 'part of the way after 0.1 s');
  light.update(1100, 10);
  assert.ok(Math.abs(material.emissiveIntensity - CAR.cabLight.platform) < 1e-3, 'settled');
});

test("the older train's dark cab gets more of an underground platform's light", () => {
  setTrain('legacy');
  try {
    assert.ok(cabLightTarget(track, 1100) > 2 * CAR.cabLight.platform);
    assert.equal(cabLightTarget(track, 500), CAR.cabLight.tunnel, 'the tunnel stays dark');
  } finally {
    setTrain('fotf');
  }
  assert.equal(cabLightTarget(track, 1100), CAR.cabLight.platform);
});

// The sky's light fell to nothing within 25 m of a portal, so the cab turned tan in one frame.
test("the sky's light on the cab eases over about two seconds as the daylight drops at a portal", () => {
  const material = new THREE.MeshStandardMaterial({ name: 'fotf_cab_wall_baked' });
  const cab = new THREE.Object3D();
  cab.add(new THREE.Mesh(new THREE.BufferGeometry(), material));
  const scene = { environment: new THREE.Texture(), userData: { daylight: 1 }, environmentRotation: new THREE.Euler() };
  const light = createCabLight(cab, track, scene);
  const full = DAYLIGHT.skyLight * CAR.cabDaylight.sky;
  light.update(4000, 0);
  assert.equal(material.envMap, scene.environment, 'the cab carries the sky itself');
  assert.equal(material.envMapIntensity, full, 'the first frame is set at once');
  scene.userData.daylight = 0; // into the tunnel
  light.update(500, 0.1);
  assert.ok(material.envMapIntensity > 0.8 * full, 'most of the sky is still there a tenth of a second in');
  light.update(500, 0.6);
  assert.ok(material.envMapIntensity > 0.12 * full && material.envMapIntensity < 0.75 * full, 'part of the way after half a second');
  light.update(500, 2.1);
  assert.ok(material.envMapIntensity < 0.06 * full, 'nearly all gone after two seconds');
});

test('after dark the cab light is off in the open, and underground it stays as it is by day', () => {
  const { tunnel, platform, night, nightPlatform, nightLamp } = CAR.cabLight;
  const under = { ...track, kindAt: () => 'tunnel' };
  const open = { ...track, kindAt: () => 'aerial' };
  assert.equal(cabLightTarget(open, 4000, 0), night);
  assert.equal(cabLightTarget(open, 1100, 0), nightPlatform, 'the platform lamps still reach in');
  assert.equal(cabLampTarget(open, 4000, 0), nightLamp);
  assert.ok(night < tunnel && nightPlatform < platform && nightLamp < 1);
  for (const day of [0, 1]) {
    assert.equal(cabLightTarget(under, 500, day), tunnel);
    assert.equal(cabLightTarget(under, 1100, day), platform);
    assert.equal(cabLampTarget(under, 500, day), 1);
  }
  assert.equal(cabLampTarget(open, 4000, 1), 1);
});

// The line counts as open air in parts of San Bruno's hall and all of SFO's, so a short train's cab went as dark there as in the open.
test('after dark the cab is lit in a closed station, whatever the length of the train', { skip: !haveAssets && 'no models' }, () => {
  const read = (name) => createTrack(JSON.parse(readFileSync(new URL(`../../assets/sf/${name}.json`, import.meta.url))));
  for (const [name, halls] of [['centerline_red', ['San Bruno', 'San Francisco International Airport']], ['centerline_red_toward_millbrae', ['San Bruno', 'San Francisco International Airport']]]) {
    const line = read(name);
    for (const station of line.stations.filter((st) => halls.includes(st.name))) {
      for (let cars = CAR_COUNTS.min; cars <= CAR_COUNTS.max; cars++) {
        const s = line.stopPoint(station, consistLength(cars));
        assert.equal(cabLightTarget(line, s, 0), CAR.cabLight.platform, `${name}, ${station.name}, ${cars} cars`);
        assert.equal(cabLampTarget(line, s, 0), 1, `${name}, ${station.name}, ${cars} cars: the lamp`);
      }
    }
    const open = line.stations.find((st) => st.name === 'Daly City');
    assert.equal(cabLightTarget(line, line.stopPoint(open), 0), CAR.cabLight.nightPlatform, 'an open platform as before');
  }
});
