// Every tunable number in the sim, with where it came from.
// "Assumption" means no published BART figure was found; change it freely.

import { FOTF, TRAINS, familyOf, trainId } from './trains.js';

export const MPH = 0.44704; // m/s per mph
export const KMH = 1 / 3.6; // m/s per km/h
export const G = 9.81; // m/s²

// How many cars the player's train has: the player's choice on Play, 3 to 10, made with setCars
// before a trip's objects are made. 8 unless chosen, as in BART's 2025 Cab Cam videos (see STOP below). A full
// length train is 10 cars, 700 ft (same article). Since July 2026 BART runs 5, 6, 8, 9 and 10 (BART news, July 9,
// 2026, pipeline/build_other_trains.py); 3 and 4 are the player's own.
export const CAR_COUNTS = { min: 3, max: 10, default: 8 };

// Running resistance, as an acceleration a = c0 + c2 v² (Davis form). Assumption: 0.02 m/s² is
// about 2 N per kN of rolling resistance; c2 gives about 0.045 m/s² of air drag at 70 mph for
// a 280 t train in open air.
const RESIST_C0 = 0.02;
const RESIST_C2 = 4.5e-5;

/** How a train drives, in m/s and m/s², from its published figures (trains.js performance). */
function drivingOf(p) {
  const topSpeed = p.topMph * MPH;
  const baseSpeed = p.accelHeldToMph * MPH;
  return {
    accelMax: p.accelMph * MPH,
    brakeService: p.serviceBrakeMph * MPH,
    // The emergency brake is not jerk limited (Core spec: emergency stops disable it).
    brakeEmergency: p.emergencyBrakeMph * MPH,
    // Full power gives accelMax up to baseSpeed, then constant power (accelMax x baseSpeed / v),
    // then from naturalSpeed the motors' natural fall-off (a further naturalSpeed / v), placed so
    // the net acceleration at 80 mph is the published residual. Four 194 hp motors a car (BART,
    // "System Facts", https://www.bart.gov/about/history/facts) on 65,000 lb cars ([Garnham]) with
    // every seat taken (50 seats, https://www.bart.gov/about/projects/cars/new-features) give
    // 4.6 MW for 287 t, 3.0 mph/s to 27 mph on the motors' continuous rating; holding it to
    // 31 mph takes 5.3 MW, 15% over it for the seconds of a start.
    baseSpeed,
    naturalSpeed:
      ((p.residualAt80Mph * MPH + RESIST_C0 + RESIST_C2 * topSpeed ** 2) * topSpeed ** 2) /
      (p.accelMph * MPH * baseSpeed),
    maxSpeed: topSpeed, // traction cuts out here
    jerk: p.jerkMph * MPH,
    // The electric brake (regenerative, into the third rail) does the braking down to this
    // speed, where the friction disc brakes take over for the stop. BART: "Regenerative braking
    // supplemented by all-wheel hydraulic disk brakes" (Knirk, "Testing for software safety in
    // BART", 1999, https://www.bart.gov/sites/default/files/docs/50-years/1999%20BART%20Advanced%20Automatic%20Train%20Control%20Implementation%20Project.pdf).
    // The handover speed is an assumption. The sound's brake layers follow it (src/audio/cues.js).
    electricBrakeFadeSpeed: 9 * MPH,
    resistC0: RESIST_C0,
    resistC2: RESIST_C2,
  };
}

/** How long a train is: the car at each end and the ones between. */
export const consistLength = (cars, car = CAR) => cars * car.pitchM + 2 * (car.leadPitchM - car.pitchM);

export const TRAIN = {
  lengthM: consistLength(CAR_COUNTS.default, FOTF.car),
  ...drivingOf(FOTF.performance),
};

export const HANDLE_NOTCHES = 5; // handle runs from -5 (full service brake) to +5 (full power)

// The handle has travel: it starts moving on the next frame but takes this long to go from
// one notch to the next, and the train only answers a notch once the handle has reached it
// (train.js stepLever). Assumption: a hand moves a notched handle about 1.2 s end to end.
// Settings > "The lever takes time to move" turns it off (then the handle jumps, as it used to).
export const HANDLE_TRAVEL = { notchS: 0.12 };

// The ride in the cab view (ride.js, applied in cameras.js). Sources:
//   [KTH] Orvnäs, "Methods for reducing vertical carbody vibrations of a rail vehicle: a
//     literature survey" (KTH, 2010, https://www.kth.se/polopoly_fs/1.179187.1600688287!/Menu/general/column-content/attachment/LiteratureSurveyVertical_Orvnaes.pdf):
//     the car body's bounce, pitch and roll modes sit "around 1 Hz"; people feel vertical
//     vibration most between 4 and 10 Hz.
//   [UMTA] Caltrans, "Rail transit criteria for system review and preliminary design"
//     (UMTA/CA/PD-78/1, 1979, section 4-6 D, https://libraryarchives.metro.net/dpgtl/CalDOT/1979-rail-transit-criteria-for-system-review-and-preliminary-design-december.pdf),
//     written from the heavy rail systems of the time, BART among them: actual superelevation
//     at most 4 in in tunnels and cut and cover (4 in desirable on the surface), unbalance held
//     at zero until that cap is reached, and no superelevation where equilibrium needs 1/2 in
//     or less.
//   [UIC 505] The flexibility coefficient s, the car body's roll on its suspension over the
//     cant deficiency angle, is about 0.4 for conventional passenger cars (UIC leaflets 505-1
//     and 505-5, as summarised at https://railwaynews.net/uic-leaflet-no-505-5-chapter-5-rolling-stock-history-justification-and-commentaries-on-the-elaboration-and-development-of-uic-leaflets-of-the-series-505-and-506-on-gauges.html).
// The real car body pitches only about 0.04 degrees under full service braking (a 1 Hz body on
// trucks 15 m apart), far too little to see. The ride is meant to feel heavy even where
// that is exaggerated, so the pitch and the bumps below are the operator's head riding the
// car, sized by eye and marked as assumptions. Settings > Cab motion scales all of it.
export const RIDE = {
  bodyHz: 1.0, // [KTH] body roll, and the head's pitch on it
  bodyDamping: 0.3, // share of critical damping. Assumption: settles with one small overshoot
  flexibility: 0.4, // [UIC 505] body roll over cant deficiency
  railSpacingM: 1.676 + 0.07, // BART's 5 ft 6 in gauge plus a rail head (assumption: about 70 mm)
  maxCantM: 0.1016, // [UMTA] 4 in
  minCantM: 0.0127, // [UMTA] equilibrium of 1/2 in or less gets none
  // [UMTA] the most unbalance a line is designed for: 4 1/2 in. The sim's limits come from the film's
  // speed plateaus, which run faster than this through a few tight curves (50 mph round the 140 m
  // curve at s 4450), so the lean is held at this much rather than tipping the car over by eye.
  maxUnbalanceM: 0.1143,
  curveSpanM: 20, // curvature is measured over a car length, as audio/route.js does
  headPitchPerMs2: 0.6 * (Math.PI / 180), // radians of head pitch per m/s² (assumption): 0.8 degrees at full service braking
  headPivotM: 0.6, // the head pitches about the hips this far below the eye (assumption), so it also moves fore and aft
  joltHz: 5, // a wheel over a switch shakes the cab quicker than the body sways (assumption, inside [KTH]'s 4 to 10 Hz)
  joltDamping: 0.25, // assumption
  // Peak jolt at 50 mph, vertical and sideways, in metres and radians of head nod. A frog's
  // flangeway gap gives the wheel a few millimetres of drop; these are larger, for feel (assumption).
  joltM: 0.012,
  joltNodRad: 0.25 * (Math.PI / 180),
  joltRefSpeed: 50 * MPH,
  ...FOTF.ride, // axlesBehindNoseM
  axleWeights: [1, 1, 0.35, 0.35],
  startNudgeRad: 0.15 * (Math.PI / 180), // the head rocks back as the couplers take up slack at a start (assumption)
};

