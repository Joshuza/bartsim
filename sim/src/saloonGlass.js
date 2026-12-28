// The saloon's windows as a passenger sees them. The car's panes face out, and a face is drawn from
// its front only, so from a seat the windows were open holes: right at a lit platform, but in a tunnel the
// doors' windows stood black, where real ones mirror the lit car (commons_90399746; BART Rider Sights' door
// video). Here the panes of the car the camera is in are drawn from inside as well, clear but for what glass
// throws back (placeLight.js GLASS). What they mirror is that saloon, photographed once into a small cube, as
// cabGlass.js does for the cab. A mirrored picture is taken to be endlessly far away, but the saloon's far wall is
// 3 m off, so from a window seat its lamps came out several times too large, and in steps: here each pixel
// works out where in the saloon its ray ends, and looks there in the picture. The car is long, so there are two
// pictures, one for each half. Both D cars carry the panes: the passenger rides in the lead car, or in the last one
// once the train has turned round (views/passenger.js).
//
// A picture taken from a fixed eye cannot show the saloon as the seat sees it, and retaken a side at a time it was
// new only about 3 times a second while the riders moved every frame. So on the levels that can afford
// it (qualityLevels.js mirrorScale) each side's windows are a flat mirror: the car is drawn again every frame from the
// seat's place mirrored in that wall, at a fraction of the screen's size, as three.js's Reflector does
// (examples/jsm/objects/Reflector.js, after Lengyel's oblique near plane, https://terathon.com/lengyel/Lengyel-Oblique.pdf).
// The end door keeps the picture, retaken only while it is in view. On Performance every pane keeps it.
//
// The panes are the car model's (blender/build_fotf_car.py): the side windows, the rear end door's and the
// door leaves', which ride on their leaves. No geometry is made here.
import * as THREE from 'three';
import { CAR } from './config.js';
import { createCubeSides } from './cubeSides.js';
import { placePanes, rainOnPane } from './carRain.js';
import { frameBuffer } from './frameBuffer.js';
import { KEEPS_ALPHA, lightAs, PLACE } from './placeLight.js';
import { DETAIL } from './qualityLevels.js';

const PANES = /^(windows_(left|right)|end_door_rear|door_glass_|cab_door_glass)/; // and the cab door's window
const GLASS = /^(fotf|legacy)_glass_(side|door)$/;
const SIDE = /^(windows_(left|right)|door_glass_)/; // the panes in the car's two walls, which mirror the saloon drawn again each frame
const LEAF = /^door_(left|right)_\d[ab]$/; // the leaves the door clips move (doors.js)
const CUBE_PX = 512; // seen aslant, as from a seat, the pane mirrors strongly; 6 MB a picture at 4 bytes a pixel
const OPACITY = 0.02; // the panes' tint from inside; from outside the model's own panes give it
const NEAR_M = 0.05;
// While a seat looks at the panes, a side of the picture in use is taken again every few frames. One side costs about
// 2 ms, too much for every frame; this way the picture is new every 0.3 s.
const RETAKE_EVERY = 3;
const EYE_M = 1.4; // over the floor, between a sitting adult's eye and a standing one's (views/passenger.js)
const EYES_AT = [0.175, 0.7]; // along the saloon, where the pictures are taken from: clear of the poles and of where riders stand first (assets/people/standing.json)

/** The car's saloon panes: for each, the node it rides on (null: the car itself) and where it sits on it. */
function panesOf(car) {
  car.updateMatrixWorld(true);
  const panes = [];
  car.traverse((o) => {
    if (!o.isMesh || !GLASS.test(o.material.name)) return;
    if (!PANES.test(o.name) && !PANES.test(o.parent?.name ?? '')) return;
    let holder = o.parent;
    while (holder !== car && !LEAF.test(holder.name)) holder = holder.parent;
    const inCar = car.matrixWorld.clone().invert().multiply(o.matrixWorld);
    const side = SIDE.test(o.name) || SIDE.test(o.parent?.name ?? '');
    panes.push({ geometry: o.geometry, on: holder === car ? null : holder.name, offset: holder.matrixWorld.clone().invert().multiply(o.matrixWorld), inCar, side });
  });
  return panes;
}

