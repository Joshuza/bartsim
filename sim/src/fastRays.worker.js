// The worker side of fastRays.js: sorts one mesh's triangles into a tree and sends it back.
import { BufferAttribute, BufferGeometry, InterleavedBuffer, InterleavedBufferAttribute } from 'three';
import { MeshBVH } from 'three-mesh-bvh';

self.onmessage = ({ data: { job, array, index, layout } }) => {
  try {
    const geometry = new BufferGeometry();
    const buffer = new InterleavedBuffer(array, layout.stride);
    geometry.setAttribute('position', new InterleavedBufferAttribute(buffer, 3, layout.offset, layout.normalized));
    if (index) geometry.setIndex(new BufferAttribute(index, 1));
    // indirect: the triangles keep their order, since the mesh on the page is already drawn in it.
    const tree = MeshBVH.serialize(new MeshBVH(geometry, { indirect: true }), { cloneBuffers: false });
    tree.index = null; // the page has its own
    self.postMessage({ job, tree }, [...tree.roots, tree.indirectBuffer.buffer].filter((b) => b instanceof ArrayBuffer));
  } catch (error) {
    self.postMessage({ job, error: String(error) });
  }
};
