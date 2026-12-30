// The trains the player can drive: everything that differs between them, one table for each. config.js starts with
// the Fleet of the Future's and setTrain puts the chosen one's in place, before anything of a trip is made. What is the
// same for every train (the track, the stops, the light) stays in config.js.

// How the train performs: every figure that sets how hard it accelerates and brakes, in one
// place to tune. Sources, referred to below by their short names:
//   [Wikipedia] "Bay Area Rapid Transit rolling stock", section Traction motors
//     (https://en.wikipedia.org/wiki/Bay_Area_Rapid_Transit_rolling_stock): "Cars have a
//     starting acceleration of 3.0 mph/s ... and are capable of holding that acceleration up
//     to 31 mph", "Residual acceleration at 80 mph ... is 0.78 mph/s", "Braking rates range
//     from 0.45 mph/s ... up to 3.0 mph/s ... (full service rate)". It cites Berg, Winter and
//     Ringland, "BART Advanced Automated Train Control System case study description" (2001),
//     and gives these under the legacy fleet; it lists no rates for the D and E cars, which run
//     under the same train control. It is the baseline for the new cars here.
//   [Sandia] SAND2000-8206, "Optimization of Automatic Train Control for Energy Management and
//     Service Reliability" (Sandia National Laboratories for BART, 2000, p. 22,
//     https://www.osti.gov/servlets/purl/750893): "Trains nominally accelerate at 3
//     miles-per-hour-per-second", friction braking "is at 3mph/s" and "is used to initiate
//     braking; to complete stops", and under speed control the train will "maintain speed at
//     2mph below the speed command". Also (p. 19) "the BART requirement of station stops to
//     within ±3 feet".
//   [CPUC] Decision 81248 (1973, C.9445, https://files.cpuc.ca.gov/LegacyCPUCDecisionsAndResolutions/Decisions/Decisions_D73751_to_D86500/D81248_19730410_C9445.pdf):
//     BART's full service braking is "2.7 to 3.3 mph per second" and the stop button stops the
//     train "at the aforementioned rate of about 3 mph per second".
//   [Garnham] BART podcast, 2024-01-09 (https://www.bart.gov/news/articles/2024/news20240109):
//     "The old cars, their train motion ran on stopping at three miles per hour per second. With
//     the new contract, we put in that they had to stop at certain distances." So 3 mph/s is the
//     legacy fleet's rate; BART publishes stopping distances, not a rate, for the new cars.
//   [Core spec] USDOT/UMTA, "Transit Industry Core Technical Specifications for the Procurement
//     of Rapid Railcars" (1980, section 3.3.3, https://libraryarchives.metro.net/dpgtl/usdot/1980-transit-industry-core-technical-specifications-for-the-procurement-of-rapid-railcars-october.pdf):
//     "The rate of change of acceleration or deceleration shall be 2.5 mphpsps", and an emergency
//     stop from 40 mph at an average "3.2 mphps". No BART jerk figure was found.
// A cab-view film shows a lightly loaded train under automatic operation leaving at about
// 3 mph/s and braking into stations at about 2 mph/s (sim/scripts/compare-speeds.py).
// That is gentler than the new cars feel to ride, so the figures below are the published ones
// at their strongest.
//   [Cab Cam] BART's 2025 Cab Cam videos of the Yellow line (Fleet of the Future, automatic
//     operation), measured at 18 departures and 18 arrivals between Balboa Park and West Oakland
//     (about +-10 %): 10/20/30 mph at 2.7 to 3.4, 6.8 to 7.1 and
//     9.5 to 11.1 s from a stop, a plateau near 3 mph/s to 30 mph and about 2.2 from 30 to 50.
//     The sim matched the plateau but took 4 to 5 s to 10 mph, so the start was too soft.
const FOTF_PERFORMANCE = {
  accelMph: 3.2, // mph/s from a standstill: [Wikipedia] and [Sandia] give 3.0; [Cab Cam] times fit 3.2
  accelHeldToMph: 31, // that rate held to here, then constant power, [Wikipedia]
  residualAt80Mph: 0.78, // mph/s net of running resistance at 80 mph, [Wikipedia]
  topMph: 80, // [Wikipedia] D car infobox; BART podcast above: tested at about 80 mph
  serviceBrakeMph: 3.0, // full service, mph/s: [Wikipedia], [Sandia], [CPUC], [Garnham]
  emergencyBrakeMph: 3.3, // top of [CPUC]'s 2.7 to 3.3 band; [Core spec] asks 3.2 average
  jerkMph: 5.0, // mph/s per second: [Core spec] asks 2.5, but [Cab Cam] departures reach full rate
  // within about 0.6 s; 5.0 puts 0 to 10 mph at about 3.5 s, inside the measured 2.7 to 3.4 to 3.5
  atoBelowCommandMph: 2, // automatic operation holds this far under the speed command, [Sandia]
  // Automatic operation brakes for the station stop and for a lower command at this rate: the
  // bottom of [CPUC]'s full service band, so it brakes late and firmly (friction braking at
  // about 3 mph/s completes BART stops, [Sandia]) and keeps 0.3 mph/s in hand for grades.
  atoBrakeMph: 2.7,
  atoTopMph: 80, // and never runs faster than this, whatever the command
};

