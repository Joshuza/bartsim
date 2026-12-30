// The game once a trip is chosen: load that line's assets behind the loading screen, then run
// the loop. main.js shows the main menu first and loads this file, with three.js, behind it.
// Nothing of the 3D world is fetched before Drive: an older computer keeps the menu smooth, and a
// visitor who only looks at the menu downloads none of it.
import * as THREE from 'three';
import { fetchAsset } from './fetchAsset.js';
import { assetUrl } from './assetUrl.js';
import { followImages } from './ui/loading.js';
import { swallowKey } from './ui/input.js';
import { delaySeconds, formatTimeOfDay, joinTimetable, runTimetable } from './ui/timetable.js';
import { createAskTwice } from './ui/askTwice.js';
import { showCaption } from './ui/captions.js';
import { createFpsMeter } from './ui/fpsMeter.js';
import { createProgramKeeper } from './keepPrograms.js';
import { createFramePace, createRenderQuality } from './renderQuality.js';
import { DETAIL, setAutoSceneryScale } from './qualityLevels.js';
import { applyQuality, gradeStrengthFromUrl } from './ui/settings.js';
import { shortName } from './ui/mapGeometry.js';
import { tripDistanceM, withTripStations } from './ui/trip.js';
import { createTouchControls } from './ui/touch.js';
import { guardPhoneTest } from './phoneTest.js';
import { skipsTitle, urlNumber } from './ui/urlNumber.js';
import { KEPT_M, createCameras } from './cameras.js';
import { createCar } from './car.js';
import { createEnvironment, openStretches } from './environment.js';
import { createStationProbes } from './stationProbe.js';
import { trainLight } from './carBatch.js';
import { createSound } from './audio/sound.js';
import { AUDIO, CAR, MODELS, OTHER_TRAINS, setCars, setTrain, SPEED_PROFILE_URL, TRAIN } from './config.js';
import { createHud } from './hud.js';
import { ownStart, ownTrainCars, parseTimeOfDay } from './otherTrainsSchedule.js';
import { hideNotice, showCannotStart, showNotice, showPassingNotice } from './ui/notice.js';
import { useFastRays } from './fastRays.js';
import { liveNotice, liveNow, liveStationFor, liveWithin, lookOf, WEATHER_KINDS, weatherAlong } from './weather.js';
import { createRain } from './rain.js';
import { PLACE } from './placeLight.js';
import { createGrade } from './grade.js';
import { setSaloonReach } from './doors.js';
import { createStartSignals } from './startSignals.js';
import { createLandmarks, leaveRoom, loadLandmarkList } from './landmarks.js';
import { createModels, loadModelIndex } from './models.js';
import { createOtherTrains, prepareOtherTrains } from './otherTrains.js';
import { createTrainLights, ownBeam } from './trainLights.js';
import { unpackPoints } from './packedPoints.js';
import { createPlatformSigns } from './platformSigns.js';
import { nextSameWay } from './platformTracks.js';
import { ownTrainAt } from './platformSignText.js';
import { createPeople } from './people.js';
import { createHallPeople } from './hallPeople.js';
import { hallShade } from './stationShade.js';
import { createRiders } from './riders.js';
import { OPERATIONS, closeDoors, moveHandle, openDoors, setOperation, timeOfDay as clockOfDay } from './operation.js';
import { createRide } from './ride.js';
import { applyEmergency, createRun, finishEndChange, stepRun } from './run.js';
import { createRunClock } from './runClock.js';
import { newVersionOut } from './siteVersion.js';
import { lensOf } from './treeLevels.js';
import { createTunnelEnds } from './tunnelEnds.js';
import { readyOutdoorShaders } from './outdoorShaders.js';
import { createScene, loadGltf, onSharedImages } from './scene.js';
import { unlessStalled } from './steadyFetch.js';
import { createStationDressing } from './stationDressing.js';
import { createStreetLamps } from './streetLamps.js';
import { bringLater, frameTook, keepTrying, nextFrame } from './nextFrame.js';
import { createTraffic } from './traffic.js';
import { createTrack, sectionsAlong, withFilmLimits, withPlatformCodes } from './track.js';
import { inFirstView, openInPicture, opensInView, opensSoon, skyCanWait, skyWanted, tripModels } from './tripStart.js';

const MAX_STEP_S = 0.05; // the sim steps no more than this at a time, so a slow frame takes several steps
const MAX_FRAME_S = 0.25; // the camera ride and menus advance no more than this in one frame
// The run itself keeps to real time through a background tab: it catches up on the whole
// gap, up to ten minutes. After a longer absence the train is simply less far along.
const MAX_CATCH_UP_S = 600;
const HIDDEN_TICK_MS = 1000; // browsers run a hidden tab's timers about once a second, at best
const LET_GO_HIDDEN_S = 600; // a tab hidden this long gives its graphics memory back; ?letGo= sets it, for tests
const MAX_TIME_SCALE = 60;
const LIVE_NOTICE_MS = 6000; // how long the note of the live weather stays up
const GRAPHICS_LOST_WORDS = 'The graphics card was reset. The train waits. If the screen stays black, reload the page.';
const LINE_STUCK_WORDS = 'Some of the line ahead did not load, so the train waits. Check the connection.';
const LINE_MISSING_WORDS = 'Some of the line did not load. Trying again.';
const CATCHING_UP_WORDS = 'Loading the line ahead.'; // a tab shown again after the train went on past what it held
const NEW_VERSION_WORDS = 'A new version of the game is out. Reload the page to get the rest of the line.';

async function loadCenterline(url) {
  const response = await fetchAsset(url);
  if (!response.ok) throw new Error(`${url} answered ${response.status}`);
  return unpackPoints(await response.json());
}

/** The loading screen's name for a model file from models.json. */
const modelLabel = (entry) =>
  entry.kind === 'station' ? `${shortName(entry.name ?? 'a')} station` : ({ tunnel: 'the tunnels', track: 'the track', terrain: 'the hills' }[entry.kind] ?? 'the scenery');