// BART runs at up to 70 mph in service. Used where the data has no limit.
export const DEFAULT_LIMIT = 70 * MPH;

// Overspeed protection, in the spirit of automatic train protection.
// Off by default, so a new player can drive freely: no limit sign, warning or
// penalty brake. ?limits=1 turns it back on.
export const ATP = {
  enabledByDefault: false,
  warnMargin: 1 * MPH, // warning shows above limit + this
  penaltyMargin: 3 * MPH, // penalty brake arms above limit + this
  // and fires after this long over the margin. Siemens' ACSES brochure ('Enforcement on a Curve'): once the alarm
  // sounds, 'the operator must apply brakes within 8 seconds to forestall a penalty'
  // (https://assets.new.siemens.com/siemens/assets/api/uuid:fa460326-a331-4cc0-8511-75618fd879b1/sie-bro-acses.pdf).
  // The warning above comes first, so a player has at least these 8 s from it (it was 3).
  penaltyDelayS: 8,
  // Not while the driver brakes at this share of full service or more. The rule is the one in Siemens' ACSES
  // brochure (brake within the time allowed and there is no penalty); the share is an assumption.
  assuredBrake: 0.5,
};

// BART's automatic train control. Speed commands reach the train as codes in the running
// rails, one per track circuit. CPUC Decision 81248 (1973, C.9445,
// https://files.cpuc.ca.gov/LegacyCPUCDecisionsAndResolutions/Decisions/Decisions_D73751_to_D86500/D81248_19730410_C9445.pdf):
// "The speed control detection system aboard trains is designed to recognize speeds of 80,
// 70, 50, 36, 27, 18, 6 and 0 mph", and "the positioning of the trains at stations is
// accomplished by transmission of speed signals". BART's 2023 CBTC update slides still list
// "Fixed speeds within track circuit 27, 36, 50, 70, 80 mph" for today's system. 27 mph is
// the restricted speed (CPUC resolution on G.O. 175, 2015).
// Under automatic train operation (ATO) the train drives itself and the operator
// supervises; in manual the operator drives under the same speed protection. On board, ATC
// will "brake if train is above commanded speed, allow coasting" and "open doors
// automatically on correct side and only when stopped in a station" (Knirk 1999, above).
export const ATC = {
  codesMph: [0, 6, 18, 27, 36, 50, 70, 80],
  // The code over a platform, from beforeM ahead of it to pastM beyond it, unless the line has a lower one there (track.js
  // withPlatformCodes). INFERRED, as no BART list of codes was found. BART brings trains into stations on stepped
  // codes (D.81248 above). The train in the cab film of 2023 held 32 to 34 mph some 80 to 300 m before 7 of San Francisco's
  // 8 stops (assets/sf/speed_profile.json), just under 36, and 23 mph before the other. OpenStreetMap's tags hold 36 mph
  // over San Bruno, South San Francisco, Colma, Balboa Park, West Oakland and 12th Street, on average from 103 m before the
  // platform to 63 m past it. The Cab Cam's figures are in docs/red-line.md. Kept short, a gameplay choice: long slow stretches are no fun.
  platform: { mph: 36, beforeM: 100, pastM: 60, leastM: 50 }, // leastM: a shorter piece would be a code no train could act on, and stays as it is
  regulateBelow: FOTF.performance.atoBelowCommandMph * MPH, // trains.js
  brakeRate: FOTF.performance.atoBrakeMph * MPH, // trains.js
  runsAtMost: FOTF.performance.atoTopMph * MPH, // trains.js
  // ATO power: full power until this close to its target speed, then easing off so it does not
  // overshoot at the jerk limit. Assumption, kept small so it pulls away at full power.
  fullPowerBelow: 1 * MPH,
};

// Station stops.
export const STOP = {
  // Where the train stops: BART centres a train on the 700 ft platform, so the front of a
  // train shorter than the full 10 cars stops half the difference short of the platform's
  // head end: an 8-car train one car (21.34 m) short, a 10-car train at the end. BART's Cab
  // Cam rides of 2025 (Fleet of the Future, "Yellow Line from SFO Airport to Antioch",
  // https://www.youtube.com/watch?v=2KqdAlQvj1A, and the reverse,
  // https://www.youtube.com/watch?v=A0pzxLuFbIs; docs/cabcam-findings.md, "Where trains stop on
  // the platform") show the 8-car train's camera 17 to 21 m short of the platform end at every
  // San Francisco station checked, both ways (about 20 m, ±10 %, assets/sf/cabcam_alignment.json),
  // and a red "8 CARS" stopping sign on the Powell St platform. The 2023 film's legacy train
  // stopped at the end; that is the older fleet. The
  // station models' door marks (blender/station_details.door_marks) fit an 8-car train one car
  // back within 7 cm.
  fullTrainM: 10 * 21.34, // 10 cars, 700 ft: the length a platform is built for (Wikipedia, above)
  toleranceM: 3 * 0.3048, // stop within this of the mark and the doors open: BART's ±3 ft ([Sandia] p. 19)
  runThroughM: 40, // this far past the stopping point counts as running the station
  // The time the doors stand open. BART gives "35 mph average, including 20-second station
  // stops" (System Facts), and its timetable allows 20 s a stop on average (GTFS 2026). The
  // sim's standard is 20 s with the doors open, so with the door closing below a train stands
  // about 28 s: the boarding line inside (6 to 8 s) and the door warning need the room.
  // Where the film stops at a station, the whole stand is the film's: from its first
  // standing frame to the first moving frame,
  // and the dwell is that less the door closing. Automatic operation keeps to it; in semi-automatic and
  // manual it is the time the HUD suggests before closing. Keys are the centerline's names.
  dwellS: 20,
  // A gameplay choice, not BART's figure: a turnaround at a stub (SFO) stands
  // at most this long. BART's timetable gives the turn 120 s (centerline scheduled_dwell_s); the
  // operator walking to the other cab is the glide in cameras.js (run.js endChange). The sim's own timetable
  // (ui/timetable.js) is built from this dwell, so it stays consistent.
  turnaroundMaxS: 30,
  filmStandS: {
    'Balboa Park': 21.3,
    'Glen Park': 21.5,
    '24th Street / Mission': 28.8,
    '16th Street / Mission': 25.3,
    'Civic Center / UN Plaza': 23.3,
    'Powell Street': 26.2,
    'Montgomery Street': 22.5,
    Embarcadero: 28.7,
    'West Oakland': 29.0,
  },
  ...FOTF.doors, // the times the doors take
  // At a stub end, where the platform ends at the buffers (SFO, where the train reverses, and the
  // line's ends at Millbrae), the train runs up close to them: the front stops stubStopM short of
  // the buffers instead of one car short of the platform's end. BART's 2025 Cab Cam, Red from
  // Richmond to Millbrae (75uZBphGvhE, frames f0808 to f0811), stops at SFO about 8 to 12 m
  // short of the bumper, with the glass balustrades beside the cab. A train leaving from a stub
  // at the line's start stands as one that arrived there would, its back stubStopM off the buffers.
  stubStopM: 10,
  stubWithinM: 5, // a platform end this close to the end of the track is at the buffers
  // At a reversal (SFO) the operator walks to the cab at the other end while the doors stand
  // open; the timetable's turnaround dwell covers the walk. The sim shows it as a glide of the
  // view down the platform to the other cab (run.js endChange, cameras.js), turning the train
  // round halfway through; any key skips it.
  changeEndsS: 4,
};

