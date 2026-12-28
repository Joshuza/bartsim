// Daylight on the open-air stretches: the sky, a sun, and how much of both reach the train.
//
// South of Glen Park the line comes up into an open cut and runs beside the I-280 freeway,
// and half of Balboa Park station is open to the sky. There the sky is a photographed one, one
// for each direction, chosen to match the day BART's own Cab Cam film of it was shot
// (DAYLIGHT.skies). It is shown as the background and used as image-based light.
// The photo's sun is taken out of that light and put back as a directional sun, which can cast
// shadows. With a time of day (byClock), the sun stands where dayTime.js puts it at that hour, and
// once it is low the sky is the two photographed skies nearest its height, mixed by skyMix.js (skiesAt).
//
// How much daylight reaches the camera is the daylight factor: 1 in open air, 0 in tunnels, ramping
// over DAYLIGHT.rampM inside each portal. It sets the fill light, the fog and the headlights. The sun
// and the sky are worked out for each pixel instead, from where it is (placeLight.js), so the world
// past a portal is in daylight while the train is still in the dark. Open stretches are read from assets/sf/sections.json
// (OPEN_SECTION_TYPES, read from the film, which the tunnel kit builds from) and from the
// centerline's segments (OPEN_SEGMENT_KINDS, from OpenStreetMap); either one counts.
//
// Models whose lighting is baked into them (tunnel and station kinds, see models.js) take no
// image-based light, so tunnels stay dark even while the train is in daylight.
import * as THREE from 'three';
import { CAR, DAYLIGHT, LOOK, MODELS } from './config.js';
import { dayAt, HELD_UP } from './dayTime.js';
import { DETAIL } from './qualityLevels.js';
import { createSkyMix, horizonRing } from './skyMix.js';
import { loadSkyPhoto } from './skyPhoto.js';
import { headlightCd } from './trainLights.js';
import { dropPixelsOnceSent, uploadSteps } from './textures.js';
import { adapt, adaptStep, mouthsNear, PLACE, placeMouths, tunnelMouths } from './placeLight.js';
import { lookOf, weathered, wiperAt } from './weather.js';
import { createLightning } from './lightning.js';
import { platformEnd } from './track.js';
import { nextFrame } from './nextFrame.js';

// aerial and bridge: the elevated track to West Oakland (the longer route, ui/routes.js).
const OPEN_SECTION_TYPES = new Set(['open_cut', 'at_grade', 'aerial']);
const OPEN_SEGMENT_KINDS = new Set(['cut', 'at_grade', 'bridge']);
const EYE_JUMP_S = 1; // a longer gap than this is a new place, not a drive to it
const EYE_JUMP_M = 100; // so is a move farther than a train goes in that time, as when a picture script stops the clock
const STILL_MOVE_M = 1; // with the clock stopped the eye has no time to get used to the light, so any move is a new place
// An eye on a platform is used to its lamps, and past the platform's end it leaves their light over this far
const PLATFORM_LAMPS_M = 30;
// Rain on the cab's glass (cabRain.js), by eye: it gathers within seconds in the open and dries off over a minute and a
// half in a tunnel; the operator wipes while it is above WIPE_FROM.
const GLASS_WETS_S = 4;
const GLASS_DRIES_S = 90;
const WIPE_FROM = 0.15;
// Open stretches closer together than this are one. The Red Line's two files meet at SFO with 1.9 m
// between them; read as a tunnel, that darkened the track for 400 m. No real tunnel is this short.
const JOINT_M = 5;
// The background is drawn from a cube this many pixels a side. three.js would make one as tall as the photo, 1024,
// which is 48 MB in half floats; the 2048 x 1024 photo has 512 pixels to a quarter turn, so 512 keeps all it holds
// for 12 MB. The photo itself stays on the GPU: the sky mix draws from it at dawn, dusk and night (skyMix.js).
const SKY_CUBE_PX = 512;

/**
 * Open-air stretches as sorted, merged [s0, s1] pairs.
 * @param {{sections?: {type: string, s0: number, s1: number}[]} | null} sections sections.json
 * @param {{segments?: {kind: string, s0: number, s1: number}[]}} centerline centerline.json
 */
