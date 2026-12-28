// Spares the bones of passengers who stand still (people.js): a crowd of 63 sent 63 bone textures to the
// GPU every frame. Apart from people.js so node can test it.
import * as THREE from 'three';

/**
 * Work a person's bones out, and send them to the GPU, only after they have moved. three.js does both
 * for everybody every frame, and most of a crowd is far off and takes 5 to 15 steps a second.
 * @returns {() => void} to call when the person has moved
 */
export function movedOnly(obj) {
  let stale = false; // the bones have moved since they were last sent
  obj.updateMatrixWorld = () => {};
  obj.traverse((o) => {
    // three.js walks through whatever is visible, looking for things to draw. Bones never are, and those of
    // 68 people took a quarter of a millisecond a frame. The body bends with them all the same.
    if (o.isBone) o.visible = false;
    if (!o.isSkinnedMesh) return;
    const { skeleton } = o;
    skeleton.update = () => {
      if (!stale && skeleton.boneTexture) return;
      stale = false;
      THREE.Skeleton.prototype.update.call(skeleton);
    };
  });
  const moved = () => {
    THREE.Object3D.prototype.updateMatrixWorld.call(obj, true);
    stale = true;
  };
  moved();
  return moved;
}