// The player's train: the Fleet of the Future's cars (trains.js) until setTrain puts others in their place.
export const CAR = {
  train: 'fotf', // the train picked, an id in trains.js
  kind: 'fotf', // and which kind of it this trip runs with: a legacy train may have C cars at its ends (trains.js trainOfRun)
  ...FOTF.car,
  count: CAR_COUNTS.default,
  // The cab points along this much track, half of it behind the nose: about the 15.24 m between a car's
  // trucks, and a whole number of the centerline's 2 m steps, which keeps its 1 mm rounding out of the view.
  headingSpanM: 16,
  // How much of the cab's baked light shows (cabLight.js), by where the front is. Grey-white
  // plastic that reads mid-grey at most in a tunnel, lit mostly by the cab lamp (LOOK.cabLightCd)
  // and the screens; lighter beside a lit platform and in daylight, without going black.
  // Measured on cab screenshots at s 4450 (nearest wall, 0..255): baked light at 0.25 gave 154,
  // at 0.12 gave 120, none gave 78 (the lamp alone); 0.1 still gave 131 at s 2800 and 8500.
  // night: out of doors after dark the operator drives with the cab light off, as drivers do to see out (README.md):
  // what is left comes in through the windows, a little more of it beside a platform.
  cabLight: { tunnel: 0.06, platform: 0.3, open: 0.28, night: 0.006, nightPlatform: 0.03, nightLamp: 0.05 },
  // The share of the daylight that gets into the cab: its roof and walls let in only what comes
  // through the windows, and cast no shadow of their own on it (sunShadows.js). With all of it the
  // walls were the brightest thing in view, brighter than the sky. By eye.
  cabDaylight: { sky: 0.3, sun: 0.1 },
};

/** @param {number[]} eye a car's operator eye point (trains.js) */
function eyeOf([x, y, z]) {
  return { eyeHeightM: y, eyeLateralM: -x, eyeBehindFrontM: -z }; // lateral: positive is right of the centreline; the car's +X is its left
}

// Operator's eye point, taken from the car model so the cab frames the view.
export const CAB = {
  ...eyeOf(CAR.eye),
  lookAheadM: 25, // the view aims at the track this far ahead, so it leads into curves
  // Vertical field of view. 80 degrees is about 113 degrees across a 16:9 screen,
  // much wider than the film camera's lens (about 86 degrees, a vertical 55), at the
  // user's request (raised twice), so more of the cab and the line is in view.
  // Settings can change it.
  fovDeg: 80,
};

// Tunnel and station models (assets/sf/models.json, built by
// pipeline/build_models_index.py). Mesh objects carry s0 and s1 in their glTF
// extras and are shown only near the train, like the track.
// The far world outside San Francisco: ground, streets, houses and trees out to 5 km from the track, in bins of 3 km of track.
// An entry of models.json that has a "part" belongs to it, and goes by these reaches (m along the track) and not by MODELS':
//   ground  the bare ground of the whole bin
//   inner   streets, houses and trees within 2 km of the track
//   outer   the same from 2 to 5 km, and the plain strip beside the track that is drawn only from above (models.js showStandIns)
// first: what the loading screen waits for. The ground is fetched for as far as one sees then, or there would be a hole
// in it. The rest comes under way: from 8 km off a bin has 84 s at the top speed, and at most 3.4 MB to bring.
export const FAR_WORLD_M = {
  ground: { first: { ahead: 5000, behind: 2500 }, ahead: 8000, behind: 5000 },
  inner: { first: { ahead: 600, behind: 300 }, ahead: 8000, behind: 5000 },
  outer: { first: null, ahead: 5000, behind: 3000 },
};

export const MODELS = {
  indexUrl: '/sf/models.json',
  showAheadM: 600,
  showBehindM: 300, // covers the 171 m train in the outside view
  // Past SFO's junction the leg the train is not on stays shown until the train is this far along.
  legInViewM: 900,
  // The open-air scenery (ground, buildings, roads, the decks under the aerial track) is seen from
  // much farther than a tunnel piece, and from the outside camera as far behind as ahead.
  // Its trees are nearly all of its cost, 0.4 to 0.95 million triangles per 500 m tile against
  // 40,000 for the rest, so they stop sooner. Both shrink with the Model distance setting.
  sceneryM: { ahead: 1500, behind: 900 },
  treesM: { ahead: 900, behind: 500 },
  // A file whose entry gives s0 and s1 is fetched once the train is this close,
  // early enough to finish loading before its meshes come into view.
  loadAheadM: 1500,
  // ...and freed once its end is this far behind: past showBehindM, so nothing
  // on screen goes, and far enough that it is not freed and fetched again.
  unloadBehindM: 500,
  // Multiplies the baked light (emissive) of each kind of model, so tunnels
  // and stations can be balanced against each other without re-baking.
  // A kind not listed keeps its baked level. The tunnels' baked light has pools at the fixtures
  // and dark between (blender/tunnel_materials.py LIGHT_CONTRAST, EMIT_MEDIAN 0.10) and only
  // the film's colour cast. The film's camera pushed the dark tunnel up (cab view mean 0.26 to
  // 0.48), the 2025 Cab Cam reads 0.06 to 0.11 and looks far too dark on a screen. The sim
  // aims at a mean of 0.2 to 0.25: 0.8 gives that at s 2800 (measured).
  emissiveScale: { tunnel: 0.8, station: 1 },
  // The share of the sky's light (environment.js) a kind of model takes. Tunnels carry their lamps'
  // light baked in, and only a little of the sky reaches past a portal; a whole sky turned their
  // walls violet. Stations reflect their own hall instead (stationProbe.js).
  skyLight: { tunnel: 0.2 },
  // The share of the sun they take, for a little direction at the portals and open halves: it
  // casts no shadow on them, and the whole of it burned out SFO's platforms under their roof.
  sunLight: { tunnel: 0.18, station: 0.18 },
  // The open-air scenery's colours were painted under the old overcast sky, against a film with
  // a darker exposure: the ground at a third of real albedo, walls near white. Each material whose
  // name matches gets its colour multiplied by this, linear RGB, matched by eye to the Cab Cam in
  // clear sun. The first match counts.
  paintGain: [
    [/^red_ground_near_street_far$/, [3.0, 2.6, 2.2]], // the far roads' plain asphalt, in the tone of the near tiles' streets where they meet
    [/^(red_ground_(near|far)|ag_ortho|oa_bank_ground)/, [3.5, 3.2, 2.75]],
    [/^far_ground/, [1.5, 1.35, 1.08]],
    [/^oa_freeway_road/, [2.4, 2.3, 2.15]],
    [/^ag_freeway_road/, [1.2, 1.12, 1.0]], // San Francisco's older tiles (above_ground.glb), painted lighter
    [/^(red_ground_wall|far_walls)/, [0.5, 0.49, 0.47]],
    [/^(oa_facade|oa_plaster)/, [0.68, 0.66, 0.63]],
    [/^far_city/, [0.74, 0.76, 0.76]], // no shade or trees between these houses: at full paint the East Bay's slopes were a white band
    [/^oa_coloured/, [2.4, 2.3, 2.1]], // the roofs, in the aerial photo's colours
    // Leaves by kind, against trees in the Cab Cam: cypress (Red south s -1489) and pine (north s 40000) are dark blue-green,
    // live oak (north s 24000) is darker and greyer than a street tree, and the bushes beside the line (south s 37000) are
    // olive. Street trees are the only bright green ones and keep the gain of all leaves, below.
    // A blue gum is a dull grey-green, olive in full sun (north s 38500); with that gain it was mustard yellow.
    [/^ag_leaf_eucalyptus/, [1.05, 0.9, 0.86]],
    [/^ag_leaf_oak/, [1.45, 1.22, 1.15]],
    [/^ag_leaf_pine/, [1.25, 1.0, 1.0]],
    [/^ag_leaf_cypress/, [1.4, 1.15, 1.3]],
    [/^ag_leaf_shrub/, [1.9, 1.35, 1.1]],
    [/leaf|ivy|far_tree/, [1.95, 1.58, 1.27]],
    // The track and its structures, against the Cab Cam's own colours at s 24000 to 26000:
    // its ballast reads (152, 134, 120), the aerial trackbed a rusty (131, 101, 86) to (154, 139, 125),
    // the concrete and the third rail's cover near neutral. Ours were purple-black, olive and cream.
    [/ballast/, [1.7, 1.55, 1.45]],
    [/^(concrete_open|stn_lt_concrete)/, [0.95, 1.15, 1.35]],
    // An aged cream board: (211, 206, 189) at s 26500 in the film. At [0.87, 0.87, 1.05] its top read (229, 227, 218)
    // in a close photo, a clean white bar; scaled by the film over that in linear light. Its grimed side too.
    [/^(fiberglass_(skirt_)?open|stn_(lt|mb)_cover)/, [0.73, 0.7, 0.77]],
    [/^wo_.*concrete/, [0.8, 0.85, 1.0]],
  ],
};

