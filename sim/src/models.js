// The track, tunnel and station models listed in assets/sf/models.json, loaded
// as they are (they are built in the track's frame) and shown near the train.
//
// models.json is written by pipeline/build_models_index.py:
//   { "models": [ { "url": "sf/track.glb", "kind": "track" },
//                 { "url": "sf/stations/montgomery.glb", "kind": "station",
//                   "name": "Montgomery St", "s0": 9540, "s1": 9790 } ] }
// A file with s0 and s1 is fetched when the train gets near; one without is
// fetched at the start. Inside a file, any object whose glTF extras give s0
// and s1 (track_s00500_s00750, tunnel_..., station_...) is shown only while it
// is within MODELS.showAheadM ahead of or MODELS.showBehindM behind the train; open-air
// scenery from farther (MODELS.sceneryM, treesM).
// A file with s0 and s1 is freed again once the train is MODELS.unloadBehindM
// past its end, so a run through eight stations does not keep all eight in memory.
import { ShaderChunk } from 'three';
import { addGroundDetail } from './groundDetail.js';
import { addBuiltWear, builtSurface } from './builtWear.js';
import { addWallWear } from './wallWear.js';
import { addLawns } from './lawns.js';
import { addWaterSurface } from './waterSurface.js';
import { lightWindows } from './litWindows.js';
import { FAR_WORLD_M, MODELS, TRAIN } from './config.js';
import { DETAIL } from './qualityLevels.js';
import { NOT_WANTED } from './scene.js';
import { addStationGrain } from './stationGrain.js';
import { changeWithAngle } from './glassTiles.js';
import { bakedLightAsLightMap, closePictures } from './textures.js';
import { emptyOnceSent } from './freeArrays.js';
import { skySheetsFromBelow } from './skySheets.js';
import { drawAsDecal, oneShadowDraw, shadowsByKind } from './sunShadows.js';
import { splitByPlace } from './splitByPlace.js';
import { joinByMaterial, showJoined } from './mergeByMaterial.js';
import { findTrees, showTreeLevels } from './treeLevels.js';
import { keepMarks, lightAs } from './placeLight.js';
import { useCoverMap } from './coverMap.js';
import { fetchAsset } from './fetchAsset.js';
import { OUTDOOR_KINDS } from './tripStart.js';
import { lightPlatesAsWall } from './wallPlates.js';
import { moveEscalatorSteps } from './escalatorSteps.js';

const PREPARE_SHARE = 0.25; // of the loading bar's share for a file, see request()
// A file whose fetch failed (a dropped connection, a server restart) is asked for again after
// RETRY_FIRST_MS, then twice as long after each further failure, up to RETRY_MAX_MS.
const RETRY_FIRST_MS = 1_000; // 30 m at 70 mph; ten seconds left 300 m of empty line
const RETRY_MAX_MS = 16_000;

/** The model list. Without one, or without any track in it, the player would drive through an empty world: the error shows the "could not start" page instead. */
export async function loadModelIndex() {
  const response = await fetchAsset(MODELS.indexUrl);
  if (!response.ok) throw new Error(`${MODELS.indexUrl} did not load: ${response.status}`);
  const index = await response.json().catch(() => null); // a page in its place, from a host that answers every address with one
  const models = Array.isArray(index?.models) ? index.models.filter((m) => typeof m?.url === 'string') : [];
  if (!models.some((m) => m.kind === 'track')) throw new Error(`${MODELS.indexUrl} did not load: there is no track in it`);
  return models;
}

const hasRange = (o) => Number.isFinite(o?.s0) && Number.isFinite(o?.s1);

const meshMaterials = (root) => {
  const materials = new Set();
  root.traverse((o) => o.isMesh && [o.material].flat().forEach((m) => materials.add(m)));
  return materials;
};

/** Scale the baked light of every material in a model once (materials are shared between meshes). */
function scaleLight(root, emissive) {
  if (emissive === 1) return;
  for (const material of meshMaterials(root)) {
    if ('emissiveIntensity' in material) material.emissiveIntensity *= emissive;
    if (material.lightMap) material.lightMapIntensity *= emissive;
  }
}

const FULL_SHOW_AHEAD_M = MODELS.showAheadM; // before the Model distance setting turns it down
// The files cars drive on. No traffic shows until those round the train do, or it would hang in the air.
const ROADS = /\/(freeway_(?!signs)|ground_red\/near_|west_oakland_s|above_ground\.glb|roads_inner_)/;
// What can move the outside camera in the open air (cameras.js): the ground itself, not the roofs painted
// with the same photo, and what a train runs inside: a station, a tunnel and the wall round its mouth.
const GROUND = /^(red_ground_near_s-?\d|red_ground_far_|far_ground|ag_ortho|oa_bank)/;
const ROOFTOPS = /buildings/;
const TREES = /trees\.?\d*$/; // blender/build_open_air.py names them so; GLTFLoader drops the dot

// The kinds whose paint MODELS.paintGain is for. The track's open-air pieces have their own materials ("..._open").
const PAINTED_KINDS = new Set(['above_ground', 'terrain', 'track']);

// The kinds whose big meshes are cut up by place (splitByPlace.js). Track comes in short pieces already.
const SPLIT_KINDS = new Set(['above_ground', 'terrain']);
const SLICE_MS_LOADING = 10; // a frame's share of such work behind the loading screen, whose bar moves every frame
// What the player drives through. A drive waits for it where the scenery may come later: its first view is tried this many
// times before the loading bar goes on without it, and as often before the train goes on after a lost graphics context.
const LINE_KINDS = new Set(['track', 'tunnel', 'station']);
const LINE_TRIES = 3;
const RESTORE_AT_ONCE = 2; // files fetched together after a lost graphics context, nearest first
// Of files as near, these first: what the camera stands in. Line-wide files (water, freeways, mileposts) are 0 m away everywhere.
const RESTORE_FIRST = { station: 0, tunnel: 1, track: 2 };
// While driving: a frame's work is shared by all that are on their way, so with all of them asked for at once the nearest came in
// with the farthest. This many keep a frame's share and a slow line busy.
const DRIVE_AT_ONCE = 8;
const BEHIND_AS_FAR = 2; // what lies behind the train counts as this many times as far
const restoreRank = (file) => RESTORE_FIRST[file.entry.kind] ?? 3;

