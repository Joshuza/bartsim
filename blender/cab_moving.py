"""The controls on an operator's desk that the game moves: marked while the cab is built, baked with it, then cut out of it as
nodes of their own. Used by the D car's cab (fotf_d_cab.py) and the legacy A and C cars' (legacy_cab.py, legacy_c_cab.py).
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING

import bmesh
import bpy
from mathutils import Matrix

if TYPE_CHECKING:
    from fotf_parts import Car
    from fotf_saloon_parts import Painter

MOVES = "moves"  # a face attribute: 0 for what stands still, else 1 + the place in Movers of the control it belongs to


class Movers:
    """The controls the game moves. They are baked with the rest of the cab, so they have its light, and then cut out of it as
    nodes of their own (split). A node's z axis is out of the panel and its y axis away from the operator, as cab_handle's in
    the legacy cars; its custom properties say how far it goes (sim/src/cabControls.js)."""

    def __init__(self, pt: Painter) -> None:
        self.pt, self.parts = pt, []
        self.base = Matrix()  # where the whole console stands, if it is moved as one after it is built
        self.layer = pt.bm.faces.layers.int.new(MOVES)  # before there are faces: a layer added later moves them in memory

    @contextmanager
    def moving(self, name: str, matrix: Matrix, **travel: float):
        """What is built inside the `with` block belongs to the control `name`, and is where `matrix` puts it."""
        self.parts.append((name, self.base @ matrix, travel))
        start = self.pt.mark()
        yield
        for f in self.pt.new_faces(start):
            f[self.layer] = len(self.parts)

    def split(self, car: Car, body: bpy.types.Object) -> None:
        whole = body.data.copy()
        for k, (name, matrix, travel) in enumerate([(body.name, Matrix(), {}), *self.parts]):
            bm = bmesh.new()
            bm.from_mesh(whole)
            layer = bm.faces.layers.int[MOVES]
            bmesh.ops.delete(bm, geom=[f for f in bm.faces if f[layer] != k], context="FACES")
            assert bm.faces, f"{name} has no faces"
            bm.faces.layers.int.remove(layer)
            bmesh.ops.transform(bm, matrix=matrix.inverted(), verts=bm.verts)
            node = body if k == 0 else bpy.data.objects.new(name, whole.copy())
            bm.to_mesh(node.data)
            bm.free()
            if k == 0:
                continue
            node.parent, node.matrix_local = car.cab, matrix
            for key, value in travel.items():
                node[key] = value
            car.col.objects.link(node)
        bpy.data.meshes.remove(whole)