// Each station's reflection probe (stationProbe.js): a cube map of the station under its
// baked light, from the middle of the station heightM above the rail, so the
// polished floor and glazed tile reflect the lamps. Its size goes by the graphics quality (qualityLevels.js).
export const STATION_PROBE = { enabled: true, heightM: 2.5, farM: 400, intensity: 1 };

// Station floors that are polished in the photos and show the lamps and walls as long soft reflections,
// by material name before its stretch, or 'station/material' for one station of several sharing a name: how
// strongly the floor shows the station probe's picture, 0 to 1. A floor that is matte in the photos is not listed, or is
// listed as 0, and stays matte. Fitted by eye at platform height against the photos named.
export const POLISHED_FLOORS = {
  stn_db_floor: 0.5, // Downtown Berkeley's terrazzo: photos taken there, December 2026
  stn_nb_floor: 0.3, // North Berkeley's glazed brick: Bay Area Transit News walk-through, YouTube OdRCbAlknHc at 230.5 s
  stn_as_floor: 0.45, // Ashby's glazed quarry tile: Commons photos March 2018 and May 2015
  stn_stone_floor: 0.45, // 12th St and 19th St: Commons, Richmond-bound train at 12th Street Oakland, July 2018
  stn_marble: 0.35, // Glen Park's light stone: BART Cab Cam northbound, 148 s (firstlook sheets/glen_park.jpg)
  stn_sfo_floor: 0.55, // SFO's grey and white bands mirror the lamps and the train: Evan0512, CC BY-SA 4.0 (firstlook sheets/sfo.jpg)
  'embarcadero/stn_floor_marble': 0.25, // soft sheen, far column and lamps show: Pi.1415926535, CC BY-SA 3.0 (firstlook sheets/embarcadero.jpg)
  'montgomery/stn_floor_bricks': 0.2, // the brick mirrors lamps and columns faintly, same source (firstlook sheets/montgomery.jpg)
  'balboa_park/stn_stone_floor': 0, // Balboa Park's floor under the deck: nearly matte in the photos (firstlook sheets/balboa_park.jpg)
};

// A polished floor's probe (stationProbe.js) is 1 + POLISH_PROBE_GAIN times its polish as strong. At 6 the floors looked
// lit from below and took the shading out from the train and the riders; at 2 the lamps are faint soft
// spots, as in the Downtown Berkeley photos.
export const POLISH_PROBE_GAIN = 2;

export const SPEED_PROFILE_URL = '/sf/speed_profile.json';

// The trains on the other track (otherTrains.js), by the direction the player drives: the track is
// the one the player would drive the other way (pipeline/build_reverse_lines.py), and the trains are
// BART's weekday timetable on it (pipeline/build_other_trains.py).
export const OTHER_TRAINS = {
  north: { centerlineUrl: '/sf/centerline_red_toward_millbrae.json', timetableUrl: '/sf/other_trains_southbound.json' },
  south: { centerlineUrl: '/sf/centerline_red.json', timetableUrl: '/sf/other_trains_northbound.json' },
  // Times of day the settings offer (24-hour clock). 15:00, a weekday afternoon, is the default:
  // every line runs, 15 trains an hour each way through San Francisco (BART GTFS v05, weekday:
  // Yellow every 10 minutes, Red, Green and Blue every 20).
  times: ['05:30', '07:30', '10:00', '12:30', '15:00', '17:30', '20:30', '23:00'],
  defaultTime: '15:00',
};

// The film's colour grade as a lookup table on the finished frame (grade.js),
// measured by pipeline/film_grade.py. Strength 1 is the film's grade in full.
export const GRADE = {
  url: '/grade/film.cube',
  strength: 1,
};

// Effects on the finished frame around the grade (grade.js), each switchable in the
// Performance settings. Measured by frame rate and against the film.
export const POST = {
  // Glow round the light sources only: materials with an emissive above 1 (grade.js
  // SOURCE_MARK). A lit station floor reaches 1.5 to 2.5 in linear light, as bright as the
  // station tubes (emissive 2), so brightness alone can't pick the sources.
  // Tunnel fixtures and signals are about 9 (blender/tunnel_materials.py SOURCE x
  // MODELS.emissiveScale). Input is capped so a source's halo does not grow with its value.
  // Strength 0.1: from the trackside camera under Embarcadero's ceiling tubes, 0.35 added
  // 27 levels over the frame (65 in its top third); 0.1 adds 9, and the tunnel lamps at
  // s 2800 and 4450 still glow.
  // Costs 0.3 to 0.5 ms a frame at 1440x810 (11% at Montgomery).
  // An emissive above `glareFrom`, which only a train's front lamps in the dark have, gets a halo that
  // grows with it, up to `glareMost` times the others'. The headlights in the dark reach 14 (LOOK.lampsInTheDark).
  // In thick fog the halo is wider and brighter (`halo`, grade.js halo; weather.js): the 2022 Daly City photo's signs and
  // red lamps glow a good way round. It only weights the blurs already drawn, so it costs nothing more.
  bloom: { strength: 0.1, radius: 0.5, threshold: 1, knee: 0.5, maxInput: 4, glareFrom: 13, glareMost: 16, halo: { strength: 0.3, radius: 0.8 } },
  // Darker corners, as in the film's mean frame (1500 to 2400 s): corners 0.08 to 0.11
  // against 0.22 at mid radius, part of which is the tunnel itself. Applied in linear
  // light before tone mapping, like a lens; amount is the darkening at the corners.
  vignette: { amount: 0.18, from: 0.45 },
  // Noise of about one 8-bit step after the grade, so dark gradients do not band.
  ditherSteps: 1,
};