// The face of a tunnel mouth stands outside its tunnel (blender/tunnel_materials.py headwall_material).
const DAYLIT = /^tunnel_headwall/;
// The blue lamps and telephone boxes past a platform's end stand in the platform's light, on walls that keep it. The tunnel's
// dimming to an eye on the platform (config.js tunnelFromHall) left them black there.
const BY_PLATFORM = /^blue_light_station$/;
// What an underground station shows to the street, such as San Bruno's hall, stands in the open air though the line counts as
// a tunnel there (blender/station_modelling.py street_copy).
const STREET_SIDE = /_street(\.\d+)?$/;
// The other lines' tracks north of MacArthur, over and beside our tunnel's roof. Daylight goes by how far a point lies past a
// mouth, whatever its height, so they lay pitch black in full sun.
const OVER_TUNNEL = /track_red_corridor_(01|10|11|12)\.glb/;

/** Let a model with its own baked light take only a share of the sun and the sky (textures.js BAKED_SUN, SKY_SHARE). */
export function dimDaylight(root, sun, sky) {
  if (sun === undefined && sky === undefined) return;
  for (const material of meshMaterials(root)) {
    if (DAYLIT.test(material.name) || STREET_SIDE.test(material.name)) continue;
    material.defines = { ...material.defines };
    if (sun !== undefined) material.defines.BAKED_SUN = sun.toFixed(2);
    if (sky !== undefined) material.defines.SKY_SHARE = sky.toFixed(2);
    material.needsUpdate = true;
  }
}

// The stations whose baked light holds the sky's, with the share that is their lamps' (ASSUMED until the two are baked apart),
// and the materials that stand for daylight behind a window or an opening.
const BAKED_SKY = [[/balboa_park/, 0.3], [/glen_park|san_bruno|south_san_francisco|international_airport/, 0.55]];
// A closed hall in the open air: no sun lands on what is inside it (sfoHall.js).
const ROOFED = /international_airport/;
// The open-air track deck runs on into that hall, and the sky lit its edge there: a pale blue wall under the platform.
// So does the track. Neither has the hall's lamps baked into it, as the station has, so they are lit in the shader.
const RUNS_INTO_HALL = /(aerial|track)_red_s-15648/;
export const lampLitInHall = (url) => RUNS_INTO_HALL.test(url);
export const underHallRoof = (url) => ROOFED.test(url) || lampLitInHall(url);
// The closed halls under two aerial stations: these materials are nowhere else in them.
const HALL_BELOW = /red_(macarthur|richmond)/;
const IN_HALL = /^stn_(ma_hall_floor|ri_hall_|hall_(floor|wall|ceiling|granite))/;
const DAY_PANES = /^stn_(sfo_(window|pane|daylight)|sb_sky|window_blue|as_window|nb_daylight|ss_glazing|ss_panel|(skylight|sb_panes)(\.|$))/;
// Panes and window frames whose baked light is nearly all the sky's, with the share left at night (ASSUMED).
const BAKED_PANES = /^stn_(as_reveal|ss_glazing|ss_panel)/;
const PANES_AT_NIGHT = 0.12;

/** Let a station's baked daylight follow the hour (dayTime.js). */
export function followTheDay(root, url) {
  const lamps = BAKED_SKY.find(([name]) => name.test(url))?.[1];
  for (const material of meshMaterials(root)) {
    if (DAY_PANES.test(material.name)) lightAs([material], 'DAY_GLOW');
    const share = BAKED_PANES.test(material.name) ? PANES_AT_NIGHT : lamps;
    if (share === undefined || !material.lightMap) continue;
    material.defines = { ...material.defines, BAKED_DAY: share.toFixed(2) };
    material.needsUpdate = true;
  }
}

const ROAD_PAINT = /^(street_paint|lineside_line)/; // lines on roads and car parks

/** Bring the open-air scenery's painted colours to the daylight's level, once (MODELS.paintGain). */
export function gainPaint(root, gains = MODELS.paintGain) {
  // Street paint lies a few centimetres over the ground: drawn as a decal, it never flickers through it.
  root.traverse((o) => o.isMesh && [o.material].flat().some((m) => ROAD_PAINT.test(m.name)) && drawAsDecal(o));
  for (const material of meshMaterials(root)) {
    // The asphalt and kerbs under that paint lie 7 cm over the ground (pipeline/street_surfaces.py).
    if (material.name.startsWith('red_ground_near_street')) Object.assign(material, { polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1 });
    const gain = gains.find(([name]) => name.test(material.name))?.[1];
    if (!gain || !material.color) continue;
    material.color.setRGB(material.color.r * gain[0], material.color.g * gain[1], material.color.b * gain[2]);
  }
}

// Under way the far world comes this many files at a time, so that it never holds up the track and the stations.
const FAR_WORLD_AT_ONCE = 2;
// A bin is let go this far past its reach, so that it is not freed and fetched again in turns.
const FAR_WORLD_KEEP_M = 1000;
const BY_EYE_M = 60; // a small thing this near the camera is drawn whole, however far off the train is

// Cut-out leaves and ivy (glTF alphaMode MASK, cut at 0.5). A far crown's mipmaps average each
// leaf with the gaps round it, so at 0.5 the crowns thinned to bare twigs past about 40 m.
// Cut lower, and let the 4x MSAA of the grade's buffer (grade.js) smooth the edge.
const CUTOUT_ALPHA = 0.3;
// The sun that comes through to a crown's shaded side, as a share of what its lit side throws back. One leaf
// passes about 0.7 (Jacquemoud and Baret 1990, PROSPECT), but a crown is many leaves deep: at 0.7 its two
// sides were about as bright and it read as a flat cut-out, and at 0.15 the shaded side was nearly black. ASSUMED 0.35.
const LEAF_GLOW = 0.35;

