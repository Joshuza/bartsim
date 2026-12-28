// While the menu's film is shot, everything is drawn from further off than in play, so that nothing comes into view or
// changes its level of detail in the picture. Nobody new comes down the stairs in a shot, and the stations keep their
// plain baked light. A frame may take as long as it likes here. The game's files stay as they
// are: the page that films gets a copy with these changes made on its way from the development server (reel.mjs seeFurther).

/** [file in sim/src, the text as it stands there, the text for filming] */
export const ALWAYS = [
  ['traffic.js', 'const PARKED_SEEN_M = 420;', 'const PARKED_SEEN_M = 1600;'],
  ['traffic.js', 'const TRAFFIC_SEEN_M = 1300;', 'const TRAFFIC_SEEN_M = 5000;'],
  ['traffic.js', 'withinM: 400,', 'get withinM() { return window.reel.still ? 5000 : 400; },'], // no car comes or goes in the shot: at the edge a van is under 6 pixels, also from sfo's camera as it climbs
  // A car past its model's room is not drawn at all, so the room grows with the reach of the finest model.
  ['traffic.js', 'const CAPACITY = { close: 100, mid: 400, far: 2500 };', 'const CAPACITY = { close: 3000, mid: 6000, far: 12000 };'],
  // A car keeps the model it is first seen with in the shot: else it changes to a finer or coarser one in the picture.
  ['traffic.js', 'copies.add(car.shape, 0, distance, car.matrix', 'copies.add(car.shape, 0, window.reel.still ? (car.heldM ??= distance) : distance, car.matrix'],
  ['traffic.js', 'copies.add(car.shape, k, distance, matrix', 'copies.add(car.shape, k, window.reel.still ? (car.heldM ??= distance) : distance, matrix'],
  // Every car the film can make out is drawn with its finest model: at 300 m one is about 20 pixels long.
  ['trafficPlacement.js', "{ name: 'close', toM: 28 }", "{ name: 'close', toM: 300 }"],
  ['trafficPlacement.js', "{ name: 'mid', toM: 75 }", "{ name: 'mid', toM: 1200 }"],
  // And every tree its near model out to 750 m at Best (times DETAIL.trees, 2.5), where a crown is about 15 pixels
  // tall; the treeLevels.js edges are read once as it loads, so they are changed here and not in the page.
  ['treeLevels.js', 'export const LEVELS = { farM: 70, speckM: 260, stepM: 2 };', 'export const LEVELS = { farM: 300, speckM: 1500, stepM: 2 };'],
  // People in the open cast their shadows as far as they can be seen, so no shadow comes or goes as the camera moves.
  ['people.js', 'const SHADOW_M = 40;', 'const SHADOW_M = 400;'],
  ['trafficFlow.js', 'const REACH_M = 1500;', 'const REACH_M = 5200;'],
  // Posters on the platforms, and the insides and small lamps of the cars.
  ['stationDressing.js', 'const SHOWN_M = 450;', 'const SHOWN_M = 3000;'],
  ['doors.js', '{ best: 450,', '{ best: 3000,'],
  ['streetSignals.js', "{ name: 'near', toM: 60 }, { name: 'far', toM: 420 }", "{ name: 'near', toM: 600 }, { name: 'far', toM: 6000 }"], // an 8 m mast is under 8 pixels there (sfo climbs)
  // While the shot runs, cars are drawn in view or not, and signals keep the grades of its first frame: as the camera
  // turns, a car or mast whose model had no copy drawn yet would turn up at the edge of the picture.
  ['traffic.js', 'return frustum.intersectsSphere(body) ? distance : -1;', 'return window.reel.still || frustum.intersectsSphere(body) ? distance : -1;'],
  ['traffic.js', 'lane.box.distanceToPoint(eye) > seenM || !frustum.intersectsBox(lane.box)', 'lane.box.distanceToPoint(eye) > seenM || (!window.reel.still && !frustum.intersectsBox(lane.box))'],
  ['streetSignals.js', 'if (!(listedAt.distanceTo(eye) < LIST_AGAIN_M)) list(eye);', 'if (!(listedAt.distanceTo(eye) < LIST_AGAIN_M) && !window.reel.still) list(eye);'],
  ['otherTrains.js', 'const SHOW_AHEAD_M = 700;', 'const SHOW_AHEAD_M = 5000;'],
  ['otherTrains.js', 'const SHOW_BEHIND_M = 350;', 'const SHOW_BEHIND_M = 5000;'],
  ['otherTrains.js', 'const POOL = 4;', 'const POOL = 10;'], // more trains within that reach
  ['carBatch.js', 'const MAX_COPIES = ', 'const MAX_COPIES = 2 * '], // twice whatever the game has room for
  // A crowd grows by one person a frame; the drive up to a shot has few frames.
  // At 600 m the people of Montgomery Street appeared, 3 pixels tall, in the middle of the shot from the cab at Powell.
  ['people.js', 'const ACTIVE_AHEAD_M = 350;', 'const ACTIVE_AHEAD_M = 800;'],
  ['people.js', 'const SPAWNS_PER_FRAME = { ahead: 1, here: 4 };', 'const SPAWNS_PER_FRAME = { ahead: 20, here: 20 };'],
  ['people.js', 'const FULL_RATE_M = 40;', 'const FULL_RATE_M = 400;'],
  // Nobody new comes down the stairs in the shot: in some stations the top step is in the picture. Riders still get off.
  ['people.js', 'if (st.floor === null) return null;', "if (st.floor === null || (window.reel.still && state !== 'alighting')) return null;"],
  // The sky and the road cars come at the start, not at the first stop: the film waits for them before a shot.
  ['game.js', 'const skyLater = startsInside && ', 'const skyLater = false && startsInside && '],
  // No new sky is fetched in the shot: towards sunset the next photo came in the middle of one.
  ['environment.js', 'if (mixer && skyAsked && minute !== lastMinute)', 'if (mixer && skyAsked && minute !== lastMinute && !window.reel.still)'],
  // The stations keep their plain baked light: packing runs in workers on the real clock, so a picture would be
  // swapped in the middle of a shot. Packed ones look the same, and memory does not matter here.
  ['compressPictures.js', "format = has('WEBGL_compressed_texture_astc') ? 'astc' : has('EXT_texture_compression_bptc') ? 'bc7' : null;", 'format = null;'],
];
/** The far shadows, which end 390 m from the camera in play: room for the camera to ride on, or a whole airport from above. */
export const SHADOWS = {
  near: [['sunShadows.js', 'rangeM: 450,', 'rangeM: 700,'], ['sunShadows.js', 'mapSize: 2048, // a texel is half a metre', 'mapSize: 4096, // a texel is 0.34 m']],
  high: [
    ['sunShadows.js', 'rangeM: 450,', 'rangeM: 1500,'],
    ['sunShadows.js', 'fadeM: [300, 390],', 'fadeM: [1200, 1400],'],
    ['sunShadows.js', 'mapSize: 2048, // a texel is half a metre', 'mapSize: 8192, // a texel is 0.37 m'],
    ['sunShadows.js', 'farMapSize: 4096', 'farMapSize: 8192'], // the level Best has a size of its own
    ['sunShadows.js', 'depthM: 900,', 'depthM: 3600,'],
  ],
};

/** Change the numbers in the page's copy of the game. Stops the film if one is no longer there to change. */
export async function seeFurther(page, high, onError) {
  const changes = Map.groupBy([...ALWAYS, ...SHADOWS[high ? 'high' : 'near']], ([file]) => file);
  for (const [file, edits] of changes) {
    await page.route((url) => url.pathname.endsWith(`/src/${file}`), async (route) => {
      const response = await route.fetch();
      let text = await response.text();
      for (const [, from, to] of edits) {
        if (text.split(from).length !== 2) onError(new Error(`${file} no longer has "${from}" once: change scripts/reel-further.mjs`));
        text = text.replace(from, () => to);
      }
      await route.fulfill({ response, body: text });
    });
  }
}