// Sound (src/audio/). Every sound is a real recording or a rendering by BART's own
// Lucent announcement engine, listed in assets/audio/manifest.json.
export const AUDIO = {
  manifestUrl: '/audio/manifest.json',
  sectionsUrl: '/sf/sections.json',
  // The train the announcements describe when no route names one (each direction of a line in
  // ui/routes.js has its own): a Yellow Line train toward Antioch, as the film rides.
  service: { cars: CAR.count, destination: 'Antioch', line: 'Yellow', direction: 'north' }, // its cars follow setCars
  volume: 0.8, // starting master volume, 0..1 (the HUD slider)
  retryS: [15, 60, 240], // recordings that did not load are asked for again after these waits

  // When each cue fires. Assumptions from cab-view rides.
  // Timed in rides inside Fleet of the Future cars.
  doorsClosingLeadS: 4.4, // "The doors are closing" starts this long before the chime (median of 5 stops, 3.4 to 5.6 s)
  boardingAfterStopS: 1.6, // "Now boarding at ..." starts this long after the train stops (0.8 to 1.8 s at 5 stops, median 1.4; here once the leaves move, STOP.doorWaitS + lampLeadS)
  nextStationAfterS: 19, // "The next station is ..." this long after the train moves off (median 19.4 s of 5, 18.6 to 19.6 s)
  nextStationLineS: 5, // the longest "The next station is ..." recording runs 4.4 s; the platform's call waits this long after it starts
  // "Arriving at ..." when the train is this far from its stopping mark. In the 2026 ride from MacArthur to Richmond
  // (Freesound 847645, CC0) the line starts 19.9 to 26.3 s before the stop, median 24.3, at its 5 stops (matched
  // against BART's own Arriving.wav). The sim's trains, driven along the Red Line both ways, are this far out 24.3 s
  // before they stop (median of 46 stops, 246 to 316 m between the quartiles).
  arrivingBeforeStopM: 265,
  endOfLineAfterArrivingS: 4, // at the last station, "Attention, end of line" starts this long after "Arriving at" does (Richmond, the same ride)
  // The platform voice says "now approaching" when a train is this far from the platform, as a track circuit would set
  // it off. On the platform at Civic Center (24 July 2025, YouTube mo8zN-SY69w) the call starts about 47 s before the
  // train stops, and at Balboa Park (14 February 2020, YouTube EoolK7Pb0AQ) at least 36 s before; from 500 m out the
  // sim's trains stop 44.5 s later as the median along the Red Line both ways.
  platformApproachM: 500,
  platformHearingM: 320, // platform sounds (voice, crowd) fade to nothing beyond this
  airReleaseAfterMph: 3, // the brake air vents when the train stops, if it got at least this fast since the last stop (not after a nudge)
  // Wheel squeal: curves tighter than startM begin to squeal, fullM and tighter squeal fully.
  // On the Stockholm metro, inner-wheel squeal grew more frequent as curves tightened below 600 m, with no effect
  // above (Chalmers, https://research.chalmers.se/publication/544789/file/544789_Fulltext.pdf); Rudd's rule of
  // thumb puts squeal below 100 times the truck's wheelbase, about 200 m for a 2 m truck (same paper). The
  // tightest curve on the line is about 140 m (s 4450, before 24th St). Speed barely matters: a survey of 379,776
  // passages through 143 curves on the same metro found "no strong relationship between curve squeal occurrence and
  // vehicle speed" (Chalmers, https://research.chalmers.se/publication/542011), so a train creeping through the
  // Oakland wye squeals as hard as a fast one. The fade from minMph to fullMph only keeps a train at rest silent;
  // its width is a guess.
  // It comes in bursts, now and then (src/audio/squeal.js): on average one in everyM of track at full squeal,
  // fewer in gentler curves. In a 213 m curve of the Stockholm metro the inner wheel squealed on about 65 % of passages,
  // "very intermittent" (Chalmers, the paper above, table 1 and conclusions); that metro squeals unusually often. Three
  // real Fleet of the Future rides (BHF 2025-12-14 and 2025-12-21, Freesound 847645) crossed about 2 km of such curve
  // with one clear squeal, 10 s on the Oakland Wye, and none on the second Wye crossing. One in 1000 m gives the Wye
  // (316 m at full squeal) a squeal on about 1 crossing in 4, and those rides about 2 bursts.
  squeal: { radiusStartM: 600, radiusFullM: 200, minMph: 2, fullMph: 8, everyM: 1000 },
  motorRateRange: 0.12, // a wheel or squeal loop may be sped up or slowed down by at most this much to follow speed
  // Wheel loops whose speed the library does not give count as recorded at
  // this speed. Assumption: a typical cruising speed in the Berkeley and Market
  // Street subways, where most of those loops come from.
  unlabelledLoopMph: 45,

  // The mix, in dB, after every clip has been levelled to the same loudness. Tuned
  // so it sounds like a cab-view recording: the train loudest, the voices clear
  // above it, the platform a little way off.
  // While the train's announcer speaks, the train's own sound dips by this much (dB), as a PA
  // system's ducking does, so a line stays clear at speed in a tunnel.
  speechDuckDb: 6,
  // The train's announcer against its usual level (mixDb.train_voice) at each speed: [mph, dB] points, straight between them.
  // Lower at a stand: a real announcer is 14 dB(A) over the standing car (847645), where it was 18 to 22 dB over ours.
  // Never over 0, so train_voice is the loudest it gets.
  announcerDb: [[0, -5], [30, 0]],
  // The announcer's recordings have 5 to 7 dB more at 125 Hz than the real one heard in a car (847645). This high-pass takes
  // it out: 1.8 dB rms from the real voice, 125 Hz to 4 kHz, against 3.7. Two recorded operators of the old trains
  // have almost nothing under 350 Hz either. The voice also lacks some 2 dB at 4 kHz, left so as not to sound sharp.
  announcerLowCutHz: 230,
  mixDb: {
    // body: with the wheels it comes within 3 dB of the film's balance from 100 to 400 Hz in a
    // bore at 46 mph. At 1 it stood 6 to 10 dB over the wheels, a rumble.
    traction: 0, motor_bed: -8, rolling: -5, body: -9, squeal: -7, air_release: -16,
    door_open: -8, door_close: -8, door_chime: -4, // the chime raised by 2 dB, as it was too quiet
    // The voices, measured against the ride in the running sim (scripts/speech-mix.mjs): the train's announcer about 10 dB over the ride at 45 mph in a bored
    // tunnel with the ride ducked (speechDuckDb), where at 15 dB it was too loud to listen to; the platform's 12 dB over a standing train with
    // its doors open.
    horn: 4, horn_held: 4, // heard over the train at full speed, as loud in every view (engine.js: past both balances)
    // The air horn, 2.3 dB over the electronic horn: the median blast of each in bartchives' 9MYlwZFR7Xg, one
    // camera in one cab, the operator's "louder" horn.
    air_horn: 6.3,
    train_voice: 3, platform_voice: 8, escalator: -18,
    // The platform crowd with crowdRefCount people waiting; it follows the rider sim's count, 3 dB a doubling.
    // Set against an arriving train as in weekday evening-commute videos on the Montgomery Street platform, about 35 dB
    // under the train's loudest 5 s for each person (test/crowdCount.test.js). Lowered with the
    // arriving train (-0.5 dB), so it keeps its place under it.
    crowd: -2.5,
    // The busker's guitar, with BUSKER_SOUND.gainDb (peopleStaff.js) on top: 2 m from the busker it plays about
    // level with the crowd at Powell at noon, as an unamplified guitar would (at
    // -2.5 it was about 4 dB under). Chosen: no measured level of a guitar or of a platform between trains was found.
    busker: 1.5,
    flange: 0, // wheel and flange noise at the places it was recorded: each clip's gain_db sets it against the ride
    freeway: 0, // the freeway beside a station in its median: set against the real ride at MacArthur, doors open and shut
    passing: 1, // a train passing on the other track, as heard where the two share a space
    // An other-track train coming into and leaving the station, heard on the platform: the arrival's loudest 5 s
    // about 6.3 dB over the announcements' speech, the median of four real platform recordings, and the departure's about
    // 5 dB under the arrival's, as at Glen Park (test/oppositeLevel.test.js). Measured in the game
    // with the gaps between words left out: with the train's wheels no longer
    // heard twice, these give about +6.4.
    opposite_arrival: 11.5, opposite_departure: 7.5,
    // The standing car's hum, heard as recorded. In the 2026 ride it was recorded from (Freesound 847645) it sits
    // 17.7 dB(A) under the same car coasting at 46 mph in the subway; here 17.6.
    hvac: -18.5,
    // The weather's: each rain layer's level as one of its two loops (weatherSound.js), which together
    // come 3 dB over it. The rain in a car under the standing car's hum, a storm's a little more; by the track a storm's
    // downpour over the light rain. In a car standing at a platform with its doors shut, the roof and the windscreen come
    // 3 dB over the car's hum where rain sounds (2 to 8 kHz; under it they were not heard).
    // The wiper quiet, well under the doors, its parts by stroke; a near roll of thunder still under the
    // running train (rolling).
    rain_bed_light: -30, rain_bed_heavy: -25, rain_roof_light: -22, rain_roof_heavy: -22, rain_screen: -22,
    rain_gust_in: -33, rain_gust_out: -30, rain_canopy: -27, rain_drip: -31,
    wiper: -30, wiper_sweep: -31, wiper_turn: -29, wiper_squeak: -35, thunder_far: -20, thunder_near: -12,
  },

  // The train's sounds as a camera on the front of the train hears them. Measured (December
  // 2026) against the film's cab-view recording at 46 mph in a
  // ring-lined bore: the sim's train had 9 to 24 dB too much of its energy below 100 Hz and 2 to
  // 6 dB too little between 400 and 800 Hz, where the wheels' roar and the motors sit, which
  // made it sound muffled. With those two corrected, 2 to 8 kHz sat 2 to 4 dB under the film's
  // (whose own top end the soundtrack's encoding already cuts above about 5 kHz), so a high shelf
  // gives back the rail detail and the inverter's upper harmonics. The trim puts the train's
  // running sound at about -21 dBFS RMS at 50 mph, clear of the limiter.
  cabViewEq: { lowShelfHz: 120, lowShelfDb: -8, presenceHz: 600, presenceDb: 4, presenceQ: 0.9, highShelfHz: 2500, highShelfDb: 5, trimDb: 1 },
  // In a passenger car the train is heard without that balance, as the rides were recorded inside a car: with it the
  // car had 6 to 10 dB too little of its 63 Hz octave against rickeverything's ride and BHF's, without it it comes within
  // 1.2 to 2.6 dB rms of them in the subway, the Tube and the open. Taking it off takes 3.9 to 4.3 dB(A) from the train,
  // so this trim keeps it as loud.
  passengerTrimDb: 4.1,
  // The trains heard from outside the cars, on top of the cab-view balance. The wheel loops are recorded inside a
  // car, where the body booms under 130 Hz and the roar sits round 550 Hz. Beside the track (two Fleet of the Future
  // pass-bys in Hayward, 2024: Freesound 749340 and Wikimedia Commons, data/audio/library/other/) both are 6 to 12 dB
  // less of the whole. These two cuts bring the sim's balance from 4.8 to 2.8 dB rms of the real one between 63 Hz and
  // 5 kHz, and the trim gives back the loudness they take (K-weighted).
  outsideEq: { bands: [{ type: 'lowshelf', hz: 130, db: -10 }, { type: 'peaking', hz: 550, db: -8, q: 1.2 }], trimDb: 4.5 },
  // The Transbay Tube has a roar of its own: loops cut from a real ride through it (gen_roll_tube_70_*, BHF's ride of
  // December 2025, CC BY) take over from the tunnel's wheel loops while the train
  // is in it, crossfading over tubeFadeS at each end. On that ride the roar holds within 0.42 dB from one half second to
  // the next for 3.6 minutes, against 1.3 to 1.5 dB for the sim's tunnel bank there, so it wanders by tubeWanderDb only.
  tubeFadeS: 1.5,
  tubeWanderDb: 0.3,
  // Wheel and rail noise grows about as 30 log10 of the speed (pass-by measurements, Sheng et al., Southampton eprint
  // 506960, https://eprints.soton.ac.uk/506960/). The wheel loops are recorded up to 50 mph; past the fastest of them
  // the level goes on rising by that law, so the tube at 70 mph is 4.4 dB over 50 mph.
  rollingSpeedPower: 1.5, // amplitude as speed to this power: 30 log10
  // Inside a car the wheels and motors are quieter in the open air than in a tunnel, whose walls send them back. In the
  // CC0 2026 ride (Freesound 847645) the car reads about -40 LUFS at 45.7 mph in the Berkeley subway (Ashby to
  // Downtown Berkeley) and -45 to -47 in the open from North Berkeley to El Cerrito del Norte, brought to the same
  // speed by the law above. Outside the cars nothing stands in the way.
  openAirInsideDb: -5,
  // Where the train is louder or quieter than elsewhere at the same speed: { stations: [a, b], db, toneDb } (trains.js).
  // toneDb is a cut at stretchToneHz on the player's train, never a lift: along Market Street the subway loops (from the
  // Berkeley subway, 847645) are 3.7 to 4 dB brighter at 2 to 4 kHz than Bart Hawk Films' ride there (2T6JLMjyYZY), and
  // this cut brings both octaves within 1.4 dB.
  stretches: [
    { stations: ['Embarcadero', 'Montgomery Street'], db: 0, toneDb: -4 },
    { stations: ['Montgomery Street', 'Powell Street'], db: 0, toneDb: -4 },
  ],
  stretchToneHz: 2500,
  stretchToneQ: 0.7,
  // The car's air conditioning gives way under the ride as the train speeds up: the ride recordings already hold
  // it under their roar. [mph, dB] points, straight between them and flat past the ends: standing it is the real
  // standing car; the gain at 20 mph and the loop's absence from 38 mph on bring the 3 to 10 kHz bands closest to the
  // real rides in a passenger car (rickeverything's 847645 at 20, 38, 46 and 51 mph, BHF's Tube at 70).
  hvacDuckDb: [[0, 0], [20, -8], [38, -40]],
  // The platform crowd's loops reach the platform through two high-pass filters here: their low end made the
  // standing car 6 to 8 dB louder at 63 and 125 Hz with the doors open, where the real car is no louder
  // (BHF's ride at 19th and 12th Street).
  crowdHighpassHz: 160,
  crowdRefCount: 100, // the people waiting that mixDb.crowd is the level of
  crowdUnknownCount: 10, // a platform without ridership (or before it is in): a quiet one
  // The crowd heard from inside a car: spread along the platform outside, it comes in only through the open doors (and
  // through the body, ear.platform, when they shut). Fitted to the rides so a weekday rush at Montgomery Street adds about 3 dB to the car when the doors open, and a quiet platform
  // about nothing, as in BHF's Sunday rides. Three door openings (about 8 m2) over the car's absorption give about -8 dB
  // in an empty car and about -11 dB in one full of standing riders, who soak up sound too. Raised by the 0.5 dB the
  // platform crowd was lowered (mixDb.crowd), so the crowd heard in the car stays where the rides put it.
  crowdInCarDb: -12,

  // Reverb per space: decay time (RT60) and how much reverb is mixed in.
  // Assumptions for concrete spaces of these sizes; the open cut and open air are nearly dry.
  reverb: {
    tunnel: { decayS: 1.4, wet: 0.35 },
    box: { decayS: 0.9, wet: 0.3 },
    station: { decayS: 2.4, wet: 0.45 },
    cut: { decayS: 0.4, wet: 0.12 },
    open: { decayS: 0.25, wet: 0.04 },
  },
  // The share of the train announcer's voice that goes into the same reverbs. The speakers are inside the car and
  // the walls outside it, so less than the wheels' share. Judged by measurement, not by ear.
  cabVoiceReverb: 0.4,
};