export const FOTF = {
  name: 'Fleet of the Future', // on its card on the Play screen, with a line of facts (index.html #trip-trains)
  about: 'In service since January 2018. Three doors on each side of a car.',
  // True once the train's own models are in: until then only ?train= gets it, and the Play screen does not offer it.
  ready: true,
  performance: FOTF_PERFORMANCE,
  // The D car (cab) and E car models, built in Blender. A lead car's frame: +Y up, +Z forward, +X the car's left, origin on
  // the centreline at top of rail under the front face of the nose. See fotf_d_car.sources.json.
  car: {
    pastEndM: 0, // a full train's nose at the platform's head end (track.js stopPoint)
    // How far a ten-car train's back may stand off the platform where the track ends at buffers (SFO, and Millbrae's 210 m):
    // its last doorway opens 4.5 m from the back. With 0 it had to stop at the buffers or past them, and stood still short of its mark.
    backOffM: 4,
    url: '/train/fotf_d_car.glb',
    // The non-cab E car, used for the middle of the train. Its origin is its front
    // coupler face (not a nose), on the centreline at top of rail.
    middleUrl: '/train/fotf_e_car.glb',
    cUrl: null,
    // Operator eye in the car's frame: 0.86 m right of centre (the car's +X is its
    // left), 2.24 m above top of rail (0.99 m floor, 39 in per Wikipedia, plus a
    // 1.25 m seated eye), 0.84 m behind the nose. The operator sits on the right,
    // as photos of the real cab show, and the cab interior is modelled around this
    // point. Same value as operator_eye_gltf in fotf_d_car.sources.json.
    eye: [-0.86, 2.24, -0.84],
    pitchM: 21.34, // a middle car, coupler face to coupler face: 70 ft. Wikipedia, "Bay Area Rapid Transit rolling stock"
    leadPitchM: 21.34, // and the car at each end of the train
    noseOverhangM: 0.4, // the front coupler sticks out this far ahead of the nose face
    // The doorways' middles, metres behind the nose of a lead car and behind the front coupler face of a middle one (the car
    // models: blender/build_fotf_car.py DOOR_CENTRES, 5.24 m behind the nose and then every 5.25 m;
    // blender/build_fotf_e_car.py, three doors 5.42 m apart about the middle of its 21.336 m).
    leadDoorsM: [5.24, 10.49, 15.74],
    middleDoorsM: [10.668 - 5.42, 10.668, 10.668 + 5.42],
    kinds: ['d', 'e'], // the lead car's type and the middle ones', for their numbers (carNumbers.js)
    liningInM: 0.058, // how far inside the side windows' glass the saloon's lining and window rubber end (saloonGlass.js)
    // Trains made of two shorter ones, by their number of cars: how many are in the first (joinedCab). BART joins short trains
    // into long ones ("two 4-car trains might be joined to make an 8-car train", bart.gov/about/projects/cars/faq) and ran a
    // ten-car train made of a six and a four (NBC Bay Area, 18 June 2020). It has 310 cab cars among 1,070 new ones: more than
    // two for every ten. ASSUMED: five and five, as the Red Line runs five cars off peak and ten at the peaks.
    joined: { 10: 5 },
    set: null, // the numbers of the player's ten cars, or null for new ones on every visit
    cCars: null, // the places of C cars in that set (isCCar), or null where there are none
    displays: null, // fetches what makes the cab's lamps and screens work, where that is not cabDisplays.js
    // The cab ends inside its own nose, so in a passing train it stays where it is (passingCab.js).
    cabSetBackM: 0,
    cabNarrower: 0.04, // above 2.4 m the shell leans in up to 9 cm before the cab's side walls, unseen from the seat
    // How much more of the sky it takes than the driven cab, which has 0.3 of it. By day only the console's edge reads pale from
    // outside, the rest of the cab mid-dark.
    cabSky: 1.5,
    cabAtPlatform: 1, // how many times CAR.cabLight.platform an underground platform's lamps give its cab
    // The cab as the opening move ends in it, from the car model: at the eye's height the operator's windshield is
    // 0.17 m behind the nose and the cab's walls 1.42 m from the centre.
    cabBox: { halfM: 1.42, roofM: 3.4, frontM: -0.2, depthM: 3 },
    // The operator's wiper (wiperModel.js), x to the car's left and y up, from the car model (blender/fotf_d_nose.py WIPER):
    // a pantograph, its driven rod's pivot and its end at rest, 0.63 m away; the blade at rest, upright along the pane's
    // outer edge [PHOTO commons 63270197], which keeps its direction as it sweeps; how far the second rod hangs from the first.
    // How far it sweeps is a GUESS (weather.js), short of where the blade would leave the glass at 58 degrees.
    wiper: { pivot: [-0.87, 2.88], parked: [-1.09, 2.29], blade: [[-1.12, 2.06], [-1.12, 2.61]], rodsM: 0.035, sweepRad: (56 * Math.PI) / 180 },
    // The seats a passenger takes in a lead car (views/passenger.js), the car model's own (the numbers on its "saloon" node,
    // blender/fotf_saloon_seats.py rider_places), in metres: to the car's left, and ahead of its nose. Most rows in the
    // front half of the car face back, most in the rear half face front, and some seats stand along the walls.
    // test/views.test.js looks each one up in the model.
    seats: {
      windowX: 1.209,
      aisleX: 0.789,
      bench: { x: 1.344, z: -16.92 }, // along the wall, beside the last doorway
      front: { window: -19.83, aisle: -12.97 }, // of the rows that face the car's front, the z of the window and the aisle seat
      back: { window: -8.01, aisle: -8.01 }, // and of those that face its rear
      door: { x: 0.8, z: -10.5 }, // standing in a doorway, beside its pole and straps
    },
  },
  doors: {
    // From the door chime to the train moving off. Measured in rides inside Fleet of the Future
    // cars: the chime starts as the door leaves
    // start to move and they meet 3.2 s later (median of 10 stops, 2.5 to 4.5 s); the train
    // moves 5.0 s after that (median of 8, 3.5 to 7.1 s; longer in San Francisco). The 2023
    // film's chime-to-move of 5.7 s was a legacy train's. BART publishes no door times.
    doorCloseS: 8.2,
    doorsShutS: 3.2, // from the chime to the leaves meeting: the doors show "closed" from then on
    closeLeadS: 0, // and from the chime to the leaves moving
    // Opening, read off platform videos of Fleet of the Future trains: the leaves start 1.5 s after the train comes to rest (median of 4 stops, 1.4 to
    // 1.6 s), the red lamps beside them light about 0.15 s before that, and the leaves take 1.6 s to open.
    doorWaitS: 1.35, // standstill to the lamps, in every way of driving: doors asked for sooner wait for it
    lampLeadS: 0.15, // the lamps to the leaves
    leavesOpenS: 1.6,
    doorOpenS: 0.15 + 1.6, // the lamps to the leaves fully open: the two above
  },
  ride: {
    // The lead car's axles, metres behind the nose: its truck_front and truck_rear nodes in
    // assets/train/fotf_d_car.glb (centres 2.65 and 17.89 m) with the wheels a 2.24 m wheelbase
    // apart (the truck frame's 2.95 m less a 0.71 m wheel, assumption). The rear truck is under
    // the far end of the car, so the operator feels it less.
    axlesBehindNoseM: [1.53, 3.77, 16.77, 19.01],
  },
  look: {
    headlightHeightM: 1.4, // the light on the nose, at about the height of the headlamps
    // The amber lamp over the front's end door, 80 small LEDs in the roof's edge: it tints the white
    // lip round it and little else. `at` is where the light stands in the D car's frame: just over the roof's
    // edge, since the glossy black door panel under the lamp mirrors a light that stands ahead of it as a
    // round spot. Its level is matched by eye to photos of running trains (Wikimedia Commons 124276981,
    // 184193187), as BART publishes none.
    markerLamp: { cd: 0.3, colour: 0xff9a2e, rangeM: 12, at: [0, 3.36, 0.05] },
    cabLightAt: [-0.86, 2.85, -0.6], // the cab's ceiling lamp, above the operator's console on the right
  },
  // tractionTones: the motor's tone file, where it is not the manifest's own. levels: what differs from AUDIO (config.js), its
  // mixDb by role and openAirInsideDb. The train's own clips carry its id in the manifest (audio/engine.js soundsOf).
  sound: { levels: {} },
};