export function openStretches(sections, centerline) {
  const spans = [
    ...(sections?.sections ?? []).filter((r) => OPEN_SECTION_TYPES.has(r.type)),
    ...(centerline?.segments ?? []).filter((g) => OPEN_SEGMENT_KINDS.has(g.kind)),
  ]
    .map((r) => [r.s0, r.s1])
    .sort((a, b) => a[0] - b[0]);
  const merged = [];
  for (const [a, b] of spans) {
    const last = merged.at(-1);
    if (last && a <= last[1] + JOINT_M) last[1] = Math.max(last[1], b);
    else merged.push([a, b]);
  }
  return merged;
}

/** Metres from s to the nearest open stretch (0 inside one, Infinity when there are none). */
export function distanceToOpen(stretches, s) {
  let best = Infinity;
  for (const [a, b] of stretches) best = Math.min(best, s < a ? a - s : s > b ? s - b : 0);
  return best;
}

const smoothstep = (edge0, edge1, x) => {
  const t = Math.min(Math.max((x - edge0) / (edge1 - edge0), 0), 1);
  return t * t * (3 - 2 * t);
};

/** 1 in open air, falling smoothly to 0 by rampM inside a tunnel. */
export const daylightAt = (stretches, s, rampM = DAYLIGHT.rampM) => 1 - smoothstep(0, rampM, distanceToOpen(stretches, s));

const SKY_WIDTH = 2048; // both photos are 2k (DAYLIGHT.skies)
const BETWEEN_SKY_STEPS_MS = 50;
const SKIES_AHEAD_S = 900; // the skies of the next quarter of an hour are fetched before they show
const FILM_S = 15 * 3600; // with no clock, the light of config.js

/** A sky with no light in it, one pixel high. */
function blackSky() {
  const texture = new THREE.DataTexture(new Uint16Array(SKY_WIDTH * 4), SKY_WIDTH, 1, THREE.RGBAFormat, THREE.HalfFloatType);
  texture.mapping = THREE.EquirectangularReflectionMapping;
  texture.needsUpdate = true;
  return texture;
}

/** The turn about the vertical, in radians, that puts the photo's sun (at `sunU` across it) over `direction`. */
export const skyTurn = (sunU, [x, , z]) => (sunU - 0.5) * 2 * Math.PI - Math.atan2(z, x);

/** The two photographed skies nearest a height of the sun, and how much of the lower one. @param {{sunAt: number}[]} skies from high to low */
export function skiesAt(skies, up) {
  const below = skies.findIndex(({ sunAt }) => sunAt <= up);
  if (below === 0) return { a: skies[0], b: skies[0], share: 0 };
  if (below < 0) return { a: skies.at(-1), b: skies.at(-1), share: 0 };
  const [a, b] = [skies[below - 1], skies[below]];
  return { a, b, share: (a.sunAt - up) / (a.sunAt - b.sunAt) };
}

/** Every sky that shows between two times of day, in seconds. */
export function skiesBetween(skies, fromS, toS) {
  const wanted = new Set();
  for (let s = fromS; s <= toS; s += 300) {
    const { a, b, share } = skiesAt(skies, dayAt(s).up);
    if (share < 1) wanted.add(a);
    if (share > 0) wanted.add(b);
  }
  return [...wanted];
}

/**
 * @param {THREE.Scene} scene
 * @param {THREE.HemisphereLight} ambient the faint fill light from scene.js
 * @param {object | null} sections sections.json, or null (the test line has no open air)
 * @param {object} centerline centerline.json
 * @param {'north' | 'south'} direction the trip's, which picks the sky (DAYLIGHT.skies)
 * @param {{at(s: number): number[], start: number, length: number} | null} track for the places of the tunnel mouths
 * @param {boolean} [skyLater] the trip starts out of sight of the sky, so wait for loadSky()
 * @param {{renderer: THREE.WebGLRenderer, startS: number, weather?: (s: number) => object} | null} [byClock] draws the sky for the time of day; startS is the
 *   trip's first second of the day; weather gives the weather's look at s along the line (weather.js lookOf), Clear without it
 */
