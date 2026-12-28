// What scripts/reel.mjs and station-pictures.mjs run inside the page: a clock turned by hand, the shot's camera, how
// far the game sees, waits until every model has come and the scenery holds still, a check of what newly appears in
// a shot, and the other trains moved so one passes on cue. All are plain functions sent to the browser, so they use
// nothing from this file's outside.

/**
 * Put before the page's own code. From holdClock() on, time stands still until step(ms): then
 * performance.now() moves on by exactly that much and one frame is drawn. So every frame filmed is
 * the same length apart however long the Mac takes over it.
 */
export function handClock() {
  const real = { now: performance.now.bind(performance), frame: window.requestAnimationFrame.bind(window) };
  let held = null;
  let waiting = [];
  performance.now = () => held ?? real.now();
  window.requestAnimationFrame = (draw) => (held === null ? real.frame(draw) : waiting.push(draw));
  window.reel = {
    holdClock: () => (held = real.now()),
    step(ms) {
      held += ms;
      const due = waiting;
      waiting = [];
      for (const draw of due) draw(held);
    },
  };
}

/**
 * Take the camera from the game: after the game has placed its own, set ours.
 * window.reel.pose = {at, look, fov, rides, onMap}, or null to leave the cab view alone; origin is the arclength the points
 * of a camera that does not ride are measured from.
 */
export function takeCamera(outside) {
  const { cameras, track, landmarks, run } = window.bartsim;
  const { camera } = cameras;
  if (outside) cameras.show('outside'); // draws the whole train, not the cab's inside
  const gameUpdate = cameras.update;
  // The daylight is the camera's (environment.js), also when it stands beside the track and the train is elsewhere.
  const { get: gamePlace } = Object.getOwnPropertyDescriptor(cameras, 's');
  const stands = (pose) => pose && !pose.rides && !pose.onMap;
  Object.defineProperty(cameras, 's', { get: () => (stands(window.reel.pose) ? window.reel.origin + window.reel.pose.at[0] : gamePlace.call(cameras)) });
  /** [ahead, left, up] from the track at s, in the world. */
  const world = ([ahead, left, up], s) => {
    const [x, y, z] = track.at(s + ahead);
    const [x1, , z1] = track.at(s + ahead + 1);
    const length = Math.hypot(x1 - x, z1 - z);
    return [x + ((z1 - z) / length) * left, y + up, z - ((x1 - x) / length) * left];
  };
  cameras.update = (...args) => {
    gameUpdate.apply(cameras, args);
    const { pose, origin } = window.reel;
    if (!pose) return;
    const s = pose.rides ? run.train.s : origin;
    /** A point of the pose in the world: metres [east, north, up] for a camera set on the map, else from the track. */
    const place = (point) => (pose.onMap ? [point[0], point[2], -point[1]] : world(point, s));
    camera.position.set(...place(pose.at));
    camera.up.set(0, 1, 0);
    if (typeof pose.look === 'string') {
      const found = landmarks.places.find(({ entry }) => entry.id === pose.look);
      camera.lookAt(found.x, found.y + 40, found.z);
    } else camera.lookAt(...place(pose.look));
    camera.fov = pose.fov;
    camera.updateProjectionMatrix();
    camera.updateMatrixWorld();
  };
}

/**
 * See far on every side from here on. reach: 1 as in play, for a tunnel; more in the open; landmarks keep their fuller
 * models for longer. Set after the game has started, as its own setting writes the first number.
 */
export async function seeFar(reach) {
  const { MODELS } = await import('/src/config.js'); // the trees' weights are set as the page loads (reel-further.mjs)
  const { showBehindM, unloadBehindM } = MODELS;
  MODELS.showAheadM *= reach;
  MODELS.showBehindM *= reach;
  MODELS.unloadBehindM += MODELS.showBehindM - showBehindM;
  for (const { entry } of window.bartsim.landmarks.places) entry.nearM *= 2 * reach;
  return { ahead: MODELS.showAheadM, behind: MODELS.showBehindM, unload: [unloadBehindM, MODELS.unloadBehindM] };
}

/**
 * Wait, with time standing still, until nothing is on its way any more: models, landmarks, people, and whatever else
 * adds to what is drawn or to the graphics memory. Returns what did not come.
 */