// The legacy trains' amber box lights the paint under it only faintly: with the lamp lit that paint stays white (Commons 63270466
// and the Millbrae C train). At the new trains' 0.3 it left a strong yellow patch.
const LEGACY_AMBER_CD = 0.1;

/**
 * The legacy train: rebuilt A2 cars at the ends and B2 cars between, as they ran until 10 September 2023. Lengths, doors and
 * trucks are blender/legacy_layout.py's.
 * @type {typeof FOTF}
 */
export const LEGACY = {
  name: 'Legacy train',
  about: 'In regular service from the 1970s to September 2023. Two doors on each side of a car.',
  ready: true,
  performance: {
    ...FOTF_PERFORMANCE,
    // Read off the COMMAND and ACTUAL digits of A2 car 1267 on a Yellow Line ride of 2016:
    accelMph: 3.0, // to about 30 mph, then about 2 at 40; [Wikipedia], [Sandia] say the same
    jerkMph: 3.0, // about a second to build that up
    atoBelowCommandMph: 3, // 27 runs at 24 to 25, 36 at 33, 50 at 46 to 47
    atoTopMph: 65, // 70 and 80 both run at 65
    atoBrakeMph: 2.2, // 2.0 to 2.2 into stations, 2.3 to 2.5 for a lower command
  },
  car: {
    url: '/train/legacy_a_car.glb',
    middleUrl: '/train/legacy_b_car.glb',
    cUrl: '/train/legacy_c_car.glb', // loaded only where cCars has a place; its doorways are within 0.11 m of the B car's
    eye: [-0.8, 2.23, -1.3], // the operator's, from the cab model
    cabSetBackM: 0.075, // the A car's cab wall runs up to 7 cm out through a headlight, unseen from the seat
    cabNarrower: 0.01, // set back alone, its right shelf came out through the nose's side as a dark sliver
    cabSky: 6, // the whole sky, and some of the sun that comes in at the windshield: cars 1223 and 1275 by day (commons_65691481, commons_67073193)
    cabAtPlatform: 3, // its brown walls and small windows left it near black there, where the new cab is well lit
    pitchM: 21.34, // B car, 70 ft (bart.gov/about/history/facts)
    leadPitchM: 22.86, // A car, 75 ft
    noseOverhangM: 0, // measured from the tip of the nose
    joined: null, // the last legacy trains had cabs at the ends alone
    // Its middle stands at the platform's (BART Book 86, October 2000: the automatic stop, for any length), so the longer A cars reach
    // half the difference past each end of 700 ft and every doorway is at a platform mark, as a new car's first and third doors are.
    pastEndM: 22.86 - 21.34,
    backOffM: 6.17, // ten cars are 6.1 m longer than Millbrae's platform; the last doorway opens 6.18 m from the back
    leadDoorsM: [6.862, 17.525],
    middleDoorsM: [10.668 - 5.3315, 10.668 + 5.3315],
    kinds: ['a', 'b'],
    // The last scheduled legacy train, 10 September 2023 (BARTCHIVES' report of the day, https://www.bartchives.com/final-scheduled-run.html), as it ran
    // north, 1272 leading; 1256 led it south. Its fifth car was the B car 1738: here the C car 329 stands in for it, as C cars ran
    // in the middle of trains until 2023. A shorter train has its first cars and its last.
    set: [1272, 1549, 1754, 1802, 329, 1589, 1580, 1745, 1515, 1256],
    cCars: [4],
    liningInM: 0.11, // the rubber stands 0.105 m in
    displays: () => import('./legacyCab.js').then((module) => module.createLegacyCabDisplays),
    cabBox: { halfM: 1.4, roofM: 3.1, frontM: -0.55, depthM: 2.15 },
    // The pantograph on the moulding over the pane [PHOTO commons 67073193], its blade 6 cm in from the model's: further
    // out it would run into the frame.
    wiper: { pivot: [-0.611, 3.098], parked: [-1.135, 2.59], blade: [[-1.18, 2.35], [-1.09, 2.83]], rodsM: 0.035, sweepRad: (74 * Math.PI) / 180 },
    seats: { // the A car's, from its saloon node (blender/legacy_saloon.py); its two sides have their benches at different doorways
      windowX: 1.142,
      aisleX: 0.657,
      bench: { x: 1.245, z: -15.927, rightZ: -18.607 },
      front: { window: -11.109, aisle: -10.246 },
      back: { window: -13.278, aisle: -13.278 },
      door: { x: 0.25, z: -17.275 },
    },
  },
  doors: {
    ...FOTF.doors,
    // From the start of the chime, a note of 0.85 s (Freesound 57056 and 38694, a 2012 ride, B2 cars 1545 and 1802):
    closeLeadS: 1.5, // the leaves start
    doorsShutS: 3.2, // they have met and the lock sounds, 3.2 to 3.5
    doorCloseS: 7.0, // the motors sound and the train rolls, 7.0 to 8.5
    leavesOpenS: 1.0, // the same film
    doorOpenS: 0.15 + 1.0,
  },
  ride: { axlesBehindNoseM: [3.49, 5.624, 18.73, 20.864] }, // truck centres 4.557 and 19.797 m, wheelbase 7 ft (Book 86)
  look: {
    headlightHeightM: 1.37,
    markerLamp: { ...FOTF.look.markerLamp, cd: LEGACY_AMBER_CD, at: [0.18, 2.99, -0.65] }, // the amber box over the windshield, right of the middle seen from ahead
    cabLightAt: [-0.55, 2.95, -1.35], // a guess: no photo shows the cab's ceiling
  },
  sound: {
    // The A car has a door warning. The legacy operators' other recordings stay muted.
    onBoardVoice: false,
    levels: {
      doorsClosingLeadS: 4.7, // the warning recording runs for 4.58 s
      mixDb: { train_voice: 4 }, // the operator: a little over the new trains' announcer, as the old cars are louder
      speechDuckDb: 9, // their ride dips further under the operator, who was 1 to 7 dB over it at 47 mph with 6 dB
      // Louder and quieter stretches than the speed alone gives. CPUC staff timed how long the old cars were over 85 dB
      // between stations on 18 July 2017 (2017 BART safety review, Appendix D): 193 s of the way from Glen Park to Civic Center
      // northbound, 220 s southbound, and 150 s of the Tube, where the game's ride had 60 s and 271 s over a threshold of its own.
      // These bring it to about 190 s and 147 s.
      // Balboa Park to Glen Park: 6 s where the survey has 29. A ride filmed in 2021 (a new train, one take) has that tunnel only 1 dB
      // quieter than the next one, where the game had 7 to 10 dB.
      stretches: [
        { stations: ['Balboa Park', 'Glen Park'], db: 2.5 },
        { stations: ['Glen Park', '24th Street / Mission'], db: 3 },
        { stations: ['24th Street / Mission', '16th Street / Mission'], db: 3 },
        { stations: ['16th Street / Mission', 'Civic Center / UN Plaza'], db: 3 },
        { stations: ['Embarcadero', 'West Oakland'], db: -2.5 },
      ],
    },
    tractionTones: 'audio/traction_tones_legacy.json',
  },
};