export function createEnvironment(scene, ambient, sections, centerline, direction = 'north', track = null, skyLater = false, byClock = null) {
  const look = DAYLIGHT.skies[direction] ?? DAYLIGHT.skies.north;
  const stretches = openStretches(sections, centerline);
  const mouths = track ? tunnelMouths(stretches, track.start, track.length) : [];
  // every station's platform along the line, also those past the trip, which the run leaves out (game.js withTripStations)
  const platforms = (centerline.stations ?? []).map((station) => [station.s_platform_start, platformEnd(station)]);
  const darkFog = new THREE.Color(LOOK.background);
  const hazeFog = new THREE.Color(DAYLIGHT.hazeColour);
  const darkGround = ambient.groundColor.clone(); // the fill light's ground colour in tunnels, unchanged
  const groundBounce = new THREE.Color().setRGB(...DAYLIGHT.groundBounce); // linear, as config.js gives it
  const clear = lookOf('clear', 0);
  const weatherAt = byClock?.weather ?? (() => clear);
  const overcastSky = new THREE.Color(); // under cloud the sky is the haze's own grey, so the horizon has no seam
  let weather = { now: null, look: null, day: null }; // the day under the weather, worked out again only when either changes
  const lightning = createLightning(); // in a storm
  let wetGlass = 0; // how much rain is on the cab's glass: it gathers in the open, and dries slowly in a tunnel

  // The sun is in the west-southwest, where the afternoon sun sits in the film (it is low in
  // the west by the time it reaches the East Bay).
  // Its shadows are drawn apart from it (sunShadows.js).
  const sun = new THREE.DirectionalLight(DAYLIGHT.sunColour, 0);
  sun.position.set(...DAYLIGHT.sunDirection);
  scene.add(sun);

  let sky = null; // the background: the photographed sky, painted below the horizon
  let skyLight = null; // and the light it gives
  let greyLight = null; // the light under cloud (overcastLight)
  let adapted = null; // the eye: 0 used to the dark, 1 to the day
  let inHall = null; // and 1 used to an underground platform's lamps
  let lastClock = 0;
  let lastS = null;
  let lastMinute = -1;
  let skyAsked = false;
  let shown = null; // the light (dayAt) the sky was last drawn for; null again when a sky arrives
  let headlight = null; // the player's (scene.js), found on the first update
  const tunnelDark = scene.background; // the background where there is no sky (scene.js)
  let ready = Promise.resolve(); // settles once the sky is in place, or could not be loaded
  const mixer = byClock && stretches.length ? createSkyMix(byClock.renderer) : null;
  const route = { name: 'route', url: look.url, sunAt: HELD_UP, sunU: look.sunU, sunUp: look.sunUp, turn: look.turn, painted: true, ring: [0, 0, 0], gain: { background: look.brightness, light: 1 } };
  const skies = [route, ...DAYLIGHT.lowSkies.map((low) => ({ ...low }))];
  const asked = new Set();
  let skyToCome = skyLater; // the trip has no sky yet: it waits for loadSky, or the first one is on its way or did not load
  /** A sky did not load: update() asks for it again the next minute. A black one keeps every shader as it is with a sky. */
  const askAgain = (url, error) => {
    console.error(`A sky (${url}) did not load; it is asked for again in a minute`, error);
    asked.delete(url);
    skyToCome = true;
    scene.environment ??= blackSky();
  };
  /** Fetch the skies that the sun comes near between two times and that are not here yet. */
  const loadSkies = (fromS, toS) => {
    const missing = skiesBetween(skies, fromS, toS).filter(({ url }) => !asked.has(url));
    return Promise.all(missing.map((sky) => {
      asked.add(sky.url);
      if (sky === route) return loadRoutePhoto();
      return loadSkyPhoto(sky.url).then(async ({ photo }) => {
        photo.wrapS = THREE.RepeatWrapping;
        const ring = horizonRing(photo.image);
        dropPixelsOnceSent(photo); // 4 MB of half floats, read only as a texture from here on
        await send(photo);
        Object.assign(sky, { background: photo, light: photo, ring });
        mixer.stale();
        shown = null;
      }).catch((error) => askAgain(sky.url, error));
    }));
  };
  /** The sky for this moment: the trip's own photo by day, or the mix of two (skyMix.js). */
  const showSky = (now) => {
    const mixed = mixer && now.up < HELD_UP;
    if (!mixed) {
      if (!sky) return;
      scene.environment = skyLight;
      scene.background = sky;
      scene.environmentRotation.y = skyTurn(look.sunU, now.direction);
      scene.backgroundRotation.y = scene.environmentRotation.y + (look.turn ?? 0);
      return;
    }
    const { a, b, share } = skiesAt(skies, now.up);
    const pair = a.light && b.light ? { a, b, share } : { a: a.light ? a : b, b: a.light ? a : b, share: 0 };
    if (!pair.a.light) return;
    route.bendTo = THREE.MathUtils.lerp(look.sunUp, Math.max(now.up, 0), 1 - smoothstep(16, HELD_UP, now.up));
    mixer.draw(pair, { up: now.up, bearing: (Math.atan2(now.direction[2], now.direction[0]) * 180) / Math.PI }, now, DAYLIGHT.night);
    scene.environment = mixer.light;
    scene.background = mixer.background;
    scene.environmentRotation.y = scene.backgroundRotation.y = 0;
  };
  // While driving, a frame or more between steps; behind the loading screen a frame, so its bar moves.
  const breathe = () => (skyLater ? new Promise((done) => setTimeout(done, BETWEEN_SKY_STEPS_MS)) : nextFrame());
  /** Put a sky on the GPU a strip at a time, before anything draws from it. */
  const send = async (texture) => {
    for (const step of uploadSteps(byClock.renderer, texture)) {
      step();
      await breathe();
    }
  };
  const loadRoutePhoto = () =>
    loadSkyPhoto(look.url, look.tint)
      .then(async ({ background, light, grey }) => {
        await breathe();
        greyLight = grey;
        dropPixelsOnceSent(greyLight);
        dropPixelsOnceSent(light); // half floats of the 2048 x 1024 sky, 16 MB, read by nothing here once sent
        dropPixelsOnceSent(background); // and the background's, which the sky mix (skyMix.js) reads on the GPU only
        await send(background);
        sky = new THREE.WebGLCubeRenderTarget(SKY_CUBE_PX, { type: THREE.HalfFloatType }).fromEquirectangularTexture(byClock.renderer, background).texture;
        await breathe();
        await send(light);
        route.background = background;
        skyLight = route.light = light;
        mixer?.stale();
        shown = null;
      })
      .catch((error) => askAgain(look.url, error));
  const loadSky = () => {
    if (!stretches.length) return ready;
    const startS = byClock?.startS ?? FILM_S;
    skyAsked = true;
    skyToCome = true; // the loading screen does not wait for ever, and the haze stands in until it comes
    scene.environment ??= blackSky();
    ready = (mixer ? loadSkies(startS, startS) : loadRoutePhoto()).then(() => showSky(dayAt(startS)));
    return ready;
  };
  // Every material's shader depends on there being light from a sky, and on its size. A black one of
  // the same width stands in until the real one comes, so no shader is made twice.
  if (skyLater && stretches.length) scene.environment = blackSky();
  else loadSky();

  return {
    stretches,
    get ready() {
      return ready;
    },
    /** On the frame lightning strikes, its thunder (lightning.js): { near, delayS }. Else null. */
    get thunder() {
      return lightning.thunder;
    },
    /** Fetch the sky now, when skyLater held it back. */
    loadSky,
    /**
     * After a lost graphics context: three.js sends every texture again, but the skies let go of their pixels once
     * sent, so they are fetched again (the browser has them cached) and the mix is drawn again.
     */
    restore() {
      if (!skyAsked) return; // loadSky will fetch them
      asked.clear();
      lastMinute = -1; // update() asks for the skies of this minute
      if (!mixer) loadRoutePhoto();
      mixer?.stale();
      shown = null;
    },
    /**
     * @param {number} s arclength of the track under the camera (cameras.s), so the light is
     *   the camera's: an outside camera still in the open air stays in daylight while the
     *   front of the train is already in the tunnel
     * @param {'cab' | 'outside'} view cameras.view
     * @param {number} [clock] seconds, for the eye to get used to the light; a jump settles it at once
     * @param {boolean} [seated] seen from a seat in the train, where a tunnel is nearly black (LOOK.tunnelWalls)
     * @param {number} [timeOfDayS] seconds since midnight
     * @param {boolean} [overGround] a picture script's camera high above the line (cameras.overGround): open air whatever is below
     * @param {number} [aheadM] how far the camera stands ahead of the train's front (Trackside), if it does
     * @returns {number} the daylight at the camera, 0 in a tunnel to 1 in the open air
     */
    update(s, view, clock = Infinity, seated = false, timeOfDayS = FILM_S, overGround = false, aheadM = 0) {
      const now = dayAt(timeOfDayS);
      if (skyAsked && now !== shown) showSky((shown = now));
      const minute = Math.floor(timeOfDayS / 60);
      if (mixer && skyAsked && minute !== lastMinute) loadSkies(timeOfDayS, timeOfDayS + SKIES_AHEAD_S);
      lastMinute = minute;
      const weatherLook = weatherAt(s);
      if (weather.now !== now || weather.look !== weatherLook) weather = { now, look: weatherLook, day: weathered(now, weatherLook) };
      const { day } = weather;
      const outside = view !== 'cab';
      const toOpen = overGround ? 0 : distanceToOpen(stretches, s);
      const daylight = overGround ? 1 : daylightAt(stretches, s);
      // The sky stays visible while open air is close enough to be in view through a portal;
      // deep in a tunnel it is dark, so nothing beyond the last loaded model shows sky.
      const skyInView = 1 - smoothstep(DAYLIGHT.skyVisibleM * 0.6, DAYLIGHT.skyVisibleM, toOpen);
      if (!scene.background) scene.background = tunnelDark;
      const dt = clock - lastClock;
      const jumped = lastS === null || overGround || Math.abs(s - lastS) > (dt === 0 ? STILL_MOVE_M : EYE_JUMP_M);
      const settle = adapted === null || jumped || !(dt >= 0 && dt < EYE_JUMP_S);
      adapted = settle ? daylight : adaptStep(adapted, daylight, dt);
      // On a platform out of the day the eye is used to its lamps, and fades back to the dark past its ends.
      const onPlatform = (1 - smoothstep(0, PLATFORM_LAMPS_M, distanceToOpen(platforms, s))) * (1 - daylight);
      inHall = settle ? onPlatform : adaptStep(inHall, onPlatform, dt);
      lastClock = clock;
      lastS = s;
      const eye = adapt(adapted, day.sky);
      // A strike lifts the sky's light for a moment: the sky itself, what it lights, and the fill.
      // Under cloud the clear day's sky is not there to be mirrored. The sky mix of dusk and night stays.
      if (skyLight && (scene.environment === skyLight || scene.environment === greyLight)) scene.environment = weatherLook.overcast > 0 ? greyLight : skyLight;
      const flash = 1 + lightning.update(Number.isFinite(clock) ? clock : 0, weatherLook.rain >= 1);
      // The haze's colour stands in as well for a sky that waited (skyLater) or did not load, so open air is never black.
      if (skyToCome && skies.some(({ light }) => light)) skyToCome = false;
      if (skyToCome || (weatherLook.overcast > 0 && scene.background !== tunnelDark)) scene.background = overcastSky.setRGB(...day.haze).multiplyScalar(skyInView * eye.day * flash);
      const ownPhoto = scene.background === sky;
      scene.backgroundIntensity = (ownPhoto ? look.brightness : now.view) * skyInView * eye.day * flash;
      scene.environmentIntensity = skyInView > 0 ? DAYLIGHT.skyLight * day.sky * flash : 0;
      sun.intensity = skyInView > 0 ? DAYLIGHT.sunIntensity * day.sun : 0;
      sun.color.setRGB(...now.warm);
      sun.position.set(...now.direction);
      PLACE.sunToward.set(now.direction);
      PLACE.haze.set(day.haze);
      PLACE.hazeRange[0] = weatherLook.hazeNearM;
      PLACE.hazeRange[1] = weatherLook.hazeFarM;
      const glassTarget = daylight > 0.5 ? weatherLook.rain : 0;
      if (dt >= 0 && dt < EYE_JUMP_S) wetGlass += (glassTarget - wetGlass) * Math.min(1, dt / (glassTarget > wetGlass ? GLASS_WETS_S : GLASS_DRIES_S));
      else wetGlass = glassTarget;
      const clockS = Number.isFinite(clock) ? clock : 0;
      PLACE.weather[0] = weatherLook.wet;
      PLACE.weather[1] = wetGlass;
      PLACE.weather[2] = clockS;
      PLACE.weather[3] = weatherLook.wind;
      const wipe = wetGlass > WIPE_FROM ? wiperAt(clockS, weatherLook) : null; // the operator wipes while there is rain on the glass
      PLACE.wiper[0] = wipe ? wipe.sinceS : 0;
      PLACE.wiper[1] = wipe ? wipe.beforeS : 0;
      PLACE.wiper[2] = weatherLook.rain;
      PLACE.wiper[3] = CAR.wiper.sweepRad;
      const { hour } = PLACE; // written in place, so a frame makes no new array
      hour[0] = day.sky;
      hour[1] = now.lamps;
      hour[2] = day.sun;
      // A lit car seen from the dark is brighter again, but not from a lit platform: there the eye is used to the lamps,
      // as on an underground one, and the riders and seats in an open doorway turned white
      const inTheDark = smoothstep(0, PLATFORM_LAMPS_M, distanceToOpen(platforms, s));
      hour[3] = seated ? 0 : now.lamps * daylight * DAYLIGHT.saloonAtNight * inTheDark;
      PLACE.dayLevels[1] = skyInView * eye.day;
      PLACE.dayLevels[3] = eye.tunnel * (1 + (DAYLIGHT.eye.tunnelFromHall - 1) * inHall);
      PLACE.saloonLook[1] = eye.tunnel;
      const { cab, seat, seatWindows } = LOOK.tunnelWalls;
      PLACE.wallLevels[0] = seated ? seat : outside ? 1 : cab;
      PLACE.wallLevels[1] = seated ? seatWindows : -1;
      if (track) placeMouths(mouthsNear(mouths, s, toOpen > 0), track.at);
      // The outside view gets more fill so the train can be inspected in a tunnel; in daylight the sky lights it.
      ambient.intensity = THREE.MathUtils.lerp(outside ? LOOK.ambientOutside : LOOK.ambient, DAYLIGHT.ambient * day.sky * flash + DAYLIGHT.nightGlow[1] * now.lamps, daylight);
      // From a seat the car's inside keeps most of a tunnel's fill by day: its lamps do not dim when it leaves one.
      // After dark a car at a platform is as bright inside to an eye outside it as from a seat.
      const asFromSeat = THREE.MathUtils.lerp(LOOK.ambientOutside, DAYLIGHT.carFill, daylight) / ambient.intensity;
      PLACE.wallLevels[2] = seated ? asFromSeat : THREE.MathUtils.lerp(1, asFromSeat, now.lamps * daylight * (1 - inTheDark));
      PLACE.saloonLook[0] = DETAIL.saloonLook ? 1 : 0;
      ambient.groundColor.lerpColors(darkGround, groundBounce, daylight);
      scene.fog.color.lerpColors(darkFog, hazeFog.setRGB(...day.haze), daylight);
      scene.fog.near = THREE.MathUtils.lerp(LOOK.fogNearM, weatherLook.hazeNearM, daylight);
      // In a tunnel the fog closes in before the last model piece shown (models.js), so the
      // tunnel fades into the dark instead of ending in a hard edge with the background behind it.
      // The model distance setting can bring that piece in to 250 m; the outside view looks back too, and
      // from far ahead of the train it sees that much farther: the fog hid the train coming.
      const shownM = Math.min(MODELS.showAheadM, view === 'cab' ? Infinity : MODELS.showBehindM);
      const tunnelFar = Math.min(LOOK.fogFarM, shownM + Math.max(aheadM, 0));
      scene.fog.far = THREE.MathUtils.lerp(tunnelFar, weatherLook.hazeFarM, daylight);
      // Headlights fade in daylight (trainLights.js): the player's here, the other trains' there.
      scene.userData.daylight = daylight;
      scene.userData.dayLevel = day.sky; // and how light the day itself is, under its weather
      headlight ??= scene.getObjectByName('headlight') ?? false;
      if (headlight) headlight.intensity = headlightCd(daylight * day.sky);
      return daylight;
    },
  };
}