/** Cut-out materials keep their coverage at a distance and get smooth edges (see CUTOUT_ALPHA); leaves let the sun through (textures.js). */
export function softCutouts(root) {
  for (const material of meshMaterials(root)) {
    if (!(material.alphaTest > 0)) continue;
    material.alphaTest = Math.min(material.alphaTest, CUTOUT_ALPHA);
    material.alphaToCoverage = true;
    if (/leaf/.test(material.name)) material.defines = { ...material.defines, LEAF_GLOW: LEAF_GLOW.toFixed(2) };
  }
}

/**
 * A station's floor decals (door marks, Embarcadero and Glen Park) lie 1 to 2 mm over the floor, which the web copy's rounding can
 * press into the floor's plane (pipeline/check_flicker.py: 4.3 m2 a piece at Embarcadero).
 * In the tunnel kit the dirt marks lie on the cable runs (about 450 m2 over the line's tunnels), and a coloured lamp's
 * glow lies on the wall. Drawn as if nearer, they never flicker. The lamps themselves are not: at a flat angle those of the
 * southbound box came through the wall it shares with ours, as rows of white dots, and where a tube meets its housing
 * it hides the place itself.
 *
 * The plates of the San Francisco stations' name signs and of the white signs at 12th and 19th Street lie in their wall's
 * or case's plane the same way (about 2 m2 a sign), but letters stand 3 mm in front of them. Drawn as if nearer,
 * by an amount that grows with the angle, a plate covered its own letters and read blank. A plate is moved
 * outward for real instead, by PLATE_LIFT_M: more than the web copy's 0.6 mm rounding, less than the letters.
 */
const DECALS = /^(stn_decal_|tunnel_(lamp_glow|decals))/;
const SIGN_PLATES = /^stn_(name_sign|sign_white)/;
/**
 * The glow round a blue tunnel lamp is a card 0.84 m across, made for a driver who sees it from far down the line. To a camera
 * beside the track it was a flat blue patch over the pipes and the lamp's box. Nearer than HALO_WHOLE_M it now draws in and thins
 * out, down to HALO_NEAR of its strength, so the lamp's own glass stays the brightest thing. From 6 m to 2 m it goes out: by then
 * it was a speck beside the glass.
 */
const HALO = /^tunnel_lamp_glow_blue_halo/;
const HALO_WHOLE_M = 60;
const HALO_NEAR = 0.35;
const HALO_SHRINK = 0.5; // how the glow's width goes with the distance: 0 keeps its size in the tunnel, 1 its size on the screen
ShaderChunk.emissivemap_fragment += `
#if defined( LAMP_HALO ) && defined( USE_MAP )
	float haloAway = min( length( vViewPosition ) / float( HALO_WHOLE_M ), 1.0 );
	vec4 haloLight = texture2D( map, clamp( 0.5 + ( vMapUv - 0.5 ) * pow( haloAway, - float( HALO_SHRINK ) ), 0.0, 1.0 ) );
	diffuseColor.a = opacity * haloLight.a * mix( float( HALO_NEAR ), 1.0, haloAway ) * smoothstep( 2.0, 6.0, length( vViewPosition ) );
	totalEmissiveRadiance = emissive * haloLight.rgb;
#endif
`;
/** A lamp's light on the wall is a card too. Along the wall, almost edge on, it was a thin blue line, so it fades out there. */
const WALL_GLOW = /^tunnel_lamp_glow_(blue|amber)$/;
ShaderChunk.emissivemap_fragment += `
#ifdef WALL_GLOW
	diffuseColor.a *= smoothstep( 0.02, 0.08, abs( dot( normal, normalize( vViewPosition ) ) ) );
#endif
`;
const TIES = /(^|_)ties?(?![a-z])/;
/** Far ahead a crosstie is finer than a pixel, and its dark side broke into wavy bands. There the ties sink into the ballast, which they stand 3 to 5 cm over. */
const TIE_SINK_M = 0.08;
const PLATE_LIFT_M = 0.0015;
/**
 * A sign's self-lit letters came out about twice as bright as the screen's white. The edge smoothing averages before the
 * tone mapping, so a pixel a letter covered by a quarter was nearly white already and the edges showed as stairs.
 * Held at this brightness the letters still end up white, and their edges get the tones between.
 */
const LETTERS = /^stn_(way_|name_sign|sign_(white|lettering)|board_symbols|hall_letters|[a-z]{2,3}_ink_light|(sfo|ss|nb|sb|as|ma)_signs?\b)/;
const LETTER_MOST = 0.9;
ShaderChunk.opaque_fragment += `
#ifdef LETTER_MOST
	gl_FragColor.rgb *= min( 1.0, float( LETTER_MOST ) / max( 0.001, max( gl_FragColor.r, max( gl_FragColor.g, gl_FragColor.b ) ) ) );
#endif
`;
ShaderChunk.project_vertex += `
#if defined( PLATE_LIFT_M ) && defined( STANDARD )
	mvPosition.xyz += normalize( transformedNormal ) * PLATE_LIFT_M;
	gl_Position = projectionMatrix * mvPosition;
#endif
`;
ShaderChunk.project_vertex += `
#ifdef TIE_SINK_M
	vec3 tieUp = viewMatrix[ 1 ].xyz; // up in the world, as the camera has it
	float tieBelowM = max( - dot( mvPosition.xyz, tieUp ), 0.5 ); // under the camera
	// Seen along the track, a tie and its gap are about 7 pixels high where distance squared over height is 150 m, and 2.6 at 400,
	// where the ties are level with the ballast.
	mvPosition.xyz -= tieUp * TIE_SINK_M * clamp( ( dot( mvPosition.xyz, mvPosition.xyz ) / tieBelowM - 150.0 ) / 650.0, 0.0, 1.0 );
	gl_Position = projectionMatrix * mvPosition;
#endif
`;
/**
 * Light draws the tracks without the wear that blends them (builtWear.js), so the ties ended in a line across the track where
 * the ballast covers them, with paler gravel beyond. By there they have the colour the ballast has from afar, with
 * paintGain, and face up as it does: a tie's side toward the train is darker than the gravel. It starts some 10 m ahead: over a shorter way it showed as a line itself.
 */
