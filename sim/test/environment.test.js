// Run with: npm test   (node --test)
// The daylight factor: open stretches merge, and light ramps down inside a portal.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as THREE from 'three';
import { DAYLIGHT, LOOK, MODELS } from '../src/config.js';
import { PLACE } from '../src/placeLight.js';
import { setDetail } from '../src/qualityLevels.js';
import { createEnvironment, daylightAt, distanceToOpen, openStretches, skyTurn } from '../src/environment.js';
import { hazeBelowHorizon, overcastLight, skyWithoutSun, tintSky } from '../src/skyPhoto.js';

const sections = {
  sections: [
    { type: 'box', s0: 513, s1: 750 },
    { type: 'open_cut', s0: 768, s1: 961 },
    { type: 'at_grade', s0: 961, s1: 1221 },
    { type: 'open_cut', s0: 1221, s1: 1461 },
  ],
};
const centerline = { segments: [{ kind: 'tunnel', s0: 0, s1: 440 }, { kind: 'cut', s0: 440, s1: 513 }, { kind: 'at_grade', s0: 789, s1: 1468 }] };

test('open stretches from sections.json and the centerline merge into one list', () => {
  assert.deepEqual(openStretches(sections, centerline), [[440, 513], [768, 1468]]);
  assert.deepEqual(openStretches(null, { segments: [] }), []);
});

test('open stretches a few metres apart are one: the gap is a joint in the data, not a tunnel', () => {
  const joint = { segments: [{ kind: 'bridge', s0: -16000, s1: -15649.88 }, { kind: 'bridge', s0: -15648, s1: -14000 }] };
  assert.deepEqual(openStretches(null, joint), [[-16000, -14000]]);
  const underpass = { segments: [{ kind: 'at_grade', s0: 0, s1: 100 }, { kind: 'at_grade', s0: 112, s1: 200 }] };
  assert.equal(openStretches(null, underpass).length, 2);
});

test('daylight is full in the open, gone deep in a tunnel and in between at a portal', () => {
  const open = openStretches(sections, centerline);
  assert.equal(distanceToOpen(open, 1000), 0);
  assert.equal(daylightAt(open, 1000, 25), 1);
  assert.equal(daylightAt(open, 700, 25), 0); // 68 m inside the box
  const mouth = daylightAt(open, 760, 25); // 8 m inside the portal
  assert.ok(mouth > 0.3 && mouth < 1, `expected partial daylight, got ${mouth}`);
  assert.equal(daylightAt([], 1000, 25), 0);
});

test('the ground bounce leaves the fill light in a tunnel exactly as it was', () => {
  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0x000000, 1, 100);
  const ambient = new THREE.HemisphereLight(0xdfe4f0, 0x2a2a2a, LOOK.ambient);
  const before = ambient.groundColor.getHex();
  const environment = createEnvironment(scene, ambient, null, { segments: [] }); // no open air: daylight 0
  environment.update(500, 'cab', 'open');
  assert.equal(ambient.groundColor.getHex(), before);
  assert.equal(ambient.intensity, LOOK.ambient);
});

test('a lining is nearly black from a seat in the train and from nowhere else', () => {
  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0x000000, 1, 100);
  const environment = createEnvironment(scene, new THREE.HemisphereLight(), null, { segments: [] });
  environment.update(500, 'outside', 0, true);
  assert.ok(PLACE.wallLevels[0] < 0.5 && PLACE.wallLevels[1] >= 0 && PLACE.wallLevels[1] < 0.5);
  environment.update(500, 'outside', 0);
  assert.deepEqual([...PLACE.wallLevels], [1, -1, 1]);
  environment.update(500, 'cab', 0);
  assert.deepEqual([...PLACE.wallLevels], [Math.fround(LOOK.tunnelWalls.cab), -1, 1]);
});