/**
 * The legacy train with a C car at each end, cabs out, and B cars between: C cars led trains as the A cars did.
 * Players can pick this lead car on the Legacy card, and it also appears in timetable traffic.
 */
export const LEGACY_C = {
  ...LEGACY,
  of: 'legacy',
  ready: false,
  sound: { ...LEGACY.sound, levels: { ...LEGACY.sound.levels, doorsClosingLeadS: 0 } },
  car: {
    ...LEGACY.car,
    url: '/train/legacy_c_car.glb',
    cUrl: null,
    eye: [-1.1, 2.16, -1.215], // this and the cab's other places: from its model (blender/legacy_c_cab.py)
    leadPitchM: 21.34, // C car, 70 ft
    pastEndM: 0, // so ten of them are as long as the platform
    backOffM: 4.6, // the last doorway opens 4.66 m from the back
    leadDoorsM: [5.3365, 15.9995],
    kinds: ['c', 'b'],
    // Two C cars that were filmed, 350 and 329, and the B cars of the last scheduled train with its own 1738.
    set: [350, 1549, 1754, 1802, 1738, 1589, 1580, 1745, 1515, 329],
    cCars: null,
    cabBox: { halfM: 1.52, roofM: 3.0, frontM: 0, depthM: 1.82 },
    // Its blade leaves the glass past 47 degrees.
    wiper: { pivot: [-0.97, 3.06], parked: [-1.3, 2.45], blade: [[-1.38, 2.12], [-1.22, 2.78]], rodsM: 0.04, sweepRad: (46 * Math.PI) / 180 },
    seats: { // the C car's, from its saloon node
      windowX: 1.142,
      aisleX: 0.657,
      bench: { x: 1.245, z: -14.463, rightZ: -17.143 },
      front: { window: -9.682, aisle: -8.823 },
      back: { window: -11.822, aisle: -11.822 },
      door: { x: 0.25, z: -15.811 },
    },
  },
  ride: { axlesBehindNoseM: [1.981, 4.115, 17.221, 19.355] }, // truck centres 3.048 and 18.288 m, wheelbase 7 ft
  look: {
    ...LEGACY.look,
    headlightHeightM: 1.145,
    markerLamp: { ...FOTF.look.markerLamp, cd: LEGACY_AMBER_CD, at: [0, 3.1, 0] }, // the amber box over its passage doors
    cabLightAt: [-1.0, 2.95, -1.25],
  },
};

