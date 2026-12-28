"""Trucks and underfloor equipment of the Fleet of the Future cars.

Imported by build_fotf_car.py and build_fotf_e_car.py; nothing here runs on its own. Mostly
hidden behind platforms, so it is kept cheap. The gauge is published. Wheel size, wheelbase and
the distance between trucks are the legacy cars' figures (see below), and no photo shows these
trucks side-on.

What the photos show [PHOTO]
  commons_81422304 (a car on a road trailer, 2019): a row of grey and black equipment cases of
  different lengths hung under the floor, with gaps between them.
  commons_63270197 (head-on): dark round air tanks either side of the coupler, hoses and cables.
  commons_150153902 and commons_134710448 (Hayward, MacArthur, in sun): between the trucks the cases
  are dark grey with a brown film that is thickest low down; the trucks are browner; the third-rail
  shoe's arm is a pale slab just inside the third rail's cover.
"""
from __future__ import annotations

import bmesh
import bpy
import numpy as np

from fotf_layout import GAUGE, SILL_Z
from fotf_paint import blotches, rgb
from fotf_parts import WORK, Car, add_box, add_cyl, principled, prism, rounded, write_image

# ASSUMPTION for the D and E cars: 50 ft (15.24 m) between truck centres, the legacy cars'
# published figure. [BOOK86] BART Book 86, Vol. 1, Ch. 1 "General Information and
# Specifications", Rev. 0 Oct 2000, Table 1-3-1: "Truck spacing, center to center of trucks
# 50 feet" for the 75 ft A2 and B2 cars (NTSB docket copy: https://data.ntsb.gov/Docket/
# Document/docBLOB?ID=14154706). No figure is published for the D and E cars: searched
# in December 2026: bart.gov facts and car pages, Wikipedia, Bombardier and Alstom
# material, BART Facilities Standards and VTA design criteria, and the SCCFD BART Fire Manual
# (2016), which gives 55 ft between collector shoes and leaves the new cars to a later revision.
# The D car is 70 ft over couplers against the legacy 75 ft body, so its real spacing may be a
# little shorter.
TRUCK_CENTRES_APART = 15.24
WHEELBASE, WHEEL_R = 2.134, 0.381  # [BOOK86] legacy trucks: 7 ft wheelbase, 30 in new wheels (ASSUMED the same on D and E)
# Underfloor cases: (length, half width, bottom), front to rear, INVENTED after commons_81422304.
CASES = ((1.5, 1.30, 0.34), (0.9, 1.22, 0.42), (2.2, 1.30, 0.28), (0.7, 1.10, 0.45), (1.8, 1.30, 0.32), (1.2, 1.24, 0.40), (1.5, 1.30, 0.34))
CASE_GAP = 0.10
# The grime picture: its left half for the trucks, its right half for everything else. Each half is
# GRIME_LONG metres along the car and GRIME_HIGH up from the rail.
GRIME_LONG, GRIME_HIGH, GRIME_PX = 2.6, 0.80, (256, 64)
CASE_GREY, TRUCK_GREY, ROAD_DUST, TRUCK_RUST = rgb(66, 67, 68), rgb(62, 56, 50), rgb(112, 96, 78), rgb(104, 72, 46)