// The ray leaves the pane for the saloon's walls, floor or ceiling, taken as a box, and the picture is looked up
// toward that point from where it was taken. Clear glass is a mirror, so the sharpest picture is read.
const FAR_AWAY = 'reflectVec = transformDirectionByInverseViewMatrix( reflectVec, viewMatrix );';
const IN_THE_ROOM = `vec3 paneAt = ( roomFromView * vec4( - vViewPosition, 1.0 ) ).xyz;
			vec3 ray = mat3( roomFromView ) * reflectVec;
			vec3 wallM = max( ( roomMin - paneAt ) / ray, ( roomMax - paneAt ) / ray );
			reflectVec = ( paneAt + ray * min( min( wallM.x, wallM.y ), wallM.z ) - roomEye ) * mat3( roomFromView );
			${FAR_AWAY}`;
const MIRROR_CHUNK = THREE.ShaderChunk.envmap_physical_pars_fragment.replace(FAR_AWAY, IN_THE_ROOM).replaceAll('roughnessToMip( roughness )', '0.0');
if (!MIRROR_CHUNK.includes(IN_THE_ROOM)) throw new Error('three.js changed envmap_physical_pars_fragment: the saloon glass needs a new anchor');
// A side window looks up its wall's mirror, drawn this frame (mirrorFromView). The panes follow the body's curve,
// tilted 9.4 to 11.9 degrees against the wall's 10.8 in the D car, so looked up where the pane stands, in the wall's one
// plane, the window seat saw seat backs, poles and signs 18 to 34 px from where the curved glass puts them.
// Each point of the pane looks along the ray its own smooth normal reflects instead, to a point a car's width on: from
// the window and aisle seats that comes within 0.1 to 4.3 px of the curved glass. The pane's edges, turned well away from the wall, keep the wall's plane. Where the ray leaves the
// mirror's picture the room's picture takes over.
const MIRROR_FACE_COS = Math.cos(THREE.MathUtils.degToRad(5));
const MIRROR_FADE = 0.02; // of the picture, at its edges
const LOOKUP = 'vec4 envMapColor = textureLod( envMap, envMapRotation * reflectVec, 0.0 );';
const SIDE_CHUNK = MIRROR_CHUNK.replace(LOOKUP, `${LOOKUP}
			if ( mirrorOn > 0.5 ) {
				vec3 glassAt = - vViewPosition;
				bool face = dot( normal, mirrorNormal ) > ${MIRROR_FACE_COS.toFixed(6)};
				vec4 mirrorAt = mirrorFromView * vec4( face ? glassAt + reflect( - viewDir, normal ) * mirrorReachM : glassAt, 1.0 );
				vec2 mirrorUv = mirrorAt.xy / mirrorAt.w;
				vec2 edge = min( mirrorUv, 1.0 - mirrorUv );
				float shown = mirrorAt.w > 0.0 ? smoothstep( 0.0, ${MIRROR_FADE.toFixed(3)}, min( edge.x, edge.y ) ) : 0.0;
				envMapColor = mix( envMapColor, texture2D( mirrorMap, mirrorUv ), shown );
			}`);
if (SIDE_CHUNK === MIRROR_CHUNK) throw new Error('three.js changed envmap_physical_pars_fragment: the side windows need a new anchor');
// A wall's mirror leaves out what is within this of its panes, on the inside: the wall's own panes, tinted and facing
// out, and the frit round them, which would otherwise darken the whole of what it mirrors. In the D car
// (assets/train/fotf_d_car.glb) the panes stand within 2.4 cm of the wall's plane and the frit 4 to 5 cm in, while the
// tops of the seat backs by the window come to 6.5 cm and the signs over them to 6.1 cm: at 8 cm the glass showed those
// seats with their window ends cut off. The depth is each train's own: CAR.liningInM (trains.js).

// From a camera's clip space to its picture's 0 to 1.
const TO_PICTURE = new THREE.Matrix4().set(0.5, 0, 0, 0.5, 0, 0.5, 0, 0.5, 0, 0, 0.5, 0.5, 0, 0, 0, 1);