test('from a seat the car keeps most of a tunnel\'s fill light in the open air', () => {
  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0x000000, 1, 100);
  const ambient = new THREE.HemisphereLight();
  const environment = createEnvironment(scene, ambient, null, centerline);
  for (const [s, dark, fill] of [[200, true, LOOK.ambientOutside], [1100, false, DAYLIGHT.carFill]]) { // in the tunnel, then in the open air
    environment.update(s, 'outside', 0, true);
    assert.equal(ambient.intensity > 1, dark); // the light the rest of the world gets differs
    assert.ok(Math.abs(PLACE.wallLevels[2] * ambient.intensity - fill) < 1e-4);
  }
  environment.update(500, 'cab', 0);
  assert.equal(PLACE.wallLevels[2], 1);
});

test('after dark the car is brighter seen from outside, and not from a seat in it', () => {
  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0x000000, 1, 100);
  const environment = createEnvironment(scene, new THREE.HemisphereLight(), null, centerline);
  const evening = 21 * 3600;
  environment.update(1100, 'outside', 0, false, evening); // as cameras.view calls every view but the cab's
  assert.ok(PLACE.hour[3] > 1);
  environment.update(1100, 'outside', 0, true, evening);
  assert.equal(PLACE.hour[3], 0);
  environment.update(1100, 'outside', 0);
});

test('after dark the car is not brighter seen from a lit platform, whose lamps the eye is used to', () => {
  // from the platform's lamps the car looks as from an underground one: brighter again, riders and seats in the doorway
  // were white at Colma at dusk
  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0x000000, 1, 100);
  const line = { ...centerline, stations: [{ s_platform_start: 1050, s_platform_end: 1150 }] };
  const environment = createEnvironment(scene, new THREE.HemisphereLight(), null, line);
  const evening = 21 * 3600;
  const boostAt = (s) => {
    environment.update(s, 'outside', 0, false, evening);
    return PLACE.hour[3];
  };
  assert.equal(boostAt(1100), 0); // on the platform
  assert.equal(boostAt(1050), 0); // at its end
  assert.ok(boostAt(1400) > 1); // well past it, in the dark
  const fading = boostAt(1160);
  assert.ok(fading > 0 && fading < boostAt(1400), `${fading} just past the platform's end`);
  environment.update(1100, 'outside', 0);
});

test('after dark a car at an open platform is as bright inside from the platform as from a seat', () => {
  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0x000000, 1, 100);
  const line = { ...centerline, stations: [{ s_platform_start: 1050, s_platform_end: 1150 }] };
  const environment = createEnvironment(scene, new THREE.HemisphereLight(), null, line);
  const fillAt = (s, seated, timeS) => {
    environment.update(s, 'outside', 0, seated, timeS);
    return PLACE.wallLevels[2];
  };
  const night = 21 * 3600;
  assert.ok(fillAt(1100, true, night) > 1);
  assert.equal(fillAt(1100, false, night), fillAt(1100, true, night));
  assert.equal(fillAt(1400, false, night), 1); // past the platform the saloon's own brightening takes over
  assert.equal(fillAt(1100, false, 11 * 3600), 1); // and by day nothing changes
  setDetail('balanced');
  fillAt(1100, false, night);
  assert.equal(PLACE.saloonLook[0], 0, 'the lighter levels keep the plain panes');
  setDetail('high');
  fillAt(1100, false, night);
  assert.equal(PLACE.saloonLook[0], 1);
  environment.update(1100, 'outside', 0);
});

test('a jump to another place settles the eye at once, even with the clock stopped', () => {
  // Picture scripts stop the clock and move the camera; the eye kept the last place's daylight and
  // dimmed an underground station by the tunnel-from-day factor.
  const fresh = () => {
    const scene = new THREE.Scene();
    scene.fog = new THREE.Fog(0x000000, 1, 100);
    return createEnvironment(scene, new THREE.HemisphereLight(), null, centerline);
  };
  const levelAt = (environment, s, clock) => {
    environment.update(s, 'outside', clock);
    return PLACE.dayLevels[3];
  };
  const settled = levelAt(fresh(), 200, 10);
  const jumped = fresh();
  levelAt(jumped, 1100, 10); // in the open
  assert.equal(levelAt(jumped, 200, 10), settled); // the same stopped clock, deep in the tunnel
  const driven = fresh();
  levelAt(driven, 445, 10); // in the cut, open to the sky
  assert.notEqual(levelAt(driven, 430, 10.5), levelAt(fresh(), 430, 10)); // a short drive into the tunnel still adapts slowly
});

