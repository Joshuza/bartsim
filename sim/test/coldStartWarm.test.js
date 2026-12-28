// Work that held the first frames of a cold start, done before they are drawn.
//
// The street lamps join the scene only once their shader is compiled (streetLamps.js). In the scene while it compiled,
// the first frame to draw them waited for it: 42 ms at the first open air out of a tunnel, on a cold start.
// prepare() compiles a model that is not in the scene as well (scene.js).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

// Shown before it is ready, a batch holds the frame up for its shader, even with no copy to draw. Out of the
// scene, prepare() passes over it, and its first drawing is left to the ride.
for (const [what, file] of [['street lamps', 'streetLamps.js'], ['road vehicles', 'traffic.js']]) {
  test(`the ${what} are in the scene but hidden while they are prepared`, () => {
    const source = readFileSync(new URL(`../src/${file}`, import.meta.url), 'utf8');
    const [hidden, added, prepared] = ['group.visible = false;', 'scene.add(group);', 'await prepare(group);'].map((step) => source.indexOf(step));
    assert.ok(hidden > 0 && hidden < added && added < prepared, `${hidden} ${added} ${prepared}`);
  });
}

// A trip that starts underground fetched its sky and the road traffic only after the opening move, and their decoding held
// the first frames the player drives up to 67 ms. They load behind the
// loading screen now, as for a trip that starts in the open, unless no daylight comes near before the first stop.
test('a trip that starts underground asks for its sky and traffic behind the loading screen', () => {
  const source = readFileSync(new URL('../src/game.js', import.meta.url), 'utf8');
  const sky = source.indexOf('if (startsInside && !skyLater) environment.loadSky();');
  const skyTask = source.indexOf("loading.task('the sky'");
  assert.ok(sky > 0 && sky < skyTask, 'the sky is asked for before the loading bar counts it');
  assert.match(source, /\n {2}loadTraffic\(\);\n/);
  assert.doesNotMatch(source, /if \(!startsInside\) loadTraffic\(\)/);
  assert.match(source, /return skyWantedNow \? bringing : behindTheBar\('the road traffic', bringing\);/, 'the loading screen never waits for traffic that itself waits for the open air');
  assert.doesNotMatch(source, /if \(startsInside\) environment\.loadSky\(\)\.then/);
});

// three.js gives each cut-out material a depth material of its own, which keeps the shader of the map it was first drawn
// into, and the cascades' (a SunLight's) are keyed apart from the far map's (a DirectionalLight's): a tree first drawn into
// the far map compiled there, in the first frame of open air, 44 to 534 ms.
// prepare() draws a stand-in of each new sort of caster into each map, and keeps it.
test('warming a shadow map draws a stand-in of the mesh on the given layers, and puts everything back', async () => {
  const { BoxGeometry, Mesh, MeshStandardMaterial, PerspectiveCamera, Scene, Texture } = await import('three');
  const { createFarShadow, warmShadowMaps } = await import('../src/sunShadows.js');
  const caster = createFarShadow(new Scene());
  const kept = caster.shadow.camera.layers.mask;
  const picture = new Texture();
  picture.channel = 1;
  const material = new MeshStandardMaterial({ map: picture, alphaTest: 0.5 });
  const mesh = new Mesh(new BoxGeometry(), material);
  const drawn = [];
  const renderer = { getRenderTarget: () => null, setRenderTarget() {}, render: () => drawn.push({ mask: caster.shadow.camera.layers.mask, material: mesh.material }) };
  warmShadowMaps(renderer, new PerspectiveCamera(), caster, mesh, 1 << 31);
  // three.js draws a render's shadow maps before it sets up that render's lights: the first drawing only sets them up.
  assert.equal(drawn.length, 2, 'the first warming draws twice');
  assert.equal(drawn[0].material, material, 'first the mesh as it is');
  const standIn = drawn[1].material;
  assert.notEqual(standIn, material, 'then a stand-in');
  assert.equal(standIn.alphaTest, 0.5, 'cut out as the mesh is');
  assert.notEqual(standIn.map, picture, 'with a blank picture');
  assert.equal(standIn.map.channel, 1, 'read through the same UV set');
  assert.ok(drawn.every((d) => d.mask === 1 << 31), 'of the warming layer alone');
  assert.equal(mesh.material, material, 'the mesh has its own material back');
  assert.equal(caster.shadow.camera.layers.mask, kept, 'the map casts from its own layer again');
  assert.equal(caster.userData.at.x, Infinity, 'the next frame draws it whole');
  warmShadowMaps(renderer, new PerspectiveCamera(), caster, mesh, 1 << 31);
  assert.equal(drawn.length, 3, 'later ones draw the stand-in alone');
});

test('the game warms both shadow casters while loading', () => {
  const game = readFileSync(new URL('../src/game.js', import.meta.url), 'utf8');
  assert.match(game, /shadowCasters\.push\(grade\.sunShadow, grade\.farShadow\)/);
  const scene = readFileSync(new URL('../src/scene.js', import.meta.url), 'utf8');
  assert.match(scene, /warmShadowMaps\(renderer, prepareCamera, caster, mesh/);
});

// The loading screen faded to black and back before the first view: the bar stood at Ready for a second and more.
// The view is drawn behind it, so it fades straight off it.
test('the loading screen fades straight off the first view', () => {
  const source = readFileSync(new URL('../src/ui/menus.js', import.meta.url), 'utf8');
  const begin = source.slice(source.indexOf('async begin('), source.indexOf('beginHud({ first })'));
  assert.match(begin, /await fadeFromBlack\(3, startDriving\);/);
  assert.doesNotMatch(begin, /fadeToBlack\(/);
});

// Drawn while the models arrived, a station still compiling held the loading screen's frames for up to a second,
// so nothing is drawn until the first view is prepared.
test('behind the loading screen the scene is drawn only once the first view is prepared', () => {
  const source = readFileSync(new URL('../src/game.js', import.meta.url), 'utf8');
  assert.match(source, /if \(drawing\) \{\n\s+car\?\.mirrorWindows\(renderer, cameras\.camera\);\n\s+grade\.render\(\);/);
  const prepared = source.indexOf('await prepare(scene, (done, total) => lastStep.progress(done, total))');
  const on = source.indexOf('drawing = true;');
  const warm = source.indexOf('for (let i = 0; i < WARM_UP_FRAMES; i++)');
  assert.ok(prepared > 0 && prepared < on && on < warm, 'drawing starts after the first view is prepared, before its warm-up frames');
});