export async function allCome(limitMs) {
  const { models, landmarks, people, renderer, scene } = window.bartsim;
  const coming = () => {
    const last = new Map(models.timeline.map(({ url, event }) => [url, event]));
    return [...last].filter(([, event]) => event === 'request').map(([url]) => url); // one that failed stays here too
  };
  const count = () => {
    let drawn = 0;
    scene.traverseVisible((o) => o.isMesh && (drawn += 1));
    const { textures, geometries } = renderer.info.memory;
    return [drawn, textures, geometries, people?.count].join();
  };
  // A trip that starts underground has a black sky one pixel high until the photo comes (environment.js loadSky,
  // on the real clock): it lights the trains once it does.
  const skyComing = () => scene.environment?.image?.height === 1;
  const until = Date.now() + limitMs;
  let before = null;
  for (let calm = 0; calm < 30 && Date.now() < until; ) {
    window.reel.step(0);
    await new Promise((done) => setTimeout(done, 50));
    await landmarks.settled();
    const now = count();
    // A trip that starts underground has a black sky one pixel high until the photo comes (environment.js loadSky,
    // on the real clock): it lights the trains once it does.
    calm = coming().length || skyComing() || now !== before ? 0 : calm + 1;
    before = now;
  }
  return { missing: [...coming(), ...(skyComing() ? ['the sky'] : [])] };
}

/**
 * From here on the scenery shown, and how finely each part of it is drawn, stay as they are: the game no longer chooses.
 * The far shadows are drawn once more, round the camera where it stands now, and then kept too. The insides of the
 * cars stay drawn, ours and every other train's: the game shows one only from 60 m on (doors.js), so the cars of a
 * passing train lit up one after another as they came. Every picture in the scene is sent to the graphics card first.
 */
export async function holdScenery() {
  const { models, landmarks, scene, renderer, cameras } = window.bartsim;
  const { FAR_SHADOW } = await import('/src/sunShadows.js');
  scene.traverse((o) => o.name === 'saloon' && Object.defineProperty(o, 'visible', { get: () => true, set() {} }));
  // Every picture goes up to the graphics card now and every shader is built, also for what the camera has yet to
  // turn to: in the shot nothing is sent half done or holds a frame up. Returns how many pictures went up.
  let sent = 0;
  scene.traverse((o) => {
    for (const material of [o.material ?? []].flat()) {
      for (const value of [...Object.values(material), ...Object.values(material.uniforms ?? {}).map((uniform) => uniform?.value)]) {
        if (!value?.isTexture || renderer.properties.get(value).__webglInit) continue;
        renderer.initTexture(value);
        sent += 1;
      }
    }
  });
  renderer.compile(scene, cameras.camera);
  // A camera that stands still has been there a while, so its eye is used to the light from the first frame.
  const { DAYLIGHT } = await import('/src/config.js');
  if (window.reel.pose && !window.reel.pose.rides) Object.assign(DAYLIGHT.eye, { intoDayS: 1e-6, intoDarkS: 1e-6 });
  FAR_SHADOW.redrawFrames = 1;
  window.reel.step(0);
  window.reel.step(0);
  Object.assign(FAR_SHADOW, { redrawFrames: Infinity, redrawM: Infinity });
  models.update = models.thinTrees = landmarks.update = () => {};
  window.reel.still = true; // reel-further.mjs: no car comes onto a road in sight
  return sent;
}

/**
 * The check on a shot. start() notes what is drawn; after each frame look() returns what is drawn now that was not
 * before and lies in the picture, with its size there in pixels. What lies in the picture but changes none of its
 * pixels (a train behind a wall or a kilometre off) is left out: the frame is drawn again without it.
 */