// Millbrae and San Bruno from above came out 1.9 times too bright. The train stood in a tunnel, the picture script stopped
// the clock and held the camera out in the open less than EYE_JUMP_M away, and the eye stayed used to the dark. So did the
// picture behind the pause menu, after a change to Outside just before the pause.
test('a short move out of a tunnel with the clock stopped settles the eye, and a drive out does not', () => {
  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0x000000, 1, 100);
  const environment = createEnvironment(scene, new THREE.HemisphereLight(), null, centerline);
  const day = (s, clock) => (environment.update(s, 'cab', clock), PLACE.dayLevels[1]);
  assert.ok(day(400, 10) > 1.8, 'inside, the day past the mouth glares');
  assert.ok(day(445, 10.02) > 1.8, 'driven out, the eye needs its time');
  assert.ok(day(445.5, 10.02) > 1.8, 'and standing still gives it none');
  assert.ok(day(400, 10.5) > 1);
  assert.ok(Math.abs(day(455, 10.5) - 1) < 0.01, 'moved out with the clock stopped');
});

test('a picture taken high above a tunnel is lit as open air', () => {
  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0x000000, 1, 100);
  const environment = createEnvironment(scene, new THREE.HemisphereLight(), null, centerline);
  const day = (overGround) => [environment.update(300, 'cab', 10, false, undefined, overGround), PLACE.dayLevels[1]];
  assert.ok(day(false)[1] > 1.8, 'in the tunnel');
  assert.deepEqual(day(true).map((x) => +x.toFixed(2)), [1, 1]);
});

test('from a lit underground platform the tunnel ahead is nearly black, as in the Cab Cam, and lit again once in it', () => {
  // the eye, or the Cab Cam's camera, is used to the platform's lamps, as it is to the day (DAYLIGHT.eye.tunnelFromDay)
  const at = (line) => {
    const scene = new THREE.Scene();
    scene.fog = new THREE.Fog(0x000000, 1, 100);
    const environment = createEnvironment(scene, new THREE.HemisphereLight(), null, line);
    return (s, view = 'cab', clock = 0) => {
      environment.update(s, view, clock);
      return PLACE.dayLevels[3];
    };
  };
  const { tunnelFromHall } = DAYLIGHT.eye;
  const underground = { segments: [], stations: [{ s_platform_start: 1000, s_platform_end: 1200 }] };
  const lining = at(underground);
  assert.equal(lining(1100), Math.fround(tunnelFromHall)); // standing at the platform: a jump settles the eye at once
  assert.equal(lining(1100, 'outside'), Math.fround(tunnelFromHall));
  assert.equal(PLACE.saloonLook[1], 1, 'the blue lamps and telephone boxes past the platform keep their light');
  assert.equal(lining(3000), 1); // deep in the tunnel, between stations: as it was
  const leaving = at(underground);
  leaving(1190, 'cab', 10);
  const justOut = leaving(1230, 'cab', 10.5); // 30 m past the end half a second later: still getting used to the dark
  assert.ok(justOut > tunnelFromHall && justOut < 1, `${justOut} just out of the station`);
  const segments = [{ kind: 'at_grade', s0: 900, s1: 1300 }];
  assert.equal(at({ segments, stations: underground.stations })(1100), at({ segments })(1100)); // an open-air station: the day's eye, as before
});

test("the sky's light has no sun in it and sunlit ground below the horizon", () => {
  const photo = new THREE.DataTexture(new Float32Array([0.1, 0.2, 0.4, 1, 900, 800, 700, 1, 0, 0, 0.3, 1, 0, 0, 0.3, 1]), 2, 2, THREE.RGBAFormat, THREE.FloatType);
  const { data } = skyWithoutSun(photo, 2, [0.5, 0.25, 0.125], 1).image;
  assert.deepEqual([...data.slice(4, 8)], [2, 2, 2, 1]); // the sun, capped
  assert.ok(Math.abs(data[2] - 0.4) < 1e-6); // the sky, as photographed
  assert.deepEqual([...data.slice(8, 11)], [0.5, 0.25, 0.125]);
  const grey = skyWithoutSun(photo, 2, [0.5, 0.25, 0.125], 0).image.data; // none of the sky's blue
  assert.ok(Math.abs(grey[0] - grey[2]) < 1e-6 && Math.abs(grey[0] + grey[1] + grey[2] - data[0] - data[1] - data[2]) < 1e-5);
});