export const TRAINS = { fotf: FOTF, legacy: LEGACY, legacy_c: LEGACY_C };
/** The train a player picks that one of TRAINS is a kind of: itself, but for the legacy train with C cars at its ends. */
export const familyOf = (id) => TRAINS[trainId(id)].of ?? trainId(id);
/** The trains the Play screen offers. With one there is nothing to ask (ui/trip.js nextStep). */
export const TRAINS_READY = Object.keys(TRAINS).filter((id) => TRAINS[id].ready);
/**
 * Whether the first car of a train's set (car.set) leads it with the front at s, or its last car does. The set is written as
 * the train runs north and is never turned round. Where the train changes ends, at SFO, the other end leads from there on:
 * so the last car leads into SFO and the first out of it, on the way north and on the way to Millbrae.
 * @param {{reverse?: {fold_s: number}}[]} [stations] the trip's stations (track.js)
 * @param {number} s
 * @param {string} [direction] the way the trip goes
 */
export function setLeads(stations, s, direction) {
  const reversal = stations?.find((station) => station.reverse)?.reverse;
  return reversal ? s > reversal.fold_s : direction !== 'south';
}
/**
 * Whether the car at place i stands with its cab against another one's in the middle of a train made of two (car.joined), and
 * which way: 'back' for the last car of the first train, turned round as every train's last car is, 'front' for the first car of
 * the second, null for any other.
 * @param {{joined?: Record<number, number> | null}} car
 * @param {number} i
 * @param {number} count cars in the train
 */