/** Optional JSON: null when the file is not there, does not parse, or does not come. */
async function loadOptionalJson(url) {
  const response = await unlessStalled(fetchAsset(url)).catch(() => null);
  if (!response?.ok || !response.headers.get('content-type')?.includes('json')) return null;
  return response.json().catch((error) => {
    console.error(`${url} is not valid JSON`, error);
    return null;
  });
}

// Frames drawn behind the loading screen before the run shows, so the GPU has seen the first view.
const WARM_UP_FRAMES = 10;
// The street traffic's steps a frame behind the loading screen, about 4 ms: its first 25 s in one frame held the bar.
const TRAFFIC_STEPS_DRIVING = 5; // the same in play, where the cars may come after the first stop: all 250 at once held a frame for 230 ms among 800 cars. A frame uses at most 3
const TRAFFIC_STEPS_LOADING = 25;
// The opening move: the shares of its way at which the view is posed behind the black, for prepare() to compile
// and upload what each pose shows (the train's outside, which the cab view hides, the people, the scenery around).
const OPENING_POSES = [0, 0.15, 0.3, 0.45, 0.6, 0.75, 0.9];
const STEADY_FRAME_MS = 20; // the black lifts after two frames in a row no longer than this
const STEADY_WAIT_MS = 3000; // or after this long, whatever the frames
const MODELS_WAIT_MS = 10000; // the longest the black waits for models still arriving or being made ready
const AFTER_OPENING_POLL_MS = 100;
// The steps after the downloads, as shares of the loading bar, so it keeps moving while they run: on a cold start they
// took about a fifth of the wait on a home connection.
const FIRST_VIEW_SHARE = 0.06;
const OPENING_SHARE = 0.14;

// What people.js and riders.js ask for only once people.glb is in: after Drive these come into the browser's cache at
// once, so the people do not wait for one download after another.
const PEOPLE_AFTER = ['/people/staff.glb', '/people/staff.json', '/people/rider_load.json', '/people/seats.json', '/people/floors.json', '/people/riders.glb', '/people/standing.json'];

const OTHERS_RETRY_MS = 30_000; // the other kind of train did not load: ask again after this long

/** Download a file into the browser's cache, where the loaders find it later. */
const intoCache = (url) => fetch(assetUrl(url)).then((response) => response.arrayBuffer());

/**
 * Load the chosen trip and run it.
 * @param {object} route the trip (ui/tripPicker.js choice)
 * @param {{params: URLSearchParams, menus: object, loading: object, loadingShown: Promise<void>, actions: object, networkMap: object}} page
 *   what main.js set up: loadingShown resolves once the loading screen has finished arriving, and
 *   actions is filled in here with what each key and button does
 */