test("the photo's sun is turned to stand where the light comes from", () => {
  // three.js finds a direction's place across an equirectangular photo as atan2(z, x) / 2 pi + 0.5,
  // after turning the direction back by the scene's rotation.
  const sunU = 0.6;
  const direction = [-0.8, 0.5, 0.4];
  const turned = new THREE.Vector3(...direction).applyAxisAngle(new THREE.Vector3(0, 1, 0), -skyTurn(sunU, direction));
  assert.ok(Math.abs(Math.atan2(turned.z, turned.x) / (2 * Math.PI) + 0.5 - sunU) < 1e-9);
});

test("the background's blue takes the tint, and its cloud and haze do not", () => {
  const deepBlue = [0.1, 0.2, 0.5, 1];
  const cloud = [0.8, 0.8, 0.8, 1];
  const sky = new THREE.DataTexture(new Float32Array([...deepBlue, ...cloud]), 2, 1, THREE.RGBAFormat, THREE.FloatType);
  const { data } = tintSky(sky, [1, 0.5, 2]).image;
  [0.1, 0.1, 1, 1].forEach((v, i) => assert.ok(Math.abs(data[i] - v) < 1e-6, `channel ${i}: ${data[i]}`));
  cloud.forEach((v, i) => assert.ok(Math.abs(data[4 + i] - v) < 1e-6));
});

test("below the horizon the background is the horizon's own mean colour, and the photo is untouched", () => {
  const rows = 8; // the band read is HORIZON_BAND_ROWS above the middle, so here the top row
  const pixels = new Float32Array(rows * 2 * 4).fill(0.25);
  pixels.set([0.2, 0.4, 0.6, 1, 0.4, 0.6, 0.8, 1]);
  const photo = new THREE.DataTexture(pixels, 2, rows, THREE.RGBAFormat, THREE.FloatType);
  const { data } = hazeBelowHorizon(photo).image;
  const below = (rows / 2) * 2 * 4;
  [0.3, 0.5, 0.7].forEach((v, i) => assert.ok(Math.abs(data[below + i] - v) < 1e-6));
  assert.equal(data[below - 4], 0.25); // above it, as photographed
  assert.equal(photo.image.data[below], 0.25);
});

test('in a storm a strike of lightning lifts the sky and its light for a moment and asks for its thunder', async () => {
  const { lookOf } = await import('../src/weather.js');
  const lit = (kind) => {
    const scene = new THREE.Scene();
    scene.fog = new THREE.Fog(0x000000, 1, 100);
    const ambient = new THREE.HemisphereLight(0xdfe4f0, 0x2a2a2a, LOOK.ambient);
    const environment = createEnvironment(scene, ambient, null, { segments: [{ kind: 'at_grade', s0: 0, s1: 5000 }] }, 'north', null, true, { weather: () => lookOf(kind, 0) });
    const levels = [];
    let thunders = 0;
    for (let frame = 0; frame < 120 * 60; frame++) {
      environment.update(1000, 'cab', frame / 60);
      levels.push(scene.environmentIntensity);
      if (environment.thunder) thunders++;
    }
    return { low: Math.min(...levels), high: Math.max(...levels), thunders };
  };
  const storm = lit('storm');
  assert.ok(storm.thunders >= 2, `strikes in two minutes: ${storm.thunders}`);
  assert.ok(storm.high > storm.low * 1.05, 'the light lifts');
  assert.ok(storm.high <= storm.low * 2.6, 'by at most the near lift');
  const rain = lit('rain');
  assert.equal(rain.thunders, 0);
  assert.equal(rain.high, rain.low);
});