const TIE_GONE = `smoothstep( 30.0, 250.0, dot( vViewPosition, vViewPosition ) / max( dot( vViewPosition, viewMatrix[ 1 ].xyz ), 0.5 ) )`;
ShaderChunk.color_fragment += `
#ifdef TIE_FADE
	diffuseColor.rgb = mix( diffuseColor.rgb, vec3( 0.256, 0.196, 0.160 ), ${TIE_GONE} );
#endif
`;
ShaderChunk.normal_fragment_maps += `
#ifdef TIE_FADE
	normal = normalize( mix( normal, viewMatrix[ 1 ].xyz, ${TIE_GONE} ) );
#endif
`;
export function liftDecals(root) {
  for (const material of meshMaterials(root)) {
    if (HALO.test(material.name)) material.defines = { ...material.defines, LAMP_HALO: '', HALO_WHOLE_M, HALO_NEAR, HALO_SHRINK };
    if (WALL_GLOW.test(material.name)) material.defines = { ...material.defines, WALL_GLOW: '' };
    if (SIGN_PLATES.test(material.name)) material.defines = { ...material.defines, PLATE_LIFT_M };
    if (LETTERS.test(material.name)) material.defines = { ...material.defines, LETTER_MOST };
    if (TIES.test(material.name)) material.defines = { ...material.defines, TIE_SINK_M, ...(!DETAIL.wear && { TIE_FADE: '' }) };
    if (DECALS.test(material.name)) Object.assign(material, { polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
  }
}

// Ground photos and track textures are seen at a grazing angle, where plain mipmapping smears
// them along the track. Up to 16 samples (DETAIL.sharpness); three.js caps this at the GPU's maximum.
/** Every texture in a model stays sharp at a grazing angle. */
function sharpTextures(root) {
  for (const material of meshMaterials(root)) {
    for (const value of Object.values(material)) if (value?.isTexture) value.anisotropy = DETAIL.sharpness;
  }
}

/**
 * Scenery never moves, so its place in the world is worked out once. three.js otherwise goes through every
 * object of every loaded model on every frame, about 5,000 at a downtown station.
 * @param {import('three').Object3D} root
 */
export function holdStill(root) {
  root.updateMatrixWorld(true);
  root.updateMatrixWorld = () => {};
}

/** Whether the piece of a file that starts at s0 is drawn now. Allocates nothing. */
function isDrawn(file, s0) {
  if (!file?.root) return false;
  for (const { object, trees } of file.pieces) if (!trees && object.visible && Math.abs(object.userData.s0 - s0) < 0.01) return true;
  return false;
}

// From the cab and the low views the plain stand-ins fill nothing one can see. They are drawn once the camera is higher
// over the track than the first, until it is lower than the second, so that they do not go on and off between the two.
const STAND_INS_FROM_M = 15;
const STAND_INS_UNTIL_M = 12;
/** Whether the stretch s0 to s1 lies within reach of x, the way the line is driven (dir). Allocates nothing: it runs for every piece on every frame. */
const BORES = /\/tunnels\/(tunnel_(?!seams)|transbay_tube)/; // the tunnels themselves, without their signs and lamps
/**
 * One of each is fetched early, wherever on the trip it stands, and let go again: the shaders it needs stay built (keepPrograms.js).
 * On a first ride that began in the open air, the 18 shaders of the first tunnel and the first underground station held a
 * frame each as the train came to them. Now that falls while it still stands at its first platform.
 */
const READY_EARLY = [({ url }) => BORES.test(url), ({ kind }) => kind === 'station']; // a station in the open air is of the kind above_ground

const reaches = (s0, s1, x, dir, ahead, behind) => (dir > 0 ? s1 > x - behind && s0 < x + ahead : s1 > x - ahead && s0 < x + behind);

/**
 * @param {import('three').Scene} scene
 * @param {{url: string, kind?: string, s0?: number, s1?: number}[]} entries
 * @param {(entry: object, error: Error) => void} onError
 * @param {(entry: object) => {progress(loaded: number, total: number): void, done(): void, fail(error: Error): void}} [track]
 *   optional: called when a file starts loading, for the loading screen (ui/loading.js)
 * @param {(root: import('three').Object3D, onProgress?: (done: number, total: number) => void, sliceMs?: number) => Promise<void>} [prepare]
 *   optional: gets a loaded model ready to draw before it comes into view (scene.js), sliceMs of it a frame
 * @param {(url: string, onProgress: (event: ProgressEvent) => void, sliceMs: number | undefined, isWanted: () => boolean) => Promise<import('three').Object3D>} load
 *   fetches and parses one file: the game's own (game.js), or a test's
 * @param {(root: import('three').Object3D, sliceMs?: number) => Promise<unknown>} [dress]
 *   optional: the last changes to a model before it joins the scene (platformSigns.js), sliceMs of them a frame
 */
export function createModels(scene, entries, onError, track, prepare, load, dress) {
  // pieces: the objects with s0 and s1 in their extras, shown only near the train, and whether each is trees.
  // failures and retryAt (Date.now() ms): a file whose fetch failed waits until then to be asked for again.
  // task: its part of the loading bar, until it has ended. A load dropped by fetchAgain leaves it to the one that replaces it.
  // ready: its pictures are on the graphics card in full (prepare). Scenery waits for that before it is drawn.
  const files = entries.map((entry) => ({ entry, isRoad: ROADS.test(entry.url), requested: false, ready: false, early: false, passed: false, ticket: null, task: null, root: null, pieces: [], standIns: [], trees: [], ground: [], failures: 0, retryAt: 0 }));
  const byUrl = new Map(files.map((file) => [file.entry.url, file]));
  let loaded = 0;
  let toReadyEarly = READY_EARLY;
  const nearby = []; // reused by obstacles(), and the next by ground() each frame
  const groundNear = [];
  // When each file was asked for, ready to draw and freed (performance.now() ms), for the
  // browser checks that look for late loads and pop-in (scripts/); a few hundred rows a run.
  const timeline = [];
  const mark = (file, event) => timeline.push({ url: file.entry.url, s0: file.entry.s0, s1: file.entry.s1, event, t: performance.now() });

  /**
   * Whether a load goes on. One that fetchAgain dropped does not, nor one whose place the train has left before it came
   * in: at 40 times speed those piled up by the hundred, with gigabytes of decoded pictures. Its pictures, which
   * shareTextures counted, are closed, and the file is asked for again when the train comes back.
   */
  function goesOn(file, ticket, root) {
    if (file.ticket === ticket && !file.passed) return true;
    closePictures(root);
    root.traverse((o) => o.isMesh && o.geometry.dispose()); // or escalatorSteps.js would hold a dropped station's moving steps
    if (file.ticket === ticket) giveUp(file);
    return false;
  }

  function giveUp(file) {
    mark(file, 'unload');
    Object.assign(file, { ticket: null, requested: false, pieces: [], standIns: [], trees: [], ground: [] });
  }

  function request(file, hurry) {
    const ticket = {}; // a load whose ticket is gone was dropped by fetchAgain, and is thrown away when it comes
    file.ticket = ticket;
    file.requested = true;
    file.ready = false;
    file.passed = false;
    mark(file, 'request');
    file.task ??= track?.(file.entry) ?? null;
    const { task } = file;
    const sliceMs = hurry ? SLICE_MS_LOADING : undefined;
    // The loading bar counts the download, then getting the model ready to draw
    // (prepare in scene.js) as PREPARE_SHARE more of the file's bytes.
    let bytes = 0;
    load(`/${file.entry.url}`, (event) => {
      bytes = event.total || event.loaded;
      task?.progress(event.loaded, bytes * (1 + PREPARE_SHARE));
    }, sliceMs, () => file.ticket === ticket && !file.passed)
      .then(async (root) => {
        if (!goesOn(file, ticket, root)) return;
        bakedLightAsLightMap(root);
        await lightPlatesAsWall(root, sliceMs); // the name plates on a station's walls, lit as their wall
        if (!goesOn(file, ticket, root)) return;
        scaleLight(root, MODELS.emissiveScale[file.entry.kind] ?? 1);
        dimDaylight(root, MODELS.sunLight[file.entry.kind], MODELS.skyLight[file.entry.kind]);
        if (underHallRoof(file.entry.url)) lightAs(meshMaterials(root), 'ROOFED');
        if (lampLitInHall(file.entry.url)) lightAs(meshMaterials(root), 'HALL_LIT');
        if (file.entry.kind === 'station' || /stations\//.test(file.entry.url)) {
          followTheDay(root, file.entry.url);
          if (HALL_BELOW.test(file.entry.url)) lightAs([...meshMaterials(root)].filter((m) => IN_HALL.test(m.name)), 'IN_HALL');
          let covered = ROOFED.test(file.entry.url);
          root.traverse((o) => { covered ||= Boolean(o.isMesh && o.geometry.attributes._cover); });
          if (covered) keepMarks(meshMaterials(root));
          const outer = [...meshMaterials(root)].filter((m) => STREET_SIDE.test(m.name) && builtSurface(m.name));
          addBuiltWear(outer); // a long wall outdoors wears like the line's: the station's picture repeats every 4 m, which showed as clouds in rows
          addStationGrain([...meshMaterials(root)].filter((m) => !outer.includes(m))); // wear on the station's surfaces
          changeWithAngle(meshMaterials(root)); // South San Francisco's glass tile pictures
        }
        lightAs([...meshMaterials(root)].filter((m) => OUTDOOR_KINDS.has(file.entry.kind) || OVER_TUNNEL.test(file.entry.url) || STREET_SIDE.test(m.name) || DAYLIT.test(m.name)), 'OUTDOORS');
        if (file.entry.kind === 'tunnel') lightAs([...meshMaterials(root)].filter((m) => !DAYLIT.test(m.name)), 'TUNNEL');
        lightAs([...meshMaterials(root)].filter((m) => BY_PLATFORM.test(m.name)), 'BY_PLATFORM');
        if (file.entry.kind === 'station') lightAs([...meshMaterials(root)].filter((m) => m.defines?.OUTDOORS === undefined), 'CLOSED_STATION'); // dry in the rain (placeLight.js)
        root.traverse((o) => o.isMesh && o.geometry.attributes._cover && lightAs([o.material].flat(), 'SKY_COVER')); // under a deck
        if (file.entry.kind === 'tunnel') addBuiltWear([...meshMaterials(root)].filter((m) => DAYLIT.test(m.name)));
        if (PAINTED_KINDS.has(file.entry.kind)) {
          gainPaint(root);
          addGroundDetail(meshMaterials(root));
          addBuiltWear(meshMaterials(root)); // after the ground detail, which it lies over or under
          addWaterSurface(meshMaterials(root));
          addWallWear(meshMaterials(root));
          addLawns(meshMaterials(root));
          lightWindows(meshMaterials(root)); // last, as it reads the panes' own colour
        }
        // an open-air station's sky cover from its roof map; after the steps above, as not all of them keep an earlier onBeforeCompile.
        // Its see-through parts keep the frame's cover and wet marks, as under a roof (keepMarks).
        if (file.entry.kind === 'above_ground' && /stations\//.test(file.entry.url)) {
          useCoverMap(meshMaterials(root));
          keepMarks(meshMaterials(root));
        }
        softCutouts(root);
        liftDecals(root);
        shadowsByKind(root, file.entry.kind);
        sharpTextures(root);
        if (file.entry.kind === 'above_ground') file.trees = findTrees(root);
        if (SPLIT_KINDS.has(file.entry.kind)) await splitByPlace(root, sliceMs);
        if (!goesOn(file, ticket, root)) return; // while it was being split
        // A plain stand-in for a piece of a near model (its extras say which), drawn wherever that one is not.
        root.traverse((o) => o.userData.standsFor && file.standIns.push({ object: o, real: byUrl.get(o.userData.standsFor), s0: o.userData.s0 }));
        root.traverse((o) => hasRange(o.userData) && !o.userData.standsFor && file.pieces.push({ object: o, trees: file.entry.kind === 'above_ground' && TREES.test(o.name) }));
        root.traverse((o) => {
          if (!o.isMesh) return;
          const named = (what) => [o.material].flat().some((m) => what.test(m.name));
          if (named(GROUND) && !ROOFTOPS.test(`${o.name} ${o.parent.name}`)) file.ground.push(o);
        });
        await oneShadowDraw(root, sliceMs); // after splitByPlace, whose parts keep their own draws
        if (!goesOn(file, ticket, root)) return;
        // after the shadows are joined: a piece that carries moving steps would no longer be joined (sunShadows.js castsPlain)
        if (file.entry.kind === 'station' || /stations\//.test(file.entry.url)) await moveEscalatorSteps(root, sliceMs);
        if (!goesOn(file, ticket, root)) return;
        const joined = await joinByMaterial(root, new Set(file.ground), sliceMs); // after oneShadowDraw, whose copies stay as they are, and after the moving steps are cut from their treads
        if (!goesOn(file, ticket, root)) return;
        await emptyOnceSent(root, { ground: file.ground, joined }, sliceMs); // the last step before anything is sent
        if (!goesOn(file, ticket, root)) return;
        await dress?.(root, sliceMs).catch((error) => console.error(`${file.entry.url} could not be dressed`, error)); // it comes in all the same
        if (!goesOn(file, ticket, root)) return;
        file.joined = joined;
        scene.add(root);
        skySheetsFromBelow(root);
        holdStill(root);
        file.root = root;
        file.failures = 0;
        loaded += 1;
        // The loading screen waits for this too, so nothing is uploaded or compiled once the run starts.
        await prepare?.(root, (done, total) => task?.progress(bytes * (1 + (PREPARE_SHARE * done) / total), bytes * (1 + PREPARE_SHARE)), sliceMs)
          .then(() => closePictures(root))
          .catch((error) => console.error(`${file.entry.url} could not be prepared ahead`, error));
        if (file.root === root) { // and not a copy the train left behind while it was being made ready
          Object.assign(file, { ready: true, early: false });
          toReadyEarly = toReadyEarly.filter((sort) => !sort(file.entry));
        }
        if (file.ticket !== ticket) return; // dropped by fetchAgain while it was being made ready
        file.task = null;
        task?.done();
        mark(file, 'ready');
      })
      .catch((error) => {
        if (file.ticket !== ticket) return;
        if (error === NOT_WANTED) return giveUp(file);
        file.requested = false;
        file.retryAt = Date.now() + Math.min(RETRY_FIRST_MS * 2 ** file.failures, RETRY_MAX_MS);
        file.failures += 1;
        if (!isOwed(file)) {
          file.task = null;
          task?.fail(error);
        }
        if (file.failures === 1) onError(file.entry, error);
      });
  }

  /** Whether a file that failed is waited for still. */
  const isOwed = (file) => file.failures > 0 && file.failures < LINE_TRIES && LINE_KINDS.has(file.entry.kind);

  /** Free a file's GPU and CPU memory once the train has left it behind (a station is about 200 MB of textures). */
  function unload(file) {
    mark(file, 'unload');
    scene.remove(file.root);
    file.root.userData.probe?.dispose(); // a station's reflection probe (stationProbe.js)
    file.root.userData.lower?.probe.dispose();
    file.root.traverse((o) => {
      if (!o.isMesh) return;
      o.geometry.dispose();
      if (o.isInstancedMesh) o.dispose(); // the list of where its copies stand
      for (const material of [o.material].flat()) {
        if (material.userData.shared) continue; // drawn in every station (platformSigns.js): kept, or it would compile again
        for (const value of Object.values(material)) if (value?.isTexture) value.dispose();
        material.dispose();
      }
    });
    Object.assign(file, { requested: false, ready: false, root: null, pieces: [], standIns: [], trees: [], ground: [], joined: null }); // joined: its geometry would stay in memory
    loaded -= 1;
  }

  /** Ask for the nearest file ahead of each sort in READY_EARLY that has not been made ready yet. */
  function readyEarly(s, dir, now) {
    for (const sort of toReadyEarly) {
      const ahead = files.filter(({ entry }) => sort(entry) && (dir > 0 ? entry.s0 > s : entry.s1 < s));
      if (ahead.some((file) => file.requested)) continue; // on its way
      ahead.sort((a, b) => awayFrom(a, s, s) - awayFrom(b, s, s));
      if (!ahead.length) toReadyEarly = toReadyEarly.filter((other) => other !== sort); // none on this trip
      if (!ahead.length || now < ahead[0].retryAt) continue;
      ahead[0].early = true;
      request(ahead[0], false);
    }
  }

  let lost = false; // between letGo() and fetchAgain(): nothing is asked for

  /** Every model goes, one still on its way too: it would hold up the files nearer the camera, and its pictures would go up late. */
  function dropAll() {
    toReadyEarly = READY_EARLY; // the shaders went too
    for (const file of files) {
      Object.assign(file, { ticket: null, failures: 0, retryAt: 0, early: false });
      if (file.root) unload(file);
      else Object.assign(file, { requested: false, pieces: [], standIns: [], trees: [], ground: [] });
    }
  }

  let missing = false;
  let roadsThere = false;
  let fromAbove = false;
  // After a lost graphics context: called once the files in view are back, which come nearest first. Null otherwise.
  let restored = null;
  let stuck = null; // called when line the train stands on or is coming to does not come back; it is still tried
  let toldStuck = false;
  const waiting = []; // files still to be asked for, reused each frame
  const awayFrom = (file, s, other) => {
    const { s0, s1 } = file.entry;
    if (!hasRange(file.entry)) return 0;
    return Math.max(0, Math.min(Math.max(s0 - s, s - s1), Math.max(s0 - other, other - s1)));
  };
  return {
    /** Draw the plain stand-ins of the near pieces that are not drawn. Call it after update(), in the same frame, so that a piece and its stand-in change places at once. @param {number} aboveM how far the camera is above the track */
    showStandIns(aboveM) {
      fromAbove = aboveM > (fromAbove ? STAND_INS_UNTIL_M : STAND_INS_FROM_M);
      for (const file of files) for (const { object, real, s0 } of file.standIns) object.visible = fromAbove && !isDrawn(real, s0);
    },

    get loaded() {
      return loaded;
    },
    /** Whether a file asked for is still arriving or being made ready, or a restore is still going on: game.js waits for none before the opening move. */
    get busy() {
      return lost || restored !== null || files.some((file) => file.requested && !file.ready);
    },
    /** Whether what is in view is still on its way back after a lost graphics context; not once line that does not come is given up on (isStuck). */
    get restoring() {
      return lost || (restored !== null && !toldStuck);
    },
    /** Whether every road round the train is drawn, so that cars can be. */
    get roadsThere() {
      return roadsThere;
    },
    /** How far past this place the tunnel is still drawn, to the nearest end of the pieces there. Models' arclength, as in update(). */
    tunnelPast(place, dir) {
      let past = Infinity;
      for (const file of files) {
        if (!BORES.test(file.entry.url)) continue;
        for (const { object } of file.pieces) {
          const { s0, s1 } = object.userData;
          if (s0 <= place && place < s1) past = Math.min(past, dir > 0 ? s1 - place : place - s0);
        }
      }
      return past === Infinity ? 0 : past;
    },
    /** Whether a piece of the line that should be in view did not load, and is being tried again. */
    get missing() {
      return missing;
    },
    total: files.length,
    timeline,

    /**
     * The graphics context is lost: let go of every model, and ask for none until fetchAgain(). Freed later, in the new
     * context, each buffer of the old one was an error in the browser's console.
     */
    letGo() {
      dropAll();
      lost = true;
    },

    /**
     * Let go of every model, so that update() fetches them again: after a lost graphics context their decoded pictures are
     * gone too (textures.js closePictures). The files in view then come back nearest first, a few at a time, so that the
     * near ones are not kept waiting behind the far ones; the far world and what lies further ahead wait until then.
     * @param {() => void} [done] called once the files in view are back; scenery, and line behind the train, may be given up for now
     * @param {() => void} [isStuck] called when a piece of line under or ahead of the train has failed LINE_TRIES times: `done`
     *   waits for it, and it is asked for less and less often until it comes, or at once by tryNow()
     */
    fetchAgain(done = () => {}, isStuck = () => {}) {
      dropAll();
      lost = false;
      restored = done;
      stuck = isStuck;
      toldStuck = false;
    },

    /**
     * Catch up after a hidden tab that asked for nothing (game.js): the files in view that it does not hold come
     * nearest first, as after fetchAgain(), and what it holds stays. Not while a restore is still going on.
     * @param {() => void} [done] called once the files in view are there
     * @param {() => void} [isStuck] as for fetchAgain()
     * @returns {boolean} whether it began
     */
    catchUp(done = () => {}, isStuck = () => {}) {
      if (restored) return false;
      restored = done;
      stuck = isStuck;
      toldStuck = false;
      return true;
    },

    /** Ask at once for the line that did not come. */
    tryNow() {
      for (const file of files) if (file.failures && LINE_KINDS.has(file.entry.kind)) Object.assign(file, { failures: 1, retryAt: 0 });
      toldStuck = false;
    },

    /**
     * The tunnel, station and nearby ground models in view, for measuring what the views
     * can see (scripts/camera-places.mjs). The far terrain and the far buildings are left out: they are big meshes a
     * ray costs milliseconds to test, and never near the train. So is the track, which lies under it, unless withTrack
     * asks for it: its files hold the walls of cuttings, which can stand right beside a camera.
     */
    obstacles(withTrack = false) {
      nearby.length = 0;
      for (const file of files) {
        if (!file.root?.visible || file.entry.kind === 'terrain' || (file.entry.kind === 'track' && !withTrack)) continue;
        if (!file.pieces.length) nearby.push(file.root);
        for (const { object } of file.pieces) if (object.visible) nearby.push(object);
      }
      return nearby;
    },

    /** The ground near the train, which the outside view stays over. */
    ground() {
      groundNear.length = 0;
      for (const file of files) if (file.root?.visible) for (const mesh of file.ground) if (mesh.visible && mesh.parent.visible) groundNear.push(mesh);
      return groundNear;
    },

    /** Draw the trees lighter the farther they stand from the camera (treeLevels.js). A file still being made ready has its trees but no root yet. @param {import('three').Vector3} camera @param {number} [lens] how many times larger it shows them (treeLevels.js lensOf) */
    thinTrees(camera, lens) {
      for (const file of files) if (file.trees.length && file.root?.visible) showTreeLevels(file.trees, camera, lens);
    },

    /**
     * Fetch files the train is nearing, free those it has left, and show only the pieces near a train
     * whose front is at s. Where the line folds back on itself at a reversal (track.js mirror), the
     * same ground lies at a second arclength, mirrored: what is near either one counts as near.
     * Both are in the models' arclength (track.js modelS); dir is -1 on a line driven the other way,
     * where ahead is toward smaller s.
     * @param {number} s
     * @param {number | null} [mirrored]
     * @param {1 | -1} [dir]
     * @param {boolean} [firstView] fetch only what is about to be shown close by, for the loading screen (game.js)
     * @param {boolean} [openInView] whether any open air can be seen from the camera. Deep in a tunnel none can, so the
     *   ground, the houses and the trees above are not drawn
     * @param {boolean} [openSoon] whether the train is near enough to open air to fetch what stands in it (tripStart.js)
     * @param {number} [moreBehindM] how much farther behind the train the world is drawn
     * @param {number} [eyeS] where the camera stands along the line: Trackside's may be far from the train
     */
    update(s, mirrored = null, dir = 1, firstView = false, openInView = true, openSoon = true, moreBehindM = 0, eyeS = s) {
      if (lost) return;
      const other = mirrored ?? s;
      const within = (s0, s1, ahead, behind) => reaches(s0, s1, s, dir, ahead, behind) || (other !== s && reaches(s0, s1, other, dir, ahead, behind));
      const byEye = (s0, s1) => eyeS > s0 - BY_EYE_M && eyeS < s1 + BY_EYE_M;
      const share = (MODELS.showAheadM / FULL_SHOW_AHEAD_M) * DETAIL.scenery; // the Draw distance setting, and the graphics quality
      const treeShare = share * DETAIL.treeRange;
      const loadMore = MODELS.loadAheadM - FULL_SHOW_AHEAD_M;
      const keepMore = MODELS.unloadBehindM - MODELS.showBehindM;
      const now = Date.now();
      let arriving = 0; // files of the far world
      let next = null; // the nearest one still to be asked for
      let nearest = Infinity;
      let coming = 0; // files in view asked for and not ready yet, while restoring
      let owed = false; // a piece of the line in view that failed and is tried again, while restoring
      let needed = false; // one that failed and that the train stands on or is coming to
      missing = false;
      roadsThere = true;
      waiting.length = 0;
      for (const file of files) {
        const { s0, s1, kind, part } = file.entry;
        if (!file.ready && !file.failures && file.isRoad && within(s0, s1, MODELS.showAheadM, Math.min(MODELS.showBehindM, MODELS.sceneryM.behind * share))) roadsThere = false;
        if (part) {
          if (part === 'outer' && !DETAIL.farTown) {
            if (file.root) unload(file);
            file.passed = true;
            continue;
          }
          const reach = FAR_WORLD_M[part];
          const near = part === 'inner' ? DETAIL.nearTown : 1;
          const ahead = reach.ahead * near;
          const behind = reach.behind * near;
          file.passed = !firstView && !within(s0, s1, ahead + FAR_WORLD_KEEP_M, behind + FAR_WORLD_KEEP_M);
          if (file.root) {
            file.root.visible = openInView && file.ready && (near === 1 || within(s0, s1, ahead, behind) || byEye(s0, s1));
            if (file.passed) unload(file);
          } else if (file.requested) {
            arriving += 1;
          } else if (openSoon && now >= file.retryAt && !restored) {
            if (firstView && reach.first && within(s0, s1, reach.first.ahead, reach.first.behind)) request(file, true);
            const awayM = Math.max(0, Math.min(Math.max(s0 - s, s - s1), Math.max(s0 - other, other - s1)));
            if (!firstView && awayM < nearest && within(s0, s1, ahead, behind)) [next, nearest] = [file, awayM];
          }
          continue;
        }
        const ranged = hasRange(file.entry);
        const scenery = kind === 'above_ground';
        const ahead = scenery ? MODELS.sceneryM.ahead * share : MODELS.showAheadM;
        const behind = scenery ? MODELS.sceneryM.behind * share : MODELS.showBehindM + moreBehindM;
        if (file.failures && LINE_KINDS.has(kind) && (!ranged || within(s0, s1, ahead, behind))) {
          missing = true;
          if (isOwed(file)) owed = true;
          if (!ranged || within(s0, s1, ahead, TRAIN.lengthM)) needed = true;
        }
        const wanted = !file.requested && now >= file.retryAt && (openSoon || !OUTDOOR_KINDS.has(kind));
        if (restored) {
          if (file.requested && !file.ready && (!ranged || within(s0, s1, ahead, behind))) coming += 1;
          else if (wanted && (!ranged || within(s0, s1, ahead, behind))) waiting.push(file);
        } else if (wanted && (!ranged || within(s0, s1, firstView ? MODELS.showAheadM : ahead + loadMore, firstView ? MODELS.showBehindM : behind))) {
          if (firstView) request(file, true);
          else waiting.push(file);
        } else if (file.requested && !file.ready && !file.passed) coming += 1; // one left behind is thrown away, it holds no place
        file.passed = ranged && !firstView && !file.early && !within(s0, s1, ahead + loadMore + keepMore, behind + keepMore); // far ahead too, after a jump back
        if (file.root && file.passed) unload(file); // one still on its way goes as it comes in (goesOn)
        // Scenery that is still going up to the graphics card is not drawn: its pictures fill in strip by strip, and a tree or a
        // house seen doing that seems to change by itself. It is asked for far enough ahead to be ready in time.
        if (file.root) file.root.visible = file.early ? within(s0, s1, ahead, behind) : !OUTDOOR_KINDS.has(kind) || (openInView && (file.ready || !scenery));
        for (const { object, trees } of file.pieces) {
          const { s0: from, s1: to, nearM, farM } = object.userData;
          object.visible = trees ? within(from, to, MODELS.treesM.ahead * treeShare, MODELS.treesM.behind * treeShare) : within(from, to, ahead, behind)
            || (!scenery && other !== s && reaches(from, to, other, -dir, ahead, behind)); // the other leg runs the other way, so ahead lies behind the mirrored place too
          // Small things that come in two weights: the full one from nearM ahead of the train to behind it, a plain one farther off.
          // Near the camera it is the full one too.
          if (object.visible && nearM) object.visible = within(from, to, nearM, behind) || byEye(from, to);
          else if (object.visible && farM) object.visible = !within(from, to, farM, behind) && !byEye(from, to);
        }
        if (file.root && file.joined) showJoined(file.joined);
      }
      if (!restored) {
        const away = (file) => awayFrom(file, s, other) * (hasRange(file.entry) && (dir > 0 ? file.entry.s1 < s : file.entry.s0 > s) ? BEHIND_AS_FAR : 1);
        if (coming < DRIVE_AT_ONCE) waiting.sort((a, b) => away(a) - away(b) || restoreRank(a) - restoreRank(b));
        for (let i = 0; i < waiting.length && coming < DRIVE_AT_ONCE; i++, coming++) request(waiting[i], false);
        if (next && arriving < FAR_WORLD_AT_ONCE && (!coming || next.entry.part === 'ground')) request(next, false);
        if (!coming && !firstView) readyEarly(s, dir, now); // nothing nearer is on its way
        return;
      }
      if (!coming && !waiting.length && !owed) {
        if (needed) {
          if (!toldStuck) stuck();
          toldStuck = true;
          return;
        }
        const done = restored;
        restored = null;
        done();
        return;
      }
      // Known limit: a sort of the few files in view, on the frames of a restore only
      waiting.sort((a, b) => awayFrom(a, s, other) - awayFrom(b, s, other) || restoreRank(a) - restoreRank(b));
      for (let i = 0; i < waiting.length && coming < RESTORE_AT_ONCE; i++, coming++) request(waiting[i], true);
    },
  };
}