/**
 * Have a pane's material mirror a room: a box with a picture taken from roomEye, all in the car's frame, the room's
 * uniforms shared by a car's panes. With `mirror`, a side window's, it looks up its wall's mirror instead while mirrorOn.
 */
function mirrorRoom(material, box, { roomFromView, roomEye }, mirror = null) {
  if (mirror) material.defines = { ...material.defines, SALOON_MIRROR: '' }; // and so its own shader
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, { roomFromView: { value: roomFromView }, roomMin: { value: box.min }, roomMax: { value: box.max }, roomEye: { value: roomEye } }, mirror);
    const mirrorUniforms = mirror ? 'uniform mat4 mirrorFromView;\nuniform sampler2D mirrorMap;\nuniform float mirrorOn, mirrorReachM;\nuniform vec3 mirrorNormal;\n' : '';
    shader.fragmentShader = `uniform mat4 roomFromView;\nuniform vec3 roomMin, roomMax, roomEye;\n${mirrorUniforms}${shader.fragmentShader.replace('#include <envmap_physical_pars_fragment>', mirror ? SIDE_CHUNK : MIRROR_CHUNK)}`;
  };
}

/**
 * The car's walls as mirrors, from its side panes: for each wall the plane its panes stand in (a point and the normal
 * into the car, area-weighted over their triangles) and a box round them, all in the car's frame. Index 0 is the
 * wall at negative x.
 */
function wallsOf(panes) {
  const walls = [];
  const [a, b, c, ab, ac, n] = Array.from({ length: 6 }, () => new THREE.Vector3());
  for (const { geometry, inCar, side } of panes) {
    if (!side) continue;
    const position = geometry.attributes.position;
    const index = geometry.index ?? { count: position.count, getX: (i) => i };
    const at = new THREE.Vector3();
    const normal = new THREE.Vector3();
    let area = 0;
    const box = new THREE.Box3();
    for (let i = 0; i < index.count; i += 3) {
      a.fromBufferAttribute(position, index.getX(i)).applyMatrix4(inCar);
      b.fromBufferAttribute(position, index.getX(i + 1)).applyMatrix4(inCar);
      c.fromBufferAttribute(position, index.getX(i + 2)).applyMatrix4(inCar);
      n.crossVectors(ab.subVectors(b, a), ac.subVectors(c, a)); // its length is twice the triangle's area
      const twice = n.length();
      if (twice === 0) continue;
      if (n.x * (a.x + b.x + c.x) > 0) n.negate(); // into the car
      normal.add(n);
      at.addScaledVector(a.add(b).add(c), twice / 3);
      area += twice;
      box.expandByPoint(a).expandByPoint(b).expandByPoint(c);
    }
    if (!area) continue;
    at.divideScalar(area);
    const wall = (walls[at.x < 0 ? 0 : 1] ??= { at: new THREE.Vector3(), normal: new THREE.Vector3(), area: 0, box: new THREE.Box3() });
    wall.at.addScaledVector(at, area);
    wall.normal.add(normal);
    wall.area += area;
    wall.box.union(box);
  }
  for (const wall of walls) if (wall) {
    wall.at.divideScalar(wall.area);
    wall.normal.normalize();
    wall.box.expandByScalar(0.5); // and the door leaves as they open
  }
  return walls;
}

/** The box round the panes that are not in a wall (the end door's), in the car's frame. */
function endBoxOf(panes) {
  const box = new THREE.Box3();
  for (const { geometry, inCar, side } of panes) {
    if (side) continue;
    geometry.computeBoundingBox();
    box.union(geometry.boundingBox.clone().applyMatrix4(inCar));
  }
  return box;
}

/** Whether an object and everything it hangs from are shown. */
function shown(object) {
  for (let o = object; o; o = o.parent) if (!o.visible) return false;
  return true;
}

/**
 * Call before the car's meshes are batched (carBatch.js).
 * @param {THREE.Scene} scene
 * @param {THREE.Object3D} template the D car's outside, standing at its own origin
 * @returns {{addCar(car: THREE.Object3D): void, mirror(renderer: THREE.WebGLRenderer, camera: THREE.Camera): void, capture(renderer: THREE.WebGLRenderer, car: THREE.Object3D): void, steelLight(renderer: THREE.WebGLRenderer, car: THREE.Object3D): THREE.Texture}}
 */
