// The graphics quality levels: everything a level sets, in one table.
//
// The player picks one on the first visit (ui/qualityScreen.js) or later in Settings, and a picked level stays
// as it is. Auto adjusts its render quality (renderQuality.js), keeps High's textures, and starts
// with Balanced's background reach.
//
// Nothing here needs three.js, as the menu loads it. The numbers of each effect are beside the effect, by the
// level's id: ambientOcclusion.js OCCLUSION.levels, sunShadows.js SUN_SHADOW.levels, doors.js SALOON_SHOW_M.

/**
 * Lightest first. Phone is the test version for phones alone (phoneTest.js): no computer is offered it.
 *   name, about    what the player reads
 *   startMB        the download of a first visit until the train can be driven, counted in Chrome from Downtown Berkeley
 *                  with the film behind the menu (10 MB of it; 15 in Safari), and
 *   lineMB         the models and pictures of the rest of the Red Line, to the nearest ten: scripts/quality-sizes.mjs
 *   leastRatio, mostRatio  the pixels drawn for each of the window's, each way, within the screen's own density
 *                  (leastRatio goes past it: an ordinary screen then gets a finer picture scaled down)
 *   settings       what picking the level puts in the player's own settings, which can be changed after
 *   scenery        how far the open-air scenery and its trees are drawn, against config.js MODELS
 *   treeRange      how far the open-air tree tiles are drawn, independently of track and scenery
 *   trees          how far off a tree keeps its fuller models, against treeLevels.js LEVELS
 *   treeLens       the most a long lens moves that out (treeLevels.js lensOf). At Trackside in full it drew up to 35 % more
 *                  triangles on Light and 56 % on Balanced, with the trees' shadows; so capped, about 15 % at most
 *   wear           concrete and asphalt beside the track show stains, runs and cracks (builtWear.js)
 *   traffic        how far off cars are drawn, against traffic.js
 *   people         the most people waiting at a station, against people.js MAX_CROWD
 *   peopleMost     the most people drawn at a station at once, those getting off included (people.js)
 *   farTown        the houses and trees from 2 to 5 km away are downloaded and drawn
 *   film           the film behind the main menu is downloaded
 *   halfFromPx     pictures this long on a side or longer are kept at half their size
 *   trainHalfFromPx  the same for the trains' own pictures, which stay whole on a computer
 *   mostPx         a picture still this long or longer after that is halved once more
 *   paintShare     the size of the signs painted for the other trains and of every car's number, against full size
 *   saloonLook     the trains' windows show the lit saloon after dark and stay dark by day as in photos, and the lamps
 *                  shine on the saloon floor (placeLight.js, saloonFloor.js)
 *   sharpness      the samples along a picture seen at a low angle (anisotropy)
 *   reflectionPx   the side of the picture a station's floor and tiles mirror (stationProbe.js)
 *   mirrorScale    from a seat, each wall's windows mirror the saloon drawn again every frame at this share of the
 *                  screen's width and height; 0 keeps a picture retaken a side at a time (saloonGlass.js)
 *   windowRain     drops on the cars' side windows when it rains (carRain.js)
 *   nearTown       how much of the inner town's along-track range is streamed and drawn (models.js)
 */