export function joinedCab(car, i, count) {
  const first = car.joined?.[count];
  if (!first) return null;
  return i === first - 1 ? 'back' : i === first ? 'front' : null;
}
/** The numbers of a train's cars, front to back: a shorter train has the first cars of the set and its last. Empty where there is no set. */
export function numbersOf(car, count, leads) {
  if (!car.set) return [];
  const cars = [...car.set.slice(0, count - 1), car.set.at(-1)];
  return leads ? cars : cars.reverse();
}
/**
 * Whether car i of a running train, 0 the first, is a legacy C car: both ends of a train that C cars lead, else the places
 * car.cCars has in car.set, which are never at an end.
 * @param {{kinds?: string[], cCars?: number[] | null}} car a train's table, or config.js CAR
 * @param {boolean} [leads] setLeads
 */
export function isCCar(car, i, count, leads = true) {
  const place = leads ? i : count - 1 - i;
  if (car.kinds?.[0] === 'c' && (place === 0 || place === count - 1)) return true;
  return place < count - 1 && Boolean(car.cCars?.includes(place));
}

// The trains on the other track. Beside the current train they are all of its kind; beside the legacy one they are mixed, as
// BART ran both from 19 January 2018 to 10 September 2023. On a weekday in May 2022
// 33 of the system's 59 trains were legacy ones; the Red Line's own share is not known.
const LEGACY_SHARE = 33 / 59;
const C_LED_SHARE = 1 / 4; // of the legacy trains. Chosen: how many C cars led is not known; 50 of the 107 cab cars ready in May 2022 were C cars