export function createSaloonGlass(scene, template) {
  placePanes(template); // for the rain on them
  const panes = panesOf(template);
  if (!panes.length) console.error('The car model has no saloon panes; from a seat its windows stay open holes.');
  const walls = wallsOf(panes);
  const endBox = endBoxOf(panes);
  const saloon = template.getObjectByName('saloon');
  if (!saloon) throw new Error('The car model has no saloon node');
  const toCar = template.matrixWorld.clone().invert();
  const inside = new THREE.Box3().setFromObject(saloon).applyMatrix4(toCar); // in the car's frame
  const eyes = EYES_AT.map((share) => inside.getCenter(new THREE.Vector3()).setY(inside.min.y + EYE_M).setZ(THREE.MathUtils.lerp(inside.min.z, inside.max.z, share)));
  const farM = inside.getSize(new THREE.Vector3()).length();
  const cars = [];
  let pictures = []; // one from each of the eyes, once photographed
  const turned = new THREE.Matrix4();
  const toLocal = new THREE.Matrix4();
  const camera = new THREE.Vector3();
  const local = new THREE.Vector3();
  let sides = null; // what each side is drawn into before it is copied into its picture (cubeSides.js)
  let cube = null;
  // While a seat looks at them, the pictures are taken again, a side a frame, in the car the seat is in: the
  // riders in it are its own, and its doors stand as they do now. One picture taken at loading, in the lead
  // car, showed people who were not in the car, still there when every rider was hidden.
  let riding = null; // the car the camera was in at the last frame
  let ridingEye = 0; // and the picture it looked at
  let next = 0; // the side taken next
  let frames = 0;
  let queued = false;
  let photographing = false;
  // Each wall's mirror: the camera it is drawn from, and what it is drawn into, shared by the cars.
  const mirrorCamera = new THREE.PerspectiveCamera();
  const mirrorTargets = [];
  const frustum = new THREE.Frustum();
  const size = new THREE.Vector2();
  const [plane, wallAt, wallNormal, seatAt, lookAt, mirrored] = [new THREE.Plane(), new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3()];
  mirrorCamera.userData.mirror = seatAt; // riders are measured from the seat (carBatch.js seenFrom)
  const turn = new THREE.Matrix4();
  const clip = new THREE.Vector4();
  const q = new THREE.Vector4();

  /** Whether any of the box, in `car`'s frame, is in the view of `camera`. */
  function inView(camera, car, inCar) {
    // The view taken into the car's frame, where the box is square to the axes.
    frustum.setFromProjectionMatrix(turn.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse).multiply(car.matrixWorld), camera.coordinateSystem);
    return !inCar.isEmpty() && frustum.intersectsBox(inCar);
  }

  /**
   * Point the mirror's camera at `camera` mirrored in the wall, with its near plane on the wall so nothing outside the
   * car is drawn, and set `fromView`: from the camera's view space to where the mirror's picture shows that point.
   * As three.js's Reflector (examples/jsm/objects/Reflector.js).
   */
  function mirrorIn(camera, normal, at, fromView) {
    seatAt.setFromMatrixPosition(camera.matrixWorld);
    turn.extractRotation(camera.matrixWorld);
    mirrorCamera.position.copy(mirrored.subVectors(at, seatAt).reflect(normal).negate().add(at));
    lookAt.set(0, 0, -1).applyMatrix4(turn).add(seatAt);
    mirrored.subVectors(at, lookAt).reflect(normal).negate().add(at);
    mirrorCamera.up.set(0, 1, 0).applyMatrix4(turn).reflect(normal);
    mirrorCamera.lookAt(mirrored);
    mirrorCamera.far = camera.far;
    mirrorCamera.layers.mask = camera.layers.mask;
    // Drawn with the frame's depth (scene.js reversedDepthBuffer), or three.js makes its projection anew when drawing.
    mirrorCamera._reversedDepth = camera.reversedDepth;
    mirrorCamera.updateMatrixWorld();
    const projection = mirrorCamera.projectionMatrix.copy(camera.projectionMatrix);
    projection.elements[8] *= -1; // the picture is mirrored, and so is any shift of the view
    projection.elements[12] *= -1;
    fromView.multiplyMatrices(TO_PICTURE, projection).multiply(mirrorCamera.matrixWorldInverse).multiply(camera.matrixWorld);
    plane.setFromNormalAndCoplanarPoint(normal, lookAt.copy(normal).multiplyScalar(CAR.liningInM).add(at)).applyMatrix4(mirrorCamera.matrixWorldInverse);
    clip.set(plane.normal.x, plane.normal.y, plane.normal.z, plane.constant);
    const e = projection.elements;
    if (camera.reversedDepth) {
      // Depth runs from 1 at the near plane, where z = w, to 0 at the far one, where z = 0. The near plane becomes the
      // wall (w - z = a * clip) and the far one passes through the far corner of the view, q, on the far side.
      q.set((Math.sign(clip.x) + e[8]) / e[0], (Math.sign(clip.y) + e[9]) / e[5], -1, e[10] / e[14]);
      clip.multiplyScalar(1 / clip.dot(q));
      e[2] = -clip.x;
      e[6] = -clip.y;
      e[10] = -1 - clip.z;
      e[14] = -clip.w;
    } else {
      q.set((Math.sign(clip.x) + e[8]) / e[0], (Math.sign(clip.y) + e[9]) / e[5], -1, (1 + e[10]) / e[14]);
      clip.multiplyScalar(2 / clip.dot(q));
      e[2] = clip.x;
      e[6] = clip.y;
      e[10] = clip.z + 1;
      e[14] = clip.w;
    }
    mirrorCamera.projectionMatrixInverse.copy(projection).invert();
  }

  /** What a wall's mirror is drawn into. */
  const mirrorTarget = (width, height) => new THREE.WebGLRenderTarget(width, height, { type: THREE.HalfFloatType, generateMipmaps: false });

  /** Draw with only `car` shown (its riders too, who are placed as each frame is drawn), lit as a seat sees it. */
  function alone(renderer, car, draw) {
    car.updateWorldMatrix(true, true);
    // The car's parts are drawn through the shared batches (carBatch.js), which draw the copies that are
    // shown: so all else is hidden, and the car shown even where the view hides it (the cab view).
    const keep = new Set([car]);
    for (let o = car.parent; o; o = o.parent) keep.add(o);
    const hidden = [];
    const hideBeside = (o) => {
      for (const child of o.children) {
        if (keep.has(child)) child !== car && hideBeside(child);
        // The lights stay, the headlight and the cab lamp too, on the leading car's rig: with a light fewer every shader is built again,
        // a stop of 3 seconds in the Passenger view once the train had changed ends and the seat was in another car.
        else if (child.children.some((o) => o.isLight)) hideBeside(child);
        else if (child.visible && !child.isLight && !child.name.startsWith('car_batch_')) hidden.push(child);
      }
    };
    hideBeside(scene);
    const { background } = scene;
    const carShown = car.visible;
    for (const o of hidden) o.visible = false;
    car.visible = true;
    scene.background = null;
    const previousTarget = renderer.getRenderTarget();
    // After dark the saloon is drawn brighter for an eye outside the train (environment.js, the w of PLACE.hour),
    // and the picture is for an eye in a seat, which sees it by its own lamps alone.
    const outsideAfterDark = PLACE.hour[3];
    PLACE.hour[3] = 0;
    try {
      draw();
    } finally {
      PLACE.hour[3] = outsideAfterDark;
      renderer.setRenderTarget(previousTarget);
      scene.background = background;
      car.visible = carShown;
      for (const o of hidden) o.visible = true;
    }
  }

  /** alone() with the parts of `car` of these names shown too, which the view may hide: a lost graphics context can come back in any. */
  function aloneWith(names, renderer, car, draw) {
    const hidden = names.map((name) => car.getObjectByName(name)).filter((part) => part && !part.visible);
    for (const part of hidden) part.visible = true;
    try {
      alone(renderer, car, draw);
    } finally {
      for (const part of hidden) part.visible = false;
    }
  }

  /** The saloon from its middle, small and blurred as the place's light is (carBatch.js trainLight), for its steel to mirror. */
  function steelPicture(renderer, car) {
    const target = new THREE.WebGLCubeRenderTarget(DETAIL.reflectionPx, { type: THREE.HalfFloatType });
    const eye = new THREE.CubeCamera(NEAR_M, farM, target);
    eye.coordinateSystem = renderer.coordinateSystem;
    eye.updateCoordinateSystem();
    eye.position.copy(inside.getCenter(new THREE.Vector3()).setY(inside.min.y + EYE_M)).applyMatrix4(car.matrixWorld);
    eye.update(renderer, scene);
    const pmrem = new THREE.PMREMGenerator(renderer);
    const texture = pmrem.fromCubemap(target.texture).texture;
    pmrem.dispose();
    target.dispose();
    return texture; // taken once, turned as the car stood then: blurred as it is, a car turned since hardly shows it
  }

  /**
   * One side of the picture from an eye in `car`, copied into `target` if there is one. Taken again from a seat, the
   * side is turned as the car has turned since the picture was first taken (`fromCapture`), so each side, taken at
   * its own moment on a curve, agrees with the others and with how the panes turn the picture.
   */
  function photograph(renderer, car, eye, side, target, fromCapture = null) {
    cube.position.copy(eyes[eye]).applyMatrix4(car.matrixWorld);
    if (fromCapture) cube.quaternion.setFromRotationMatrix(turned.multiplyMatrices(car.matrixWorld, fromCapture));
    else cube.quaternion.identity();
    cube.updateMatrixWorld();
    renderer.setRenderTarget(sides.flat);
    renderer.clear();
    renderer.render(scene, cube.children[side]);
    if (target) sides.copyTo(renderer, target, side);
  }

  /** The next side, in the car the camera was in. */
  function photographNext(renderer) {
    queued = false;
    const car = riding;
    riding = null;
    if (!car || !pictures.length) return;
    const picture = pictures[ridingEye];
    photographing = true;
    try {
      alone(renderer, car, () => photograph(renderer, car, ridingEye, next, picture.target, picture.fromCapture));
    } finally {
      photographing = false;
    }
    next = (next + 1) % 6;
  }

  // Before each frame is drawn, once the scene's matrices are set and before three.js leaves out what is out of
  // view: the panes of the car the camera is in.
  const previous = scene.onBeforeRender;
  scene.onBeforeRender = (renderer, drawn, view, target) => {
    previous.call(scene, renderer, drawn, view, target);
    camera.setFromMatrixPosition(view.matrixWorld);
    for (const { car, group, materials, roomFromView, roomEye } of cars) {
      // Until the saloon is photographed the panes would mirror the scene's sky, so they wait for it. Nor are they
      // in their own picture.
      group.visible = !photographing && materials.some((m) => m.envMap !== null) && shown(car) && inside.containsPoint(local.copy(camera).applyMatrix4(toLocal.copy(car.matrixWorld).invert()));
      if (!group.visible) continue;
      const near = Math.abs(local.z - eyes[0].z) < Math.abs(local.z - eyes[1].z) ? 0 : 1;
      if (near !== ridingEye) next = 0;
      riding = car;
      ridingEye = near;
      // With the walls mirrored each frame, the picture is retaken only for the end door, and only while it is seen.
      const retake = !(DETAIL.mirrorScale > 0) || inView(view, car, endBox);
      if (retake && !queued && ++frames % RETAKE_EVERY === 0 && typeof requestAnimationFrame === 'function') {
        queued = true;
        requestAnimationFrame(() => photographNext(renderer)); // between frames: not inside this one's drawing
      }
      if (pictures[near]) turned.multiplyMatrices(car.matrixWorld, pictures[near].fromCapture);
      for (const material of materials) {
        material.envMap = pictures[near]?.texture ?? material.envMap;
        if (pictures[near]) material.envMapRotation.setFromRotationMatrix(turned);
      }
      roomEye.copy(eyes[near]);
      for (const pane of group.children) pane.matrixWorld.multiplyMatrices(pane.userData.holder.matrixWorld, pane.userData.offset);
      roomFromView.multiplyMatrices(toLocal, view.matrixWorld);
    }
  };

  return {
    /** Give a D car, the lead or a copy of it, its panes as seen from inside. */
    addCar(car) {
      const room = { roomFromView: new THREE.Matrix4(), roomEye: new THREE.Vector3() };
      const glassFor = (mirror) => {
        const material = new THREE.MeshStandardMaterial({ name: 'saloon_glass', color: 0x000000, roughness: 0.04, metalness: 0, transparent: true, ...KEEPS_ALPHA, opacity: OPACITY, depthWrite: false, side: THREE.BackSide, forceSinglePass: true, envMap: pictures[0]?.texture ?? null });
        mirrorRoom(material, inside, room, mirror);
        if (mirror) rainOnPane(material); // the walls' panes; the end door's stay dry
        lightAs([material], 'GLASS');
        // What the panes mirror is a picture taken in the car, lit by its own lamps, so the day outside must not
        // dim it as it dims the sky's light in a tunnel (placeLight.js PROBE_LIT, as a station's walls take theirs).
        lightAs([material], 'PROBE_LIT');
        return material;
      };
      // The pane's ray is looked up across the saloon, its width from the model.
      const reachM = inside.getSize(new THREE.Vector3()).x;
      const mirrors = walls.map((wall) => wall && { mirrorFromView: { value: new THREE.Matrix4() }, mirrorMap: { value: null }, mirrorOn: { value: 0 }, mirrorNormal: { value: new THREE.Vector3() }, mirrorReachM: { value: reachM } });
      const materials = [glassFor(null), ...mirrors.map((mirror) => mirror && glassFor(mirror))];
      const group = new THREE.Group();
      group.name = 'saloon_glass';
      group.visible = false;
      for (const { geometry, on, offset, inCar, side } of panes) {
        const holder = on ? car.getObjectByName(on) : car;
        if (!holder) throw new Error(`A copy of the car has no ${on} node`);
        const wall = side ? (inCar.elements[12] < 0 ? 0 : 1) : -1; // the pane's place across the car
        const pane = new THREE.Mesh(geometry, materials[wall + 1] ?? materials[0]);
        Object.assign(pane, { matrixAutoUpdate: false, matrixWorldAutoUpdate: false, castShadow: false });
        pane.userData = { holder, offset };
        group.add(pane);
      }
      scene.add(group);
      cars.push({ car, group, materials: materials.filter(Boolean), mirrors, ...room });
    },

    /**
     * Before a frame is drawn by `camera`, once it stands where it draws from: in the car it is in, each wall with a
     * window in view is drawn again as its mirror shows it. Nothing on Performance (DETAIL.mirrorScale 0).
     * @param {THREE.WebGLRenderer} renderer @param {THREE.Camera} camera
     */
    mirror(renderer, camera) {
      for (const { mirrors } of cars) for (const m of mirrors) if (m) m.mirrorOn.value = 0;
      const scale = DETAIL.mirrorScale ?? 0;
      if (!(scale > 0) && mirrorTargets.length) {
        // Off (Light, or Auto's last step): their memory goes back, 24 MB for two walls at full-screen retina.
        for (const target of mirrorTargets) target?.dispose();
        mirrorTargets.length = 0;
      }
      if (!(scale > 0) || !pictures.length) return;
      camera.updateWorldMatrix(true, false);
      seatAt.setFromMatrixPosition(camera.matrixWorld);
      const riding = cars.find(({ car }) => shown(car) && inside.containsPoint(local.copy(seatAt).applyMatrix4(toLocal.copy(car.matrixWorld).invert())));
      if (!riding) return;
      const { car, mirrors } = riding;
      car.updateWorldMatrix(true, false);
      const seen = walls.map((wall) => Boolean(wall) && inView(camera, car, wall.box));
      if (!seen.some(Boolean)) return;
      renderer.getDrawingBufferSize(size);
      const [width, height] = [Math.max(1, Math.round(size.x * scale)), Math.max(1, Math.round(size.y * scale))];
      const shadows = renderer.shadowMap.autoUpdate;
      renderer.shadowMap.autoUpdate = false; // the sun's shadow maps are the frame's, drawn with it
      photographing = true;
      try {
        alone(renderer, car, () => walls.forEach((wall, i) => {
          if (!seen[i]) return;
          const target = (mirrorTargets[i] ??= mirrorTarget(width, height));
          target.setSize(width, height);
          wallNormal.copy(wall.normal).transformDirection(car.matrixWorld);
          wallAt.copy(wall.at).applyMatrix4(car.matrixWorld);
          mirrorIn(camera, wallNormal, wallAt, mirrors[i].mirrorFromView.value);
          mirrors[i].mirrorNormal.value.copy(wallNormal).transformDirection(camera.matrixWorldInverse);
          renderer.setRenderTarget(target);
          renderer.clear();
          renderer.render(scene, mirrorCamera);
          mirrors[i].mirrorMap.value = target.texture;
          mirrors[i].mirrorOn.value = 1;
        }));
      } finally {
        photographing = false;
        renderer.shadowMap.autoUpdate = shadows;
      }
    },

    /**
     * Photograph the saloon of `car`, behind the loading screen. Only that car is drawn.
     * @param {number} [samples] the frame's (grade.js samples), for its kind of buffer to be drawn into as well
     */
    capture(renderer, car, samples = 0) {
      // Brighter than 1 at 4 bytes a pixel.
      const small = { type: THREE.UnsignedInt101111Type, format: THREE.RGBFormat, generateMipmaps: false };
      const targets = eyes.map(() => {
        const target = new THREE.WebGLCubeRenderTarget(CUBE_PX, { ...small, depthBuffer: false });
        target.texture.isPMREMTexture = true; // read as it is: no blurred copies, which clear glass has no use for
        target.texture.mipmaps = [{ width: CUBE_PX, height: CUBE_PX }];
        return target;
      });
      sides ??= createCubeSides(CUBE_PX); // kept for the pictures taken again from a seat
      cube = new THREE.CubeCamera(NEAR_M, farM, targets[0]);
      cube.coordinateSystem = renderer.coordinateSystem;
      cube.updateCoordinateSystem();
      // The cab view hides the car's outer parts (car.js), and a camera far off the saloon (doors.js). A seat's window shows both.
      aloneWith(['exterior_shell', 'saloon'], renderer, car, () => {
        eyes.forEach((eye, i) => {
          for (let side = 0; side < 6; side++) photograph(renderer, car, i, side, targets[i]);
        });
        for (const old of pictures) old.target.dispose(); // taken again after a lost graphics context
        pictures = targets.map((target) => ({ target, texture: target.texture, fromCapture: car.matrixWorld.clone().invert() })); // undoes the car's turn when photographed
        for (const { materials } of cars) {
          for (const material of materials) {
            material.envMap = pictures[0].texture;
            material.needsUpdate = true;
          }
        }
        // Once more, now that the panes show from here: their shader, new with the picture, is made behind the
        // loading screen, not in the frame of the first switch to a seat.
        for (let side = 0; side < 6; side++) photograph(renderer, car, 0, side, null);
        // The graphics card finishes each shader again for each kind of buffer, so the frame's kind and the mirrors' are drawn
        // into here too, not first in the frame of the first switch to a seat: that held it for half a second.
        const reach = (m) => { for (const eye of cube.children) Object.assign(eye, { far: m }).updateProjectionMatrix(); };
        reach(2 * farM); // to the lamps on the nose, past the end of the saloon
        for (const like of [frameBuffer(samples), ...(DETAIL.mirrorScale > 0 ? [mirrorTarget(CUBE_PX, CUBE_PX)] : [])]) {
          renderer.setRenderTarget(like);
          for (const eye of cube.children) renderer.render(scene, eye);
          like.dispose();
        }
        reach(farM);
      });
    },

    /**
     * A small blurred picture of the saloon of `car` from its middle, for its poles to mirror (carBatch.js
     * saloonSteelLight). Only that car is drawn.
     * @returns {THREE.Texture}
     */
    steelLight(renderer, car) {
      let steel = null;
      aloneWith(['saloon'], renderer, car, () => { steel = steelPicture(renderer, car); });
      return steel;
    },
  };
}