def grime_picture() -> np.ndarray:
    """Dark paint under brown road dust: patchy, thicker toward the rail. Colours by eye from the
    photos in the header, where almost all of this is in shade."""
    rng = np.random.default_rng(1215)
    w, h = GRIME_PX
    height = np.linspace(1, 0, h)[:, None]
    half = []
    for paint, dirt, base in ((TRUCK_GREY, TRUCK_RUST, 0.45), (CASE_GREY, ROAD_DUST, 0.25)):
        patches = 0.16 * blotches(rng, 24, 8, w // 2, h) + 0.08 * blotches(rng, 64, 3, w // 2, h)
        film = np.clip(base + 0.45 * (1 - height) + patches, 0, 1)
        half.append(paint + (dirt - paint) * film[..., None])
    return np.concatenate(half, axis=1)


def grime(car: Car, trucks: list[bpy.types.Object]) -> None:
    """Give the underframe material the grime picture and lay it on every part that wears it: along
    the car by distance, up by height above the rail (a face across the car takes x for distance)."""
    material = car.mats["underframe"]
    nodes, links = material.node_tree.nodes, material.node_tree.links
    picture = nodes.new("ShaderNodeTexImage")
    picture.image = write_image(grime_picture(), WORK / "tex" / "underframe.png")
    links.new(picture.outputs["Color"], principled(material).inputs["Base Color"])
    for obj in car.objects():
        if obj.type != "MESH" or material.name not in obj.data.materials:
            continue
        mesh, slot = obj.data, obj.data.materials.find(material.name)
        uv = (mesh.uv_layers.get("UVMap") or mesh.uv_layers.new(name="UVMap")).data
        left = 0.0 if obj in trucks else 0.5
        for poly in mesh.polygons:
            if poly.material_index != slot:
                continue
            points = [mesh.vertices[mesh.loops[i].vertex_index].co for i in poly.loop_indices]
            along = [p.x if abs(poly.normal.y) > 0.7 else p.y for p in points]
            shift = (min(along) * 1.7) % max(0.01, GRIME_LONG - (max(along) - min(along)))
            for i, p, a in zip(poly.loop_indices, points, along):
                u = min((a - min(along) + shift) / GRIME_LONG, 0.98)
                uv[i].uv = (left + 0.5 * max(u, 0.02), min(max(p.z / GRIME_HIGH, 0.02), 0.98))


def build_truck(car: Car, name: str, yc: float) -> bpy.types.Object:
    """One truck: two wheelsets, outside frames with a dropped middle, springs, motors, and the
    third-rail shoe beam on both sides. Only the treads, the shoes and their arms are bright."""
    bm = bmesh.new()
    axles = (yc - WHEELBASE / 2, yc + WHEELBASE / 2)
    for y in axles:
        add_cyl(bm, (0, y, WHEEL_R), 0.075, 2.0, "X", 0, 12)
        for s in (1, -1):
            add_cyl(bm, (s * (GAUGE / 2 + 0.0675), y, WHEEL_R), WHEEL_R, 0.135, "X", 0, 32)  # tread, inner face on the gauge line
            add_cyl(bm, (s * (GAUGE / 2 - 0.015), y, WHEEL_R), WHEEL_R + 0.027, 0.03, "X", 0, 32)  # flange
            add_cyl(bm, (s * 1.02, y, WHEEL_R), 0.13, 0.20, "X", 1, 14)  # axle box
            add_cyl(bm, (s * 1.02, y, WHEEL_R + 0.17), 0.10, 0.12, "Z", 1, 12)  # its rubber spring
        add_box(bm, (-0.50, y - 0.30, 0.22), (0.50, y + 0.30, 0.52), 1)  # motor and gear unit
    a, b = axles[0] - 0.28, axles[1] + 0.28
    side = rounded([(a, 0.50), (axles[0] + 0.30, 0.50), (yc - 0.45, 0.36), (yc + 0.45, 0.36), (axles[1] - 0.30, 0.50), (b, 0.50),
                    (b, 0.62), (yc + 0.50, 0.56), (yc - 0.50, 0.56), (a, 0.62)], 0.05, 1)
    for s in (1, -1):
        prism(bm, side, "YZ", *sorted((s * 0.95, s * 1.09)), 1)
        add_cyl(bm, (s * 1.02, yc, 0.62), 0.22, 0.12, "Z", 1, 16)  # air spring
        add_box(bm, (min(s * 1.12, s * 1.16), axles[0], 0.24), (max(s * 1.12, s * 1.16), axles[1], 0.30), 1)  # shoe beam
        add_box(bm, (min(s * 1.16, s * 1.34), yc - 0.14, 0.17), (max(s * 1.16, s * 1.34), yc + 0.14, 0.20), 0)  # the shoe
        for y in (yc - 0.6, yc + 0.6):
            add_box(bm, (min(s * 1.05, s * 1.14), y - 0.04, 0.26), (max(s * 1.05, s * 1.14), y + 0.04, 0.44), 1)
    add_box(bm, (-1.0, yc - 0.22, 0.36), (1.0, yc + 0.22, 0.58), 1)  # cross beam
    bm.normal_update()
    for face in bm.faces:  # the flat sides of the wheels are rusty, like the frames
        if face.material_index == 0 and abs(face.normal.x) > 0.9 and abs(face.calc_center_median().z - WHEEL_R) < 0.02:
            face.material_index = 1
    return car.add(name, bm, ["steel", "underframe"], smooth=40)


def build_running_gear(car: Car, centre: float) -> list[bpy.types.Object]:
    """Both trucks and the underfloor cases about the car's middle at y = centre."""
    trucks = [build_truck(car, name, centre + k * TRUCK_CENTRES_APART / 2) for name, k in (("truck_front", -1), ("truck_rear", 1))]
    bm = bmesh.new()
    y = centre - (sum(c[0] for c in CASES) + CASE_GAP * (len(CASES) - 1)) / 2
    for length, half, bottom in CASES:
        prism(bm, rounded([(-half, bottom), (half, bottom), (half, SILL_Z - 0.03), (-half, SILL_Z - 0.03)], 0.04, 1), "XZ", y, y + length, 0)
        for s in (1, -1):  # lids: a raised panel on each outer face, one for every 0.7 m
            for a, b in zip(*(np.linspace(y, y + length, max(1, round(length / 0.7)) + 1)[k] for k in (slice(None, -1), slice(1, None)))):
                add_box(bm, (min(s * half, s * (half + 0.012)), a + 0.04, bottom + 0.07), (max(s * half, s * (half + 0.012)), b - 0.04, SILL_Z - 0.08), 0)
        y += length + CASE_GAP
    for s in (1, -1):  # the beams that carry the floor between and beside the cases
        add_box(bm, (min(s * 0.9, s * 1.0), centre - 9.6, SILL_Z - 0.10), (max(s * 0.9, s * 1.0), centre + 9.6, SILL_Z - 0.03), 0)
    car.add("underfloor", bm, ["underframe"])
    grime(car, trucks)
    return trucks