export const LEVELS = {
  phone: {
    name: 'Phone', about: 'A test version for phones. A shorter view, fewer people and cars, and no shadows.', startMB: 33, lineMB: 170,
    leastRatio: 0, mostRatio: 1, settings: { renderScale: 1, drawDistanceM: 250, bloom: false },
    scenery: 0.6, treeRange: 1, trees: 0.25, treeLens: 2.5, wear: false, traffic: 0.25, people: 0.1, peopleMost: 30, farTown: false, film: false, saloonLook: false, halfFromPx: 512, trainHalfFromPx: 1024, mostPx: 2048, paintShare: 0.5, sharpness: 2, reflectionPx: 64, mirrorScale: 0, windowRain: false, nearTown: 0.2,
  },
  performance: {
    name: 'Light', about: 'For older laptops. Keeps the track sharp and draws less background scenery.', startMB: 33, lineMB: 170,
    leastRatio: 0, mostRatio: 1, settings: { renderScale: 0.85, drawDistanceM: 400, bloom: false },
    scenery: 1, treeRange: 0.55, trees: 0.45, treeLens: 2.5, wear: false, traffic: 0.5, people: 0.25, peopleMost: 80, farTown: false, film: false, saloonLook: false, halfFromPx: 2048, trainHalfFromPx: Infinity, mostPx: Infinity, paintShare: 1, sharpness: 8, reflectionPx: 128, mirrorScale: 0, windowRain: false, nearTown: 0.35,
  },
  balanced: {
    name: 'Balanced', about: 'Keeps nearby detail and shadows, with lighter scenery in the distance.', startMB: 47, lineMB: 180,
    leastRatio: 0, mostRatio: 1.5, settings: { renderScale: 1, drawDistanceM: 500, bloom: true },
    scenery: 1, treeRange: 0.70, trees: 0.6, treeLens: 1.75, wear: true, traffic: 0.6, people: 1, peopleMost: 160, farTown: false, film: true, saloonLook: false, halfFromPx: 2048, trainHalfFromPx: Infinity, mostPx: Infinity, paintShare: 1, sharpness: 8, reflectionPx: 256, mirrorScale: 0.35, windowRain: true, nearTown: 0.5,
  },
  high: {
    name: 'High', about: 'For newer computers. Draws every pixel of a sharp screen.', startMB: 47, lineMB: 180,
    leastRatio: 0, mostRatio: 2, settings: { renderScale: 1, drawDistanceM: 600, bloom: true },
    scenery: 1, treeRange: 1, trees: 1, treeLens: Infinity, wear: true, traffic: 1, people: 1, peopleMost: 160, farTown: true, film: true, saloonLook: true, halfFromPx: Infinity, trainHalfFromPx: Infinity, mostPx: Infinity, paintShare: 1, sharpness: 16, reflectionPx: 256, mirrorScale: 0.5, windowRain: true, nearTown: 1,
  },
  best: {
    name: 'Best', about: 'For strong graphics cards. Draws finer shadows and fuller trees far away.', startMB: 47, lineMB: 180,
    leastRatio: 2, mostRatio: 2, settings: { renderScale: 1, drawDistanceM: 600, bloom: true },
    scenery: 1.5, treeRange: 1, trees: 2.5, treeLens: Infinity, wear: true, traffic: 1.5, people: 1, peopleMost: 160, farTown: true, film: true, saloonLook: true, halfFromPx: Infinity, trainHalfFromPx: Infinity, mostPx: Infinity, paintShare: 1, sharpness: 16, reflectionPx: 512, mirrorScale: 0.5, windowRain: true, nearTown: 1,
  },
};

const AUTO_SCENERY = { treeRange: LEVELS.balanced.treeRange, trees: LEVELS.balanced.trees,
  treeLens: LEVELS.balanced.treeLens, nearTown: LEVELS.balanced.nearTown, farTown: false, traffic: LEVELS.balanced.traffic };

/** The level in force, read each frame by what draws the world. */
export const DETAIL = { ...LEVELS.high };

const PICTURE_KEYS = ['halfFromPx', 'trainHalfFromPx', 'mostPx', 'paintShare', 'sharpness', 'reflectionPx'];

/**
 * Put a level in force.
 * @param {string} quality a LEVELS id or 'auto'
 * @param {boolean} [driving] the drive has begun: pictures already loaded stay as they are, so the rest load the same way
 *   until the next trip (read in two ways, a shared picture would take its memory twice)
 */
export function setDetail(quality, driving = false) {
  const level = quality === 'auto' ? { ...LEVELS.high, ...AUTO_SCENERY } : { ...(LEVELS[quality] ?? LEVELS.high) };
  if (driving) for (const key of PICTURE_KEYS) delete level[key];
  Object.assign(DETAIL, level);
}

/** The settings that come with picking this level, or none for Auto. */
export const settingsOf = (quality) => (LEVELS[quality]?.settings ?? (quality === 'auto' ? LEVELS.high.settings : {}));

/** Reduce the distant scenery costs without changing the track or the textures already loaded. */
export function setAutoSceneryScale(scale) {
  DETAIL.treeRange = AUTO_SCENERY.treeRange * scale;
  DETAIL.trees = AUTO_SCENERY.trees * scale;
  DETAIL.traffic = AUTO_SCENERY.traffic * scale;
  DETAIL.nearTown = AUTO_SCENERY.nearTown * scale;
}