export async function startGame(route, { params, menus, loading, loadingShown, actions, networkMap }) {
  onSharedImages(followImages(loading, THREE.DefaultLoadingManager).expect); // the models' shared textures, which report no bytes of their own
  // The train's length, chosen on Play, or ?cars=4 for one visit: set before anything of the trip is made.
  const { train, legacyCar } = menus.settings;
  const askedTrain = skipsTitle(params) ? params.get('train') : null;
  const leadCar = askedTrain === 'legacy' || askedTrain === 'legacy_c' ? askedTrain : legacyCar;
  setTrain(train === 'legacy' ? leadCar : train);
  setCars(params.get('cars') ?? menus.settings.cars);
  // The weather chosen on Play, or ?weather=rain for one visit. Live asks the National Weather Service now, while the
  // rest loads; if it cannot be reached, or has not answered in LIVE_WAIT_MS, the trip is Clear, and says so. A report Play
  // asked for and got late is used at once.
  const weatherKind = WEATHER_KINDS.includes(params.get('weather')) ? params.get('weather') : menus.settings.weather;
  const weatherNow = weatherKind === 'live' ? liveWithin(liveNow(liveStationFor(route.trip?.from ?? route.data.stations[0]?.name))) : Promise.resolve({ kind: weatherKind });
  useFastRays();
  const useFixture = params.has('centerline');
  const otherWay = OTHER_TRAINS[route.direction] ?? OTHER_TRAINS.north;
  const ownWay = OTHER_TRAINS[route.direction === 'south' ? 'north' : 'south']; // whose timetable is of the player's direction
  // ?centerline=/fixtures/centerline.json drives the made-up test line when the real one is not built.
  const [data, profile, modelList, landmarkList, filmSections, otherTrack, otherTimetable, ownTimetable] = await Promise.all([
    useFixture ? loadCenterline(params.get('centerline')) : route.data, // the title loaded the line already
    // Film limits belong to the real line, not to the made-up fixture.
    useFixture ? null : loadOptionalJson(SPEED_PROFILE_URL),
    useFixture ? [] : loadModelIndex(),
    useFixture ? [] : loadLandmarkList(),
    useFixture ? null : loadOptionalJson(AUDIO.sectionsUrl),
    // The other track and its timetable (otherTrains.js); without them no other trains run.
    useFixture ? null : loadOptionalJson(otherWay.centerlineUrl).then(unpackPoints),
    useFixture ? null : loadOptionalJson(otherWay.timetableUrl),
    useFixture ? null : loadOptionalJson(ownWay.timetableUrl), // the other lines on the player's track, for its boards
  ]);
  const sections = sectionsAlong(filmSections, data); // on this line's own arclength, whichever way it runs
  // The heavy setup below waits until the loading screen has finished arriving, so its fade never stutters.
  await loadingShown;
  // The run, the HUD and the results see only the trip's stations; the rest of the line is scenery.
  // The film's limits were measured driving the forward way only (a line driven the other way has model_s).
  const limited = withPlatformCodes(withFilmLimits(data, data.model_s ? null : profile)); // before the trip's stations: other trains stop at the rest too
  const track = createTrack(useFixture ? limited : withTripStations(limited, route.span));
  // Speed limits follow the settings (off by default; ?limits=1 turns them on for a visit).
  // As the settings say (semi-automatic unless chosen), or ?mode=manual, semi or auto for one visit (operation.js); T switches at any time.
  // Debug: ?s=9500 starts the train at that arclength, with the next station ahead as its stop.
  const startS = urlNumber(params, 's', track.start, track.length);
  const run = createRun(track, {
    limits: menus.settings.limits,
    operation: OPERATIONS.includes(params.get('mode')) ? params.get('mode') : menus.settings.operation,
    startS,
    // The line and destination the announcements and the cab's display name (ui/routes.js).
    service: { ...AUDIO.service, ...route.service, direction: route.direction ?? AUDIO.service.direction },
  });
  if (startS != null) joinTimetable(run, runTimetable(track), track); // neither early nor late at the start
  // When the train leaves its first station: BART's departure of its line from there nearest the chosen time,
  // or the chosen time itself, as an extra, outside the line's hours or without a timetable.
  // ?time=17:30 chooses for one visit, else the setting.
  let departure = { key: null, s: 0 };
  const departureS = () => {
    const key = params.get('time') ?? menus.settings.serviceTime;
    if (key !== departure.key) {
      const chosen = parseTimeOfDay(key) ?? parseTimeOfDay(OTHER_TRAINS.defaultTime);
      departure = { key, s: ownStart(ownTimetable, track, chosen, run.service.line) };
    }
    return departure.s;
  };

  const canvas = document.getElementById('view');
  const cameras = createCameras(canvas, track, sections, data);
  // How the cab view rides: lean on curves, head pitch, jolts over switches (ride.js).
  const ride = createRide(track, data, sections, { strength: () => menus.settings.cabMotion });
  const { renderer, scene, ambient, prepare, setLoadingScreen, likeFrame, shadowCasters } = createScene(canvas, cameras.camera, cameras.rig);
  // In the scene before any model is: every shader is made for the number of lights, and those made before these came were all made again.
  const otherTrainLights = otherTrack && otherTimetable ? createTrainLights(scene) : undefined;
  const quality = createRenderQuality(); // Render quality, and Auto's adaptive resolution
  const grade = createGrade(renderer, scene, cameras.camera, { strength: gradeStrengthFromUrl(params), antialias: true });
  likeFrame(() => grade.samples);
  applyQuality(menus.drawnWith, { renderer, quality, grade }); // before anything is drawn, so no buffer is made at another level's size
  shadowCasters.push(grade.sunShadow, grade.farShadow); // so prepare() compiles the shadow maps' depth shaders while loading
  await nextFrame(); // the setup takes a frame at a time from here, so the loading bar moves between its steps
  // A graphics card that stops drawing (a driver reset) leaves the world black under a HUD that still works: say what
  // happened and what to do. three.js keeps the context restorable and redraws once it is back.
  // A tab hidden for LET_GO_HIDDEN_S lets the context go on purpose, so a ride left running in another tab gives its
  // graphics memory back; shown again, it takes it back as after a reset, while the train, its sound and the clock go on.
  let letGo = null; // null, 'asked' once the tab let the context go, 'lost' once the browser has said it is gone
  canvas.addEventListener('webglcontextlost', () => letGo || showNotice(GRAPHICS_LOST_WORDS));
  canvas.addEventListener('webglcontextrestored', () => document.getElementById('notice').textContent === GRAPHICS_LOST_WORDS && hideNotice());
  // Deep in a tunnel at the start: what stands in the open air loads once the train is under way.
  const startsInside = !opensInView(openStretches(sections, data), run.train.s);
  const liveGot = await weatherNow; // on Live: the report, null when unreachable, or LIVE_LATE when it did not come in time
  const weather = liveGot?.kind ? liveGot : { kind: 'clear', text: '' };
  const weatherAt = weatherAlong(weather.kind, [...data.stations].sort((a, b) => a.s_center - b.s_center)); // the whole line's stations, for the scenery past the trip
  const environment = createEnvironment(scene, ambient, sections, data, route.direction, track, startsInside, {
    renderer,
    startS: departureS(),
    weather: weatherAt,
  });
  const rain = createRain(scene); // falling rain, in the open air only
  // A trip that starts underground fetches the sky behind the loading screen as well: put off until after the opening
  // move, its decoding and the traffic's setting out held the first frames the player drives up to 67 ms (cold start).
  // Where no daylight comes near before the first stop, they wait for that instead: sky work is done in a worker.
  const skyLater = startsInside && skyCanWait(environment.stretches, track, run.train.s);
  let wantSky = null; // called once, when a sky that waited is wanted
  const skyWantedNow = skyLater ? new Promise((resolve) => (wantSky = resolve)) : null;
  skyWantedNow?.then(() => environment.loadSky());
  if (startsInside && !skyLater) environment.loadSky();
  // Something small the first view shows: the loading screen waits for it, unless the line has gone silent.
  const behindTheBar = (label, bringing) => bringing.finally(loading.task(label, { optional: true }).done);
  behindTheBar('the colours', grade.loaded);
  const skyTask = loading.task('the sky', { optional: true }); // its light changes every material, so it must be in before the first view is prepared
  environment.ready.then(() => skyTask.done());
  const addStationProbe = createStationProbes(renderer, scene);
  // The red LED platform signs, listing the trains due at each platform (platformSigns.js).
  const signTable = runTimetable(track);
  const platformSigns = createPlatformSigns(track, run, () => otherTrains, signTable, () => (menus.settings.otherTrains ? ownTimetable : null), departureS);
  // The next train of another line due on the player's own platform, which the platform voice gives as its boards do:
  // none that would come in close behind the player's own train.
  const nextOwnTrack = (stationName) => {
    if (!menus.settings.otherTrains || !ownTimetable || run.timeOfDayS == null) return null;
    const station = track.stations.findIndex((st) => st.name === stationName);
    const own = ownTrainAt(run, signTable, delaySeconds(run, signTable, track), station);
    return nextSameWay(ownTimetable, stationName, run.timeOfDayS, run.service?.line, own);
  };
  const lightTrains = trainLight(renderer, scene, track);
  await nextFrame();
  // The HUD's buttons call the same actions as the keys (filled in below).
  const hud = createHud(track, { route, actions, driving: menus.driving });
  // The system map shows the train where it is: track.at gives metres east and minus north.
  networkMap.follow(() => {
    const [x, , z] = track.at(run.train.s);
    const [x2, , z2] = track.at(run.train.s + 10);
    return { x, y: -z, angle: Math.atan2(z - z2, x2 - x) };
  }, route.id);
  const hudElement = document.getElementById('hud');
  const soundTask = loading.task('the sounds', { optional: true });
  const sound = createSound(track, data, sections, (loaded, total) => soundTask.progress(loaded, total), run.service, run.train.s);
  sound.setWeather(lookOf(weather.kind, 0)); // the rain and thunder: only Rain and Storm have them, the same all along the line
  loadOptionalJson('/people/ridership.json').then((ridership) => sound.setRidership(ridership)); // how loud each platform's crowd is
  await nextFrame();
  let wiperWas = Infinity; // where the wiper's cycle was in the last frame
  hudElement.hidden = false;

  const startedAt = run.train.s;
  const runClock = createRunClock(performance.now(), MAX_CATCH_UP_S);
  let loadingDone = false;
  // Behind the loading screen the scene is drawn only once the first view is prepared. Drawn while the models arrived,
  // a station whose shaders were still compiling held the loading screen's frames for up to a second: its first draw
  // waited for them, and uploaded its pictures besides.
  let drawing = false;
  // Models further on and the far world are fetched only once the loading screen is down and the opening move is over:
  // until then only the first view's, so nothing new comes up during the move.
  const firstViewOnly = () => !loadingDone || cameras.opening !== null;
  const startSignals = createStartSignals(); // the signal past Daly City's platform
  const makeRoom = leaveRoom(landmarkList); // no plain building where a landmark stands
  const models = createModels(
    scene,
    // Only the models the trip passes are fetched (the Transbay Tube stays unloaded on a trip that
    // ends at Embarcadero), and none made for another line only (an index entry's "route").
    useFixture ? [] : tripModels(modelList, track, route.id, startS),
    (entry, error) => console.error(`${entry.url} did not load`, error), // tellMissing says so where it shows
    // Models further on (up to MODELS.loadAheadM) load behind the first view instead of holding it up.
    (entry) => (!loadingDone && inFirstView(entry, track, startedAt) ? loading.task(modelLabel(entry)) : null),
    async (root, onProgress, sliceMs) => {
      startSignals.adopt(root);
      const captureProbe = addStationProbe(root); // a station's reflections, captured once it is ready (stationProbe.js)
      lightTrains.addStation(root); // and the light the trains in it take (carBatch.js trainLight)
      await prepare(root, onProgress);
      await captureProbe?.(sliceMs);
    },
    (url, onProgress, sliceMs, isWanted) => loadGltf(url, onProgress, isWanted).then((root) => makeRoom(root, sliceMs)),
    platformSigns.adopt, // before prepare, so the model compiles with the sign material on
  );
  const landmarks = createLandmarks(scene, landmarkList, loadGltf, prepare);
  cameras.keepOver(models.ground);
  // The notice while a piece of the line in view did not load; the retry that brings it takes it down.
  let missingTold = false;
  const tellMissing = () => {
    if (models.missing === missingTold) return;
    missingTold = models.missing;
    if (!missingTold) return hideNotice();
    showNotice(LINE_MISSING_WORDS);
    newVersionOut().then((isOut) => isOut && missingTold && showNotice(NEW_VERSION_WORDS));
  };
  // The run stands still from the loss of the picture until the scenery is back, and its sound with it.
  canvas.addEventListener('webglcontextlost', () => {
    if (letGo) {
      letGo = 'lost';
      // shown again before the browser had said so: restore once this event is over, as WebGL refuses it from inside
      if (!document.hidden) setTimeout(() => letGo === 'lost' && !document.hidden && renderer.forceContextRestore());
      models.letGo();
      return;
    }
    runClock.hold();
    if (loadingDone) sound.hold('picture');
    models.letGo();
  });
  canvas.addEventListener('webglcontextrestored', () => {
    // The scenery comes back nearest first, its pictures going up whole as behind the loading screen.
    const chosen = letGo !== null;
    letGo = null;
    showNotice(chosen ? CATCHING_UP_WORDS : 'The graphics card was reset. Loading the scenery again.');
    missingTold = false;
    setLoadingScreen(true);
    if (!loadingDone) runClock.release(performance.now()); // the loading screen waits for the first view itself, and the drive then begins as on any start
    models.fetchAgain(() => {
      setLoadingScreen(!loadingDone); // a context lost behind the loading screen leaves it as it was
      runClock.release(performance.now());
      sound.release('picture');
      if (!models.missing) hideNotice();
      photographTrain(); // the cab's and the saloon's pictures went with the context too
    }, () => {
      // Line under or ahead of the train is not there: the ride waits for it, one that began meanwhile too.
      runClock.hold();
      if (loadingDone) sound.hold('picture');
      showNotice(LINE_STUCK_WORDS, () => {
        showNotice(LINE_MISSING_WORDS);
        models.tryNow();
      });
      newVersionOut().then((isOut) => isOut && missingTold && showNotice(NEW_VERSION_WORDS));
    });
    environment.restore(); // the skies and the lamps' light, whose pixels are not kept; car numbers redraw as they go up
    streetLamps?.stale();
  });
  // The models are placed by the forward line's arclength (track.js modelS), whichever way the line runs.
  // From the cab or a seat the camera is in the train, so in a tunnel it sees the open air only through a mouth in the
  // picture (tripStart.js openInPicture). The outside view can rise above the ground, so it goes by distance alone.
  const picture = new THREE.Frustum();
  const viewProjection = new THREE.Matrix4();
  const mouthSphere = new THREE.Sphere();
  const seen = (x, y, z, radius) => picture.intersectsSphere(mouthSphere.set(mouthSphere.center.set(x, y, z), radius));
  const openSeen = () => {
    if (cameras.view !== 'cab' && cameras.view !== 'passenger') return true;
    const { camera } = cameras;
    camera.updateWorldMatrix(true, false); // the cab camera rides on the train's rig, which moved this frame
    picture.setFromProjectionMatrix(viewProjection.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse), camera.coordinateSystem, camera.reversedDepth);
    return openInPicture(environment.stretches, cameras.s, track.at, seen);
  };
  const tunnelEnds = createTunnelEnds(track, environment.stretches, data.stations, (s, dir) => models.tunnelPast(track.modelS(s), dir * track.modelDir)); // no sky through the end of what is drawn
  scene.add(tunnelEnds.group);
  const updateModels = (firstView) => {
    const mirrored = track.mirror(run.train.s, MODELS.legInViewM);
    const openNear = opensInView(environment.stretches, firstView ? run.train.s : cameras.s); // the cameras have no place before their first frame
    const openInView = openNear && (firstView || openSeen());
    grade.sunInView = openInView; // the sun's shadow maps are drawn only while sunlit ground can be in the picture
    const openSoon = firstView ? openInView : openNear || opensSoon(environment.stretches, run.train.s);
    models.update(track.modelS(run.train.s), mirrored == null ? null : track.modelS(mirrored), track.modelDir, firstView, openInView, openSoon, cameras.keptM - KEPT_M, firstView ? undefined : track.modelS(cameras.s));
    tunnelEnds.update(run.train.s, cameras.s, MODELS.showAheadM, cameras.keptM - KEPT_M + MODELS.showBehindM, openInView);
    models.thinTrees(cameras.camera.position, lensOf(cameras.camera.fov));
    models.showStandIns(cameras.camera.position.y - track.at(run.train.s)[1]);
    landmarks.update(cameras.camera.position, openInView, openSoon);
    tellMissing();
    return openInView;
  };
  // Ask now for what the cab sees at the start, so the loading screen waits for that; the frames
  // fetch the rest ahead once it is up (models further off would only share its bandwidth).
  updateModels(true);

  let car = null;
  let carView = null; // the view car.setMode last showed
  let otherTrains = null;
  const carTask = loading.task('the train');
  // The other trains' legs are driven a few a frame while the train downloads, not all in one frame after it.
  const othersAhead = otherTrack && otherTimetable ? prepareOtherTrains(track, otherTrack, otherTimetable, data.points) : null;
  const trainReady = createCar(scene, cameras.rig, track, carTask.progress, run.service, run.train.s);
  trainReady
    .then(async (loaded) => {
      car = loaded;
      grade.setTrainBodies(car.bodies); // the shadow under the train (ambientOcclusion.js)
      if (othersAhead) {
        const ahead = await othersAhead;
        debug.otherTrains = otherTrains = createOtherTrains(scene, car.templatesOf, track, otherTrack, otherTimetable, {
          enabled: () => menus.settings.otherTrains,
          startS: departureS,
        }, data.points, ahead, otherTrainLights);
      }
      carTask.done();
    })
    .catch((error) => carTask.fail(new Error(`The train model did not load (${CAR.url}): ${error.message}`)));

  const debug = { run, track, cameras, holdCamera: (eye, aim, fov) => cameras.hold(eye, aim, fov), letGoCamera: () => cameras.letGo(), ride, models, landmarks, scene, renderer, grade, sound, platformSigns, timeScale: urlNumber(params, 'speed', 1, MAX_TIME_SCALE) ?? 1 };
  // Passengers on the platforms (people.js); the sim runs without them if their model is missing.
  let people = null;
  let hallPeople = null;
  if (!useFixture) scene.add(hallShade()); // the sun stays out of SFO's hall
  if (!useFixture) {
    const peopleTask = loading.task('the people', { optional: true });
    for (const url of PEOPLE_AFTER) intoCache(url).catch(() => {}); // a file that fails is told by the loader that asks for it again
    let shownTime = { s: null, text: '' }; // riders ask each frame: written out again only when the departure changes
    const timeOfDay = () => {
      const s = departureS();
      if (s !== shownTime.s) shownTime = { s, text: formatTimeOfDay(s, 'metric') };
      return shownTime.text;
    };
    const peopleSettings = { enabled: () => menus.settings.people, timeOfDay, otherTrack }; // "17:31"
    // Where the run is, for the riders in the cars (riders.js reads it every frame, so one object is filled again)
    const legNow = { at: 0, doors: 'closed', moving: false, clockS: 0 };
    const leg = () => {
      legNow.at = Math.max(0, run.target - 1);
      legNow.doors = run.doors;
      legNow.moving = Math.abs(run.train.v) > 0.1;
      legNow.clockS = run.clock;
      return legNow;
    };
    const bringRiders = () => bringLater(async () => {
      debug.riders = await createRiders(scene, (await trainReady).saloons, people, { ...peopleSettings, enabled: () => menus.settings.people && params.get('riders') !== '0', trip: () => ({ stations: track.stations.map((st) => st.name), way: track.modelDir < 0 ? 'south' : 'north' }), leg, carOf: (saloon) => car?.carOf(saloon), bartCars: () => ownTimetable && ownTrainCars(ownTimetable, track, departureS(), run.service.line) }, prepare); // and in the trains; ?riders=0 leaves those out
    }, (error) => console.error('The riders did not load (assets/people/riders.glb, or the train they sit in)', error));
    bringLater(async () => {
      people = await createPeople(scene, track, peopleSettings, prepare, ({ loaded, total }) => peopleTask.progress(loaded, total));
      sound.setPeople((debug.people = people));
      const riders = bringRiders();
      debug.hallPeople = hallPeople = createHallPeople(scene, people.sitter, peopleSettings.enabled); // past SFO's platforms
      await riders;
    }, (error) => console.error('The people did not load (assets/people/people.glb)', error)).finally(() => peopleTask.done());
  }
  // Cars on the freeways, streets and car parks beside the line (traffic.js); ?traffic=0 leaves them out.
  let traffic = null;
  const loadTraffic = () => {
    if (useFixture || params.get('traffic') === '0') return null;
    const bringing = bringLater(async () => {
      debug.traffic = traffic = await createTraffic(scene, prepare, skyWantedNow);
    }, (error) => console.error('The road traffic did not load (assets/sf/road_vehicles.glb)', error));
    return skyWantedNow ? bringing : behindTheBar('the road traffic', bringing); // begun underground, the cars come only when the open air is near
  };
  let streetLamps = null;
  const loadLamps = () => createStreetLamps(renderer, scene, prepare, (bringing) => behindTheBar('the street lamps', bringing)).then((loaded) => (streetLamps = loaded)).catch((error) => console.error('The street lamps did not load', error));
  let stationDressing = null; // the stations' small things, and the wear on their floors and walls; ?dressing=0 leaves them out
  const ownTrain = { frontPosition: [0, 0, 0], rearPosition: [0, 0, 0], speedMps: 0 }; // for the pigeons, which flutter off as it passes
  if (!useFixture && params.get('dressing') !== '0') behindTheBar('the station details', bringLater(async () => { debug.dressing = stationDressing = await createStationDressing(scene, prepare); }, (error) => console.error('The small things in the stations did not load', error)));
  loadTraffic();
  loadLamps();
  // What each control does (the keys and buttons for each are in ui/input.js).
  Object.assign(actions, {
    // Moving the handle under way takes the throttle, from the notch automatic train operation was on (operation.js).
    powerUp: (walking) => moveHandle(run, 1, walking),
    brakeUp: (walking) => moveHandle(run, -1, walking),
    horn: (down) => {
      sound.horn(down);
      run.hornHeld = down; // its button on the desk goes down (cabControls.js)
      hud.used('horn');
    },
    airHorn: (down) => {
      sound.airHorn(down);
      run.airHornHeld = down;
    },
    toggleMode: () => setOperation(run, OPERATIONS[(OPERATIONS.indexOf(run.operation) + 1) % OPERATIONS.length]),
    openDoors: () => openDoors(run),
    closeDoors: () => closeDoors(run),
    setOperation: (operation) => setOperation(run, operation), // the HUD's switch
    emergency: () => applyEmergency(run),
    look: cameras.push,
    recentre: () => cameras.recentre(),
    zoomView: cameras.zoom,
    nextView: () => cameras.next(),
    chooseView: (name) => cameras.choose(name), // the View dropdown
    previousView: () => cameras.next(-1),
    nextSpot: () => cameras.nextSpot(),
    toggleHud: () => menus.cycle('hudLevel'),
    toggleLineMap: () => (run.message = menus.toggle('showLineMap') ? 'Line map on.' : 'Line map off. B turns it on.'), // it went unseen
    toggleLegend: () => menus.legend(),
    toggleFps: () => menus.toggle('showFps'),
    toggleGrade: () => (run.message = menus.toggle('grade') ? 'Film color grade on.' : 'Film color grade off (true color).'),
    toggleMute: () => (run.message = menus.toggle('muted') ? 'Sound muted.' : 'Sound on.'),
    credits: () => menus.credits(),
    restart: createAskTwice(document.getElementById('ask-restart'), () => menus.restart()),
  });
  // Any key skips the glide between the cabs while changing ends, and does nothing else.
  // Listening in the capture phase, this hears the key before ui/input.js does.
  window.addEventListener(
    'keydown',
    (event) => {
      if (event.repeat || event.metaKey || event.ctrlKey || event.altKey || !menus.driving()) return; // a key held since before is no new press
      if (finishEndChange(run)) swallowKey(event);
    },
    true,
  );

  // The on-screen lever for phones and tablets (ui/touch.js).
  createTouchControls({ actions, menus, run, cameras, canvas });
  guardPhoneTest({ canvas, actions, menus }); // the test version for phones: does nothing elsewhere (phoneTest.js)

  // The loading screen waits for the models near the start, the train and the sounds.
  // A sound that fails to load settles too: the run never waits on it.
  const soundSettled = () => sound.settled;
  // The steps after the downloads are on the bar from the start, so it never goes back to count them (ui/loading.js).
  const firstViewStep = loading.task('the first view', { share: FIRST_VIEW_SHARE });
  const openingStep = menus.playsOpening() ? loading.task('the opening move', { share: OPENING_SHARE }) : null;
  setTimeout(loading.open); // every part has a task now, and its size a moment later
  /**
   * Behind the loading screen, before the opening move plays: pose the view along its way, let the frames show
   * what each pose sees, and compile and upload all of it at the loading screen's pace, the bar counting the poses; then
   * wait for the frames to settle.
   */
  async function warmOpening() {
    if (cameras.opening === null) return openingStep?.done(); // no room for the move here
    const nextFrame = () => new Promise(requestAnimationFrame);
    setLoadingScreen(true);
    // Models asked for while loading but not needed for its first view are still on their way, or still going up to
    // the graphics card; behind the black they finish at the loading screen's pace instead of showing up in the move.
    const modelsBy = performance.now() + MODELS_WAIT_MS;
    while (models.busy && performance.now() < modelsBy) await nextFrame();
    for (const [i, p] of OPENING_POSES.entries()) {
      openingStep?.progress(i, OPENING_POSES.length + 1);
      cameras.previewOpening(p);
      await nextFrame(); // the frame shows the train's outside, the people and the scenery this pose sees
      await nextFrame();
      scene.userData.prepared = false; // models prepared before are still skipped (scene.js prepare)
      await prepare(scene).catch((error) => console.error('The opening move could not be prepared', error));
    }
    cameras.previewOpening(null);
    await nextFrame();
    setLoadingScreen(false);
    const until = performance.now() + STEADY_WAIT_MS;
    let last = performance.now();
    let steady = 0;
    while (steady < 2 && performance.now() < until) {
      await nextFrame();
      const now = performance.now();
      steady = now - last <= STEADY_FRAME_MS ? steady + 1 : 0;
      last = now;
    }
    openingStep?.done();
  }

  /** Photograph the cab and the saloon for their windows to mirror, once the scenery is in: at loading and after a lost graphics context. */
  function photographTrain() {
    try {
      car?.mirrorCab(renderer);
    } catch (error) {
      console.error('The cab could not be photographed for its windows to mirror', error); // they stay clear
    }
    try {
      car?.mirrorSaloon(renderer, grade.samples);
    } catch (error) {
      console.error('The saloon could not be photographed for its windows to mirror', error); // seen from a seat they stay clear
    }
  }

  loading.idle().then(async () => {
    // Last, behind the loading screen: compile and upload what is left (the train, the
    // people, the sky), then draw the first view a few times, so the first seconds of
    // the run have no first-time work in them.
    if (!car) throw new Error('The train did not load.'); // no cab to drive from
    // The graphics context went while the trip loaded: all in view is on its way back. With the first file in, the ride began in a bare world.
    const sceneryBack = async () => { while (models.restoring) await new Promise(requestAnimationFrame); };
    await sceneryBack();
    if (!useFixture && !models.loaded) throw new Error('The line did not load.'); // nothing to drive through
    const lastStep = firstViewStep;
    await unlessStalled(landmarks.settled());
    if (startsInside) await readyOutdoorShaders(renderer, scene, prepare, grade.samples).catch((error) => console.error('The open air could not be prepared ahead', error));
    await prepare(scene, (done, total) => lastStep.progress(done, total)).catch((error) => console.error('The first view could not be prepared', error));
    await sceneryBack(); // it can go during these steps too
    drawing = true;
    for (let i = 0; i < WARM_UP_FRAMES; i++) await new Promise(requestAnimationFrame);
    photographTrain();
    await new Promise(requestAnimationFrame);
    lastStep.done();
    loading.close();
    setLoadingScreen(false);
    loadingDone = true;
    // The rest streams in behind the first view, the first thing needed first (audio/engine.js). Only the
    // announcements start now: the rest waits for the opening move to end, so none of its work lands in the move.
    sound.loadAnnouncements();
    const loadRest = () => {
      if (!menus.driving() || cameras.opening !== null) return setTimeout(loadRest, AFTER_OPENING_POLL_MS);
      if (weatherKind === 'live') { // what Live found, once the HUD is up: shown while loading or in the move, it was never seen
        showPassingNotice(liveNotice(liveGot), LIVE_NOTICE_MS);
      }
      sound.loadLater();
      // With the legacy train some of the trains beside it are the other kind, whose files come only now.
      // Switched on later, they come then, and files that did not come are asked for again.
      const readyOthers = keepTrying(async () => {
        try {
          await car.loadOtherKinds(prepare);
        } finally {
          await otherTrains?.makeReady(prepare); // the kind that did come, should the next one fail
        }
      }, () => menus.settings.otherTrains, OTHERS_RETRY_MS, (error) => console.error('The other trains could not be made ahead', error));
      readyOthers();
      menus.onChange(readyOthers);
      return undefined;
    };
    loadRest();
    // For the browser checks in scripts/ and for poking at things in the console.
    // timeScale runs the clock faster (also ?speed=8), and 0 holds it. For checking a full run, not for play.
    window.bartsim = debug;
    const ride = { name: route.name ?? '', distanceM: tripDistanceM(track.stations) };
    return menus.begin({ run, cameras, renderer, grade, sound, quality, warmOpening }, ride, hud.begin);
  }).catch((error) => {
    renderer.setAnimationLoop(null); // nothing to draw behind the message, which would keep the GPU busy
    showCannotStart(error);
  });

  const captionBox = document.getElementById('caption');
  const fpsMeter = createFpsMeter(document.getElementById('fps'), renderer);
  const keepPrograms = createProgramKeeper(() => renderer.info.programs); // none is freed and built again further on
  const timer = new THREE.Timer();

  // The run's own clock, against real time. A hidden tab gets no frames, so the run steps
  // through all the time since it last stepped, in steps of at most MAX_STEP_S, whether that is
  // one frame or a minute away. It only advances while driving: not on the loading screen, the
  // first-run hints or the pause menu. Returns the seconds the run advanced.
  // A frame passes the time the display gives it, not the moment its code got to run: that moment
  // wanders by a millisecond or more, and the train then moved unevenly from frame to frame.
  const advanceRun = (nowMs) => {
    const elapsedS = runClock.advance(nowMs, menus.drivingSince);
    if (!elapsedS) return 0;
    const scale = Math.min(Math.max(Math.round(debug.timeScale), 0), MAX_TIME_SCALE);
    if (scale === 0) return 0; // timeScale 0 holds the run still, for a check's picture
    const substeps = Math.max(1, Math.ceil(elapsedS / MAX_STEP_S));
    const steps = substeps * scale;
    for (let i = 0; i < steps; i++) stepRun(run, track, elapsedS / substeps);
    return elapsedS;
  };

  // While the tab is hidden the run and its sound go on, so the noise follows the train and the train is where it should
  // be when the player comes back. Once the drive is under way it asks for no more scenery than it holds, so a ride
  // left running in another tab does not keep loading the line into a Mac short of memory.
  let hiddenFromS = null; // where the train was when the hidden tab stopped asking for scenery
  let hiddenSinceMs = null;
  const letGoMs = (urlNumber(params, 'letGo', 1, LET_GO_HIDDEN_S) ?? LET_GO_HIDDEN_S) * 1000;
  setInterval(() => {
    if (!document.hidden) return;
    hiddenSinceMs ??= performance.now();
    if (loadingDone && !letGo && !renderer.getContext().isContextLost() && performance.now() - hiddenSinceMs > letGoMs) {
      letGo = 'asked';
      renderer.forceContextLoss();
    }
    advanceRun(performance.now());
    cameras.update(run.train.s, ride, run.endChange);
    if (loadingDone) hiddenFromS ??= run.train.s;
    else updateModels(firstViewOnly());
    run.timeOfDayS = clockOfDay(run, departureS());
    otherTrains?.follow(run); // else one that was passing sounds on beside the player until the tab is shown again
    sound.update(run, cameras, otherTrains?.nearby, otherTrains?.nextArrival, nextOwnTrack);
  }, HIDDEN_TICK_MS);
  // Shown again, it catches up nearest first. Past what it had fetched ahead the view would be bare, so the notice
  // says so and the next files may then take most of each frame; the train, its sound and the clock go on.
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) return;
    hiddenSinceMs = null;
    if (letGo) {
      hiddenFromS = null; // all of it comes back, nearest first, once the context is (webglcontextrestored)
      if (letGo === 'lost') renderer.forceContextRestore();
      return;
    }
    if (hiddenFromS === null) return;
    const bare = Math.abs(run.train.s - hiddenFromS) > MODELS.loadAheadM - MODELS.showAheadM;
    hiddenFromS = null;
    const done = () => {
      setLoadingScreen(false);
      if (!models.missing) hideNotice();
    };
    if (!models.catchUp(bare ? done : undefined)) return;
    if (!bare) return;
    setLoadingScreen(true);
    showNotice(CATCHING_UP_WORDS);
  });

  const frameDue = createFramePace();
  renderer.setAnimationLoop((now) => {
    // Loading uses every refresh; a menu over the drive needs only a few frames a second.
    const covered = menus.state === 'paused' || menus.state === 'results';
    if (!frameDue(now, !loadingDone ? 'screen' : covered ? 'covered' : menus.settings.frameRate)) return;
    timer.update(now);
    // The sim keeps to real time on a slow frame by taking several steps (advanceRun). Clamping
    // the frame to one step instead made the train run slow motion below 20 frames a second.
    const frameS = Math.min(timer.getDelta(), MAX_FRAME_S);
    if (soundSettled()) soundTask.done();
    if (loadingDone) frameTook(timer.getDelta() * 1000);
    menus.frame(frameS);
    if (menus.driving()) {
      const canTrimScenery = opensInView(environment.stretches, cameras.s);
      const ratio = quality.frame(timer.getDelta() * 1000, canTrimScenery);
      if (menus.settings.renderQuality === 'auto') setAutoSceneryScale(quality.sceneryScale);
      if (ratio !== null) {
        grade.pixelRatio = ratio;
        grade.setEffectsLevel(quality.effects);
      }
      // Every frame, as a level chosen in the menu changes nothing above: ui/settings.js must load without three.js.
      setSaloonReach(quality.effects);
      DETAIL.mirrorScale = quality.mirrorScale; // Auto gives the mirrors up first, and draws them as sharp as its picture
    }
    const advancedS = advanceRun(now);
    ride.step(run.train, advancedS ? frameS : 0);
    cameras.update(run.train.s, ride, run.endChange);
    // The time of day the HUD, the cab screens and the road traffic show; the other trains run to the same sum (otherTrains.js).
    run.timeOfDayS = clockOfDay(run, departureS());
    // The cab interior alone in the cab view, the whole train outside and on the glide between cabs.
    if (car && carView !== cameras.view) {
      car.setMode((carView = cameras.view));
      grade.inCab = carView === 'cab';
    }
    grade.ridesTrain = cameras.ridesTrain;
    car?.update(run.train.s, run, cameras.camera.position);
    if (car) cameras.settle(car.saloons);
    otherTrains?.update(run, cameras.camera.position, cameras.camera);
    ownBeam(cameras.rig, track, run.train.s);
    platformSigns.update(performance.now() / 1000, cameras.camera.position);
    people?.update(run, otherTrains?.nearby, cameras.camera, cameras.clearM);
    hallPeople?.update(cameras.camera, run.waitedS + run.clock);
    const openInView = updateModels(firstViewOnly());
    if (wantSky && loadingDone && (cameras.overGround || skyWanted(environment.stretches, run.train, startedAt, cameras.s))) {
      wantSky();
      wantSky = null;
    }
    const daylight = environment.update(cameras.s, cameras.view, run.waitedS + run.clock, cameras.seated, run.timeOfDayS, cameras.overGround, cameras.s - run.train.s);
    rain.update(weatherAt(cameras.s), daylight, run.waitedS + run.clock, PLACE.haze, PLACE.dayLevels[1], cameras.camera, cameras.rig, cameras.view === 'cab' ? car?.bodies[0] : null);
    if (PLACE.wiper[1] && PLACE.wiper[0] < wiperWas && cameras.view === 'cab') sound.wipe(); // a new cycle: the wiper sets off
    wiperWas = PLACE.wiper[0];
    if (environment.thunder) sound.thunder(environment.thunder); // a strike of lightning
    grade.daylight = daylight;
    grade.halo = weatherAt(cameras.s).halo * daylight; // lamps glow wider in fog and rain, not in a tunnel
    // Roads and lamps beyond a portal show with the sky and the models, 600 m inside; daylight comes only 25 m in.
    const streetsInView = daylight > 0 || openInView ? 1 : 0;
    traffic?.update(run.timeOfDayS, cameras.camera, models.roadsThere ? streetsInView : 0, loadingDone ? TRAFFIC_STEPS_DRIVING : TRAFFIC_STEPS_LOADING);
    streetLamps?.update(cameras.camera, streetsInView, opensSoon(environment.stretches, run.train.s)); // loaded and compiled before the portal
    track.at(run.train.s, ownTrain.frontPosition);
    startSignals.update(run, ownTrain.frontPosition);
    if (stationDressing) {
      track.at(run.train.s - TRAIN.lengthM, ownTrain.rearPosition);
      ownTrain.speedMps = run.train.v;
      stationDressing.update(cameras.camera, advancedS ? frameS : 0, ownTrain, otherTrains?.nearby, people);
    }
    lightTrains.update(cameras.camera.position, daylight);
    hud.update(run, cameras, menus.settings, otherTrains, people?.boarding);
    sound.update(run, cameras, otherTrains?.nearby, otherTrains?.nextArrival, nextOwnTrack);
    showCaption(captionBox, menus.settings.captions ? sound.caption : '', cameras.view);
    if (drawing) {
      car?.mirrorWindows(renderer, cameras.camera);
      grade.render();
      car?.seeThroughRain(renderer, grade.picture);
    }
    fpsMeter(menus.settings.showFps, covered);
    keepPrograms();
  });
}
