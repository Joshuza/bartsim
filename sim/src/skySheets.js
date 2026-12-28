// The painted sky over a station that is open at the top (San Bruno, blender/san_bruno_roof.py opening()).
//
// The line counts as a tunnel there, so the game draws no sky of its own. The station brings a sheet of sky that lies
// above its roof. From the platform it fills the openings. From the street it would stand over the hall as a white slab,
// so it is left out of every picture taken from street level or higher.

const SKY_SHEET = /^stn_\w*_sky$/;
const SHEET_OVER_STREET_M = 9.2; // san_bruno_roof.SKY_U less san_bruno_hall.FLOOR_U, 17.8 - 8.6
const BELOW_STREET_M = 0.3; // the ground beside the hall lies up to this much lower than its floor

/**
 * Show a station's sheets of sky only to cameras below the street.
 * @param {THREE.Object3D} root a loaded model, already standing in its place
 */
export function skySheetsFromBelow(root) {
  root.updateMatrixWorld(true);
  root.traverse((mesh) => {
    if (!mesh.isMesh || ![mesh.material].flat().every((m) => SKY_SHEET.test(m.name))) return;
    mesh.geometry.computeBoundingBox();
    const sheet = mesh.geometry.boundingBox.clone().applyMatrix4(mesh.matrixWorld);
    const street = sheet.min.y - SHEET_OVER_STREET_M - BELOW_STREET_M;
    const { drawRange } = mesh.geometry;
    const all = drawRange.count;
    // Asked again for every camera, so a mirror or a second view gets its own answer.
    mesh.onBeforeRender = (renderer, scene, camera) => {
      drawRange.count = camera.matrixWorld.elements[13] < street ? all : 0;
    };
  });
}