export function watchArrivals() {
  const { scene, cameras: { camera }, renderer } = window.bartsim;
  const known = new Set();
  const visible = () => {
    const list = [];
    scene.traverseVisible((o) => o.isMesh && (!o.isInstancedMesh || o.count > 0) && list.push(o));
    return list;
  };
  const pathOf = (o) => {
    const names = [];
    for (let at = o; at && names.length < 4; at = at.parent) if (at.name) names.push(at.name);
    return names.join(' < ') || o.material.name || o.type;
  };
  /** How tall a sphere placed by matrix stands in a picture 1080 high, 0 when it is out of view. */
  const sphereSize = (local, matrix) => {
    const sphere = local.clone().applyMatrix4(matrix);
    const at = sphere.center.clone().applyMatrix4(camera.matrixWorldInverse);
    const depth = -at.z;
    if (depth < -sphere.radius) return 0;
    const high = Math.tan((camera.fov * Math.PI) / 360) * Math.max(depth, 0.1);
    if (Math.abs(at.y) > high + sphere.radius || Math.abs(at.x) > high * camera.aspect + sphere.radius) return 0;
    return Math.round((sphere.radius / high) * 1080);
  };
  /** How tall it stands in the picture; for one drawn in copies, its largest copy. */
  const sizeOf = (o) => {
    if (!o.geometry.boundingSphere) o.geometry.computeBoundingSphere();
    if (!o.isInstancedMesh) return sphereSize(o.geometry.boundingSphere, o.matrixWorld);
    const copy = o.matrixWorld.clone();
    let largest = 0;
    for (let i = 0; i < o.count; i++) {
      o.getMatrixAt(i, copy);
      largest = Math.max(largest, sphereSize(o.geometry.boundingSphere, copy.premultiply(o.matrixWorld)));
    }
    return largest;
  };
  for (const o of visible()) known.add(o.uuid);
  // A train's door leaves are drawn apart from its body only while they move (carBatch.js), and a train's own signs
  // in a layer of their own: these layers start drawing as doors open, with nothing new in the picture.
  scene.traverse((o) => o.isInstancedMesh && o.name.startsWith('car_batch_') && known.add(o.uuid));
  const pictures = new Set();
  /** The pictures now on the graphics card that were not before, with what holds them: a material's maps or its shader's inputs. */
  const newPictures = () => {
    const names = [];
    const holders = [];
    const note = (value, material, o) => {
      if (!value?.isTexture || pictures.has(value.uuid) || !renderer.properties.get(value).__webglInit) return;
      pictures.add(value.uuid);
      names.push(`${value.name || material.name || 'unnamed'} on ${pathOf(o)}`);
      holders.push(o);
    };
    let bones = 0; // a person's skeleton gets a texture when first drawn; whether the person shows is checked above
    scene.traverse((o) => {
      const bonePicture = o.skeleton?.boneTexture;
      if (bonePicture && !pictures.has(bonePicture.uuid) && renderer.properties.get(bonePicture).__webglInit) {
        pictures.add(bonePicture.uuid);
        bones += 1;
      }
      for (const material of [o.material ?? []].flat()) {
        for (const value of Object.values(material)) note(value, material, o);
        for (const uniform of Object.values(material.uniforms ?? {})) note(uniform?.value, material, o);
      }
    });
    return { names, holders, bones };
  };
  newPictures();
  // Which of the game's files made each new texture on the graphics card, for a texture on no drawn material.
  const gl = renderer.getContext();
  const createTexture = gl.createTexture.bind(gl);
  let madeBy = [];
  gl.createTexture = () => {
    const limit = Error.stackTraceLimit;
    Error.stackTraceLimit = 40;
    const lines = new Error().stack.split('\n').slice(2);
    Error.stackTraceLimit = limit;
    const named = (line) => line.match(/\/src\/([\w/]+\.js)[^:]*:(\d+)/)?.slice(1).join(':') ?? line.match(/at (\S+) \(/)?.[1];
    madeBy.push(lines.map(named).filter(Boolean).slice(0, 12).join(' < '));
    return createTexture();
  };
  let textures = renderer.info.memory.textures;
  let files = window.bartsim.models.timeline.length;
  const canvas = document.getElementById('view');
  const copy = Object.assign(document.createElement('canvas'), { width: canvas.width, height: canvas.height });
  const pen = copy.getContext('2d', { willReadFrequently: true });
  const picture = () => {
    window.reel.step(0);
    window.reel.step(0);
    pen.drawImage(canvas, 0, 0);
    return pen.getImageData(0, 0, copy.width, copy.height).data;
  };
  const alike = (a, b, i) => Math.max(Math.abs(a[i] - b[i]), Math.abs(a[i + 1] - b[i + 1]), Math.abs(a[i + 2] - b[i + 2])) <= 3;
  /** Whether the frame changes without `meshes`: drawn with them, without them and with them again, so a pixel that changes by itself does not count. */
  const showsIn = (meshes) => {
    const shown = picture();
    const masks = meshes.map((o) => o.layers.mask);
    for (const o of meshes) o.layers.mask = 0; // the game sets `visible` each frame, never the layers
    const hidden = picture();
    meshes.forEach((o, i) => (o.layers.mask = masks[i]));
    const again = picture();
    for (let i = 0; i < shown.length; i += 4) if (alike(shown, again, i) && !alike(shown, hidden, i)) return true;
    return false;
  };
  window.reel.look = () => {
    const seen = []; // what is new on the meshes drawn, reported only if the picture shows it
    const meshes = [];
    for (const o of visible()) {
      if (known.has(o.uuid)) continue;
      known.add(o.uuid);
      const px = sizeOf(o);
      if (px > 2) {
        meshes.push(o);
        seen.push(`${pathOf(o)}, ${px} px`);
      }
    }
    const found = [];
    const now = renderer.info.memory.textures;
    if (now > textures) {
      const { names, holders, bones } = newPictures();
      if (names.length) seen.push(`textures: ${names.join(', ')}`);
      else if (now - textures > bones) found.push(`${now - textures - bones} textures, made by ${[...new Set(madeBy)].join('; ')}`);
      meshes.push(...holders);
    }
    if (seen.length && showsIn(meshes)) found.unshift(...seen);
    madeBy = [];
    textures = now;
    for (const { url, event } of window.bartsim.models.timeline.slice(files)) found.push(`${event} ${url}`);
    files = window.bartsim.models.timeline.length;
    return found;
  };
}

/** Draw the frame twice, 2 s apart with the clock held, and return the share of pixels that changed. */
export async function sameAgain() {
  const canvas = document.getElementById('view');
  const small = Object.assign(document.createElement('canvas'), { width: 960, height: 540 });
  const pen = small.getContext('2d', { willReadFrequently: true });
  const picture = () => {
    window.reel.step(0);
    window.reel.step(0);
    pen.drawImage(canvas, 0, 0, 960, 540);
    return pen.getImageData(0, 0, 960, 540).data;
  };
  const first = picture();
  await new Promise((done) => setTimeout(done, 2000));
  const second = picture();
  let changed = 0;
  let [x0, x1, y0, y1] = [960, 0, 540, 0];
  for (let i = 0; i < first.length; i += 4) {
    if (Math.max(Math.abs(first[i] - second[i]), Math.abs(first[i + 1] - second[i + 1]), Math.abs(first[i + 2] - second[i + 2])) <= 3) continue;
    changed += 1;
    const [x, y] = [(i / 4) % 960, Math.floor(i / 4 / 960)];
    [x0, x1, y0, y1] = [Math.min(x0, x), Math.max(x1, x), Math.min(y0, y), Math.max(y1, y)];
  }
  return { share: changed / (first.length / 4), where: changed ? `x ${x0 * 2} to ${x1 * 2}, y ${y0 * 2} to ${y1 * 2}` : '' };
}

/**
 * Move the other trains on, as if ours had waited longer at the start, so that the next one to come passes
 * our nose this many seconds from now. Returns whether one comes within the hour.
 */
export function meetATrain(inS) {
  const { run, otherTrains } = window.bartsim;
  const { schedule, sMainAt, clock } = otherTrains;
  const nose = run.train.s + run.train.v * inS;
  const ahead = schedule.trains.map(() => false); // which trains have yet to pass that place
  for (let wait = 0; wait < 3600; wait += 0.1) {
    for (const [i, train] of schedule.trains.entries()) {
      const where = schedule.at(train, clock + inS + wait);
      const passed = where && sMainAt(where.s) <= nose;
      if (passed && ahead[i]) {
        run.waitedS += wait;
        return true;
      }
      ahead[i] = Boolean(where) && !passed;
    }
  }
  return false;
}