export const LOOK = {
  // Tunnel-dark background and fog. Tuned by eye on the track model.
  background: 0x05060a,
  fogNearM: 40,
  fogFarM: 700,
  // The headlight is a spot light with physical falloff, in candela, on the nose of the lead car
  // at about the height of the car's headlamps, aimed at the track 40 m ahead. BART
  // publishes no candela figure for the Fleet of the Future's LED headlights. The FRA rule for
  // main-line trains (49 CFR 229.125, https://www.law.cornell.edu/cfr/text/49/229.125) asks a
  // peak of at least 200,000 cd, 3,000 cd at 7.5 degrees off the beam's axis and 400 cd at 20:
  // a narrow beam, hence the 0.2 rad cone, fading from its axis (penumbra 1). The sim's light
  // units are not lux (the tunnels' brightness is set by their baked lamps and the exposure), so
  // the level is matched by eye to the Cab Cam bores (a
  // warm pool on the rails and lining 20 to 60 m ahead): 3,000 here. 200 lit nothing; 6,000 and
  // up burn the lining ahead white. In daylight a real headlight's 125 lux at 40 m is about 1%
  // of an overcast sky's light, so the beam keeps only headlightDaylightShare in the open air.
  headlightCd: 3000,
  headlightColour: 0xfff0d8,
  headlightAngleRad: 0.2,
  headlightPenumbra: 1,
  // A real headlamp also spills a little light to the sides: the Cab Cam shows the lining dimly lit
  // right beside the train, round the warm pool ahead (A0pz_437_bore.png). The share of the beam's
  // level that reaches out to this angle from its axis (trainLights.js), matched to that frame by eye.
  headlightSpill: { share: 0.015, angleRad: 1.1 },
  ...FOTF.look, // headlightHeightM, markerLamp and cabLightAt
  headlightAimAheadM: 40,
  headlightDaylightShare: 0.02,
  // The lamps themselves, as seen from ahead: to an eye or a camera used to the dark they glare with a wide
  // halo, in daylight they do not (Wikimedia Commons 95299349 and 184193187 against 124276981). How many
  // times brighter their lenses are in a tunnel than in the open, by eye: the amber lamp spreads sooner.
  // At 12 and 5 the headlights barely glared and the amber bar looked cream beside a train at North Berkeley
  // at night (Commons 183246417); at 30 and 12 both glare and the bar reads orange.
  // The legacy trains' amber lamp is a bigger, paler box: at 12 it went lilac and flooded the nose, where the real one burns out
  // to a warm pale yellow with an orange rim and lights little round it (Commons 63270466, 16th St Mission 2016).
  // Their headlights are sealed filament lamps: two crisp white discs with an edge, the nose round them in its own shade (the same
  // photo). At 30 the halo hid the lenses and washed out the lower half of the nose.
  // At 6 the lens itself was a flat white disc; at 1.6 its ribs show round a warm white middle, as on car 1212.
  lampsInTheDark: { headlights: 30, legacyHeadlights: 1.6, amber: 12, legacyAmber: 2 },
  headlightGlareColour: 0xffffff, // the glare of the LED lamps is white on those photos, not warm
  // Tail lights: 49 CFR 221.14 (https://www.law.cornell.edu/cfr/text/49/221.14) gives a rear
  // marker 100 to 1,000 cd, red; at the headlight's scale (3,000 for 200,000) that is 1.5 to 15. At 6 the
  // one light between the two lamps lit the coupler and the track like a stage. It dims by day.
  tailLightCd: 2,
  tailLightColour: 0xff2a12,
  tailLightRangeM: 30,
  tailLightStartsM: [1.1, 2.8], // no light nearer than the first and all of it from the second: the coupler stands between
  // Lights for the trains on the other track (trainLights.js): a headlight on each of the two
  // nearest fronts, and one lamp that is red on the nearest tail or amber on the nearest front,
  // within rangeM of the camera.
  otherTrainLights: { fronts: 2, tails: 1, rangeM: 400 },
  // A dim lamp over the operator's console, so the cab reads as more than a
  // silhouette at night or in the dark stretches. Its range keeps it in the cab.
  cabLightCd: 0.5,
  // Near-neutral white. It was a warm 0xffe2c0, which in a tunnel, where the lamp is the cab's
  // only light, turned the grey-white cab tan against its white in daylight. A look choice.
  cabLightColour: 0xfff6ee,
  cabLightRangeM: 4,
  ambient: 0.1, // faint fill so the trackbed and walls show beyond the headlight
  ambientOutside: 2.5, // brighter in the outside view so the train can be inspected
  // How much of its own light a tunnel's lining shows from the cab and from a seat. Past the window of a lit car
  // a tunnel is nearly black: in seven frames of two ride videos (youtu.be/NV9xIf8ax4A at 60, 150, 240 and 600 s,
  // youtu.be/qBJOTvT1N6U at 60, 150 and 240 s) the dark window has 2 to 4% of the light of the car's own wall, with the
  // reflections in it. seatWindows: what the car's windows throw on the lining, as a share of ambientOutside on a wall
  // 1 m away.
  tunnelWalls: { cab: 1, seat: 0.2, seatWindows: 0.06 },
  exposure: 1.15, // with Neutral tone mapping, tuned by eye on the tunnel at s 9400
};