test('under cloud the light is a grey sky three times as bright overhead as at the horizon, as strong as the clear one', () => {
  const [width, height] = [8, 64];
  const pixels = new Float32Array(width * height * 4);
  for (let i = 0; i < pixels.length; i += 4) pixels.set([0.2, 0.4, 0.9, 1], i); // a blue sky
  const clear = skyWithoutSun(new THREE.DataTexture(pixels, width, height, THREE.RGBAFormat, THREE.FloatType), 2, [0.5, 0.25, 0.125], 1);
  const grey = overcastLight(clear);
  const { data } = grey.image;
  assert.equal(grey.image.width, width); // the same size of sky, so no shader is made again
  const row = (r) => data.slice(r * grey.image.width * 4, r * grey.image.width * 4 + 3);
  const [top, horizon] = [row(0), row(grey.image.height / 2 - 1)];
  assert.ok(top[0] === top[1] && top[1] === top[2], 'grey');
  assert.ok(Math.abs(top[0] / horizon[0] - 3) < 0.15, `overhead to horizon ${top[0] / horizon[0]}`);
  assert.deepEqual([...row(grey.image.height - 1)], [0.5, 0.25, 0.125]); // the ground as before
  const mean = (texture) => { // above the horizon, over the sky's solid angle
    const { data: d, width: w, height: h } = texture.image;
    let [sum, weight] = [0, 0];
    for (let r = 0; r < h / 2; r++) {
      const cos = Math.cos((0.5 - (r + 0.5) / h) * Math.PI);
      for (let x = 0; x < w; x++) {
        const i = (r * w + x) * 4;
        sum += (0.2126 * d[i] + 0.7152 * d[i + 1] + 0.0722 * d[i + 2]) * cos;
        weight += cos;
      }
    }
    return sum / weight;
  };
  assert.ok(Math.abs(mean(grey) / mean(clear) - 1) < 0.02, `as strong: ${mean(grey)} against ${mean(clear)}`);
});

test('in rain the open air is wet, and a tunnel stays dry to the shader', async () => {
  const { lookOf } = await import('../src/weather.js');
  const wetAt = (kind) => {
    const scene = new THREE.Scene();
    scene.fog = new THREE.Fog(0x000000, 1, 100);
    const ambient = new THREE.HemisphereLight(0xdfe4f0, 0x2a2a2a, LOOK.ambient);
    const environment = createEnvironment(scene, ambient, null, { segments: [{ kind: 'at_grade', s0: 0, s1: 5000 }] }, 'north', null, true, { weather: () => lookOf(kind, 0) });
    environment.update(1000, 'cab', 0);
    return PLACE.weather[0];
  };
  assert.ok(Math.abs(wetAt('rain') - lookOf('rain', 0).wet) < 1e-6);
  assert.equal(wetAt('clear'), 0);
  const { readFileSync } = await import('node:fs');
  const shader = readFileSync(new URL('../src/placeLight.js', import.meta.url), 'utf8');
  assert.match(shader, /wetHere = weather\.x \* daylightAt/, 'under cover of a tunnel, by its daylight');
  assert.match(shader, /!defined\( CAB_LIT \) && !defined\( CAR_LIT \) && !defined\( RIDER \)/, 'never inside the cab or a car');
  assert.match(shader, /!defined\( PROBE_LIT \) \|\| defined\( STATION_HALL \)/, 'a station, yes; a saloon that mirrors itself, no');
});

test('in a tunnel the fog reaches as far as the coming train from a camera far ahead of it', () => {
  const fogFrom = (aheadM) => {
    const scene = new THREE.Scene();
    scene.fog = new THREE.Fog(0x000000, 1, 100);
    createEnvironment(scene, new THREE.HemisphereLight(), null, { segments: [] }).update(500, 'trackside', 0, false, undefined, false, aheadM);
    return scene.fog.far;
  };
  assert.equal(fogFrom(0), MODELS.showBehindM); // nothing is drawn farther back
  assert.equal(fogFrom(-20), MODELS.showBehindM);
  assert.equal(fogFrom(250), MODELS.showBehindM + 250);
  assert.equal(fogFrom(MODELS.showAheadM), LOOK.fogFarM);
});