/** A number from 0 to 1 that is always the same for the same words, and for words like them another one. */
function shareOf(words) {
  let hash = 2166136261;
  for (const letter of String(words)) hash = Math.imul(hash ^ letter.charCodeAt(0), 16777619);
  hash = Math.imul(hash ^ (hash >>> 16), 2246822507);
  hash = Math.imul(hash ^ (hash >>> 13), 3266489909);
  return ((hash ^ (hash >>> 16)) >>> 0) / 2 ** 32;
}
const legacyFor = (words) => (shareOf(words) < C_LED_SHARE ? 'legacy_c' : 'legacy');

/**
 * The train the player's own trip runs with, the same each time it is driven.
 * @param {string} picked the train picked on the Play screen
 * @param {string} trip what tells one trip from another: its line, way, start and time
 * @param {string | null} [asked] the address's own ?train=, which may name the kind outright (legacy_c), as Restart's does
 */
export function trainOfRun(picked, trip, asked) {
  if (picked !== 'legacy') return picked;
  return asked && asked !== picked && familyOf(asked) === picked ? asked : legacyFor(trip);
}

/** Which kind a train of the timetable is, the same each time it is asked. @param {string | number} tripId @param {string} players the player's own, as picked */
export function trainOfTrip(tripId, players) {
  if (players !== 'legacy') return players;
  let hash = 0;
  for (const letter of String(tripId)) hash = (Math.imul(hash, 31) + letter.charCodeAt(0)) >>> 0;
  return ((hash * 2654435761) >>> 0) / 2 ** 32 < LEGACY_SHARE ? legacyFor(tripId) : 'fotf';
}

/** The id of the train asked for, or the Fleet of the Future's when there is none such. */
export const trainId = (id) => (Object.hasOwn(TRAINS, id ?? '') ? id : 'fotf');

/** The A-car warning is allowed through even where the other onboard voices are muted. */
export const isLegacyAClosing = (clip) => clip.role === 'legacy_a_closing_announcement';

/** Whether a train mutes this onboard voice recording. */
export const isSilenced = (clip, train = clip.train) =>
  clip.voice === 'train' && !isLegacyAClosing(clip) && TRAINS[train]?.sound?.onBoardVoice === false;