// The lamps and windows seen from afar at night (streetLamps.js). Colours are linear RGB, strengths by eye against the
// photo of West Oakland station named at DAYLIGHT.night. Oakland changed 30,000 of its 38,000 street lamps to LEDs in 2013
// and 2014, and Oakland, Berkeley and San Francisco chose LEDs "on the yellow side of the spectrum" (Earth Island Journal,
// 10 March 2014, https://www.earthisland.org/journal/index.php/articles/entry/led_streetlights_save_energy_but_could_have_some_serious_side_effects/P6).
// So about a quarter at most are still orange sodium.
export const LAMPS_LOOK = {
  lampColour: [1, 0.86, 0.66],
  near: 18, // the glowing face of a lamp whose post is drawn
  kinds: { sodium: [1, 0.52, 0.16], sodiumShare: 0.25, warmWindow: [1, 0.62, 0.3], whiteWindow: [0.95, 0.9, 0.8], window: 0.45 },
  // the light of a point at the edge of the drawn posts, how fast it falls with the distance, and the haze that takes it.
  // It falls slower than in truth, as it does for an eye or a camera that is used to the dark.
  far: { light: 12, fall: 1, hazeM: 9000, seenFlat: 0.16, seenBySlope: 25 }, // seen: the share of them that nothing stands before, on the flat and by the slope it is seen at
};

// Daylight on the open-air stretches (environment.js). Levels set by eye against frames of
// BART's Cab Cam films between Millbrae and Richmond.
export const DAYLIGHT = {
  // The films of the two directions were shot on different days, so each has its own sky, both
  // CC0 from Poly Haven. Northbound (2KqdAlQvj1A) is clear with a wisp of cirrus; southbound has
  // crisp broken cloud.
  // sunU: where the photo's sun is across it, 0 to 1 (measured: its brightest pixel).
  // brightness: of the background only. tint: its blue, which leans to cyan (north) or violet
  // (south) after the grade where the Cab Cam's does not.
  // turn: radians the background is turned on from the sun. The southbound photo's glare covered
  // the half of the sky those trains drive toward; the light still comes from the sun's side.
  skies: {
    north: { url: '/sky/autumn_field_puresky_2k.hdr', sunU: 0.6008, sunUp: 29.1, brightness: 1.4, tint: [1.0, 0.85, 1.06] },
    south: { url: '/sky/kloofendal_48d_partly_cloudy_puresky_2k.hdr', sunU: 0.595, sunUp: 47.9, turn: 3.7, brightness: 1.15, tint: [1.42, 1.42, 1.14] },
  },
  // The skies of a low sun and of dusk, for the times they are needed (skyMix.js): one clear place taken with
  // the sun at 18, 6, 1 and 0 degrees, and one after sunset. CC0 from Poly Haven. sunAt: the sun's height at which
  // the sky is the photo alone. sunU and sunUp: where the photo's own sun is. gain: brings its light to the others'.
  lowSkies: [
    { name: '18', url: '/sky/syferfontein_18d_clear_puresky_1k.hdr', sunAt: 14, sunU: 0.6001, sunUp: 18.5, gain: { background: 1.5, light: 1.3 } },
    { name: '6', url: '/sky/syferfontein_6d_clear_puresky_1k.hdr', sunAt: 6, sunU: 0.5991, sunUp: 5.8, gain: { background: 1.1, light: 1 } },
    { name: '1', url: '/sky/syferfontein_1d_clear_puresky_1k.hdr', sunAt: 0.8, sunU: 0.6001, sunUp: 0.9, gain: { background: 1, light: 0.9 } },
    { name: '0', url: '/sky/syferfontein_0d_clear_puresky_1k.hdr', sunAt: -1.5, sunU: 0.5972, sunUp: 0, gain: { background: 0.75, light: 0.6 } },
    { name: 'dusk', url: '/sky/qwantani_dusk_2_puresky_1k.hdr', sunAt: -5, sunU: 0.5903, sunUp: 0, gain: { background: 0.5, light: 0.4 } },
  ],
  // The sky at night, linear: the dark above and the cities' glow along the horizon. The photo of West Oakland station at
  // 21:41 (https://commons.wikimedia.org/wiki/File:West_Oakland_station_at_night,_October_2011.jpg) has a brown black.
  night: { above: [0.023, 0.02, 0.018], glow: [0.017, 0.0135, 0.0125] },
  // The cities' light that comes back from the sky after dark, on everything out of doors, linear RGB: without it whatever
  // stood away from a street lamp was black, at the airport above all. By eye: bare concrete a little lighter than the sky.
  nightGlow: [1, 0.91, 0.81],
  saloonAtNight: 2.8, // a lit train seen from the dark is this much brighter again, by eye
  skyLightCap: 2, // the photo's sun reaches 160,000; the sky round it stays under 2
  skyLightColour: 0.5, // of the sky's blue, how much reaches the light: at 1, concrete in shade turned as blue as paint
  rampM: 25, // daylight fades out over this much tunnel behind each portal
  skyVisibleM: 600, // open air within this distance can be in view (MODELS.showAheadM)
  skyLight: 1.5, // image-based light from the sky on models that are not baked
  groundLight: [0.22, 0.2, 0.18], // what that light holds below the horizon: sunlit ground, linear RGB
  ambient: 0.15, // the fill light in daylight (the sky does most of it)
  // From a seat, the fill on the car's own surfaces by day, against LOOK.ambientOutside in a tunnel: enough that the
  // saloon is as bright as in a tunnel, the lamps' light being the same, with the windows' light on top.
  // It was 1.8 until: flat light from all sides, which took the shape out of the seats and ceiling.
  carFill: 1.1,
  fillColour: 0xdfe4f0, // the fill light from above (scene.js)
  // How the eye, or the film's camera, gets used to the light (placeLight.js). From the dark the
  // day looks this much brighter, and from the day a tunnel's lining this much darker, then each
  // settles with these time constants. Matched by eye to the Cab Cam, whose exposure takes one to two
  // seconds at a portal. From a lit underground platform the tunnel past its end looks this much darker again:
  // the Cab Cam's stops at Embarcadero, Powell and 12th St show a black mouth with only its first rings and its lamps
  // in view (0.2 of 0.1 to 0.4 tried; the seat's lit car takes the same).
  eye: { dayFromDark: 1.9, tunnelFromDay: 0.4, tunnelFromHall: 0.2, intoDayS: 0.6, intoDarkS: 1.1 },
  // Light bounced up off sunlit ground onto faces that look down (canopy undersides):
  // the fill light's ground colour in daylight, linear RGB, on top of groundLight.
  // At [1.4, 1.15, 1.0] a freeway ramp's underside read (181, 176, 151) at s 24500, where the Cab Cam has (95, 90, 77).
  groundBounce: [0.5, 0.45, 0.4],
  sunColour: 0xfff9f0,
  // On level ground the sun gives about two thirds of the light and the sky a third (the photo
  // itself holds five to one; the shade would go black under the grade).
  sunIntensity: 5.5,
  sunDirection: [-0.8, 0.5, 0.4], // from the west-southwest, 29 degrees up as in the photo (x east, y up, z = -north)
  hazeColour: 0xc4d9ea, // the photo's horizon
  hazeNearM: 80,
  // The far view (assets/sf/far_terrain.glb) reaches 6 km: the hills on the film's horizon (Bernal
  // Heights, Mount Davidson, 2 to 4 km off) stand in haze but stay visible.
  hazeFarM: 9000,
  // The haze lies in the low air: its density falls off with height as exp(-h / hazeScaleM), as an aerosol
  // profile does. 2 km is the boundary layer's top that such profiles take (https://arxiv.org/pdf/2205.04296);
  // lidar measured 2.4 km over Boulder and 2.5 km over Mauna Loa (NOAA GML, 2023,
  // https://gml.noaa.gov/publications/annual_meetings/2023/abstracts/82-230424-A.pdf). From the cab nearly all of
  // the haze stays; from 2.4 km up, looking down, about 60% of it.
  hazeScaleM: 2000,
};

/**
 * Make the player's train this many cars long: its length, its cars and the train the announcements describe.
 * Called once a trip is chosen, before its track, run and train are made (game.js); anything else falls back to 8.
 * @param {number | string | null | undefined} n
 */
export function setCars(n) {
  const cars = Number(n);
  const fits = Number.isInteger(cars) && cars >= CAR_COUNTS.min && cars <= CAR_COUNTS.max;
  const count = fits ? cars : CAR_COUNTS.default;
  CAR.count = count;
  TRAIN.lengthM = consistLength(count);
  AUDIO.service.cars = count;
}

/** Drive by these figures from now on: the physics (train.js) and the automatic train operation (ato.js) read TRAIN and ATC. */
function driveBy(performance) {
  Object.assign(TRAIN, drivingOf(performance));
  Object.assign(ATC, { regulateBelow: performance.atoBelowCommandMph * MPH, brakeRate: performance.atoBrakeMph * MPH, runsAtMost: performance.atoTopMph * MPH });
}

/**
 * What `run` returns, worked out as a train of this kind drives, whichever the player has: for the other trains' legs.
 * `run` must finish at once, not in a promise, since the player's own figures are back when it returns.
 * @param {string} kind an id of trains.js
 */
export function drivenAs(kind, run) {
  const [train, atc] = [{ ...TRAIN }, { ...ATC }];
  driveBy(TRAINS[kind].performance);
  try {
    return run();
  } finally {
    Object.assign(TRAIN, train);
    Object.assign(ATC, atc);
  }
}

const SOUND_LEVELS = { mixDb: AUDIO.mixDb, speechDuckDb: AUDIO.speechDuckDb, openAirInsideDb: AUDIO.openAirInsideDb, doorsClosingLeadS: AUDIO.doorsClosingLeadS, stretches: AUDIO.stretches }; // what a train's own table may change

/**
 * Make the player's train the one with this id (trains.js), or the Fleet of the Future for anything else: its cars, how it
 * drives, its doors and its lamps. Called where setCars is, before anything of the trip is made.
 * @param {string | null | undefined} id
 */
export function setTrain(id) {
  const chosen = trainId(id);
  const { car, performance, doors, ride, look, sound } = TRAINS[chosen];
  Object.assign(CAR, { train: familyOf(chosen), kind: chosen }, car);
  Object.assign(CAB, eyeOf(car.eye));
  driveBy(performance);
  Object.assign(STOP, doors);
  Object.assign(RIDE, ride);
  Object.assign(LOOK, look);
  Object.assign(AUDIO, SOUND_LEVELS, sound.levels, { mixDb: { ...SOUND_LEVELS.mixDb, ...sound.levels.mixDb } });
  setCars(CAR.count);
}
