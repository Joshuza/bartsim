"""Where San Bruno station comes up through the street, for the scripts that lay the street and cut it:
pipeline/san_bruno_ground.py, pipeline/street_surfaces.py, pipeline/mouth_ground.py and blender/build_red_ground.py.

s along assets/sf/centerline_red.json, l metres left of the Richmond-bound track, u metres over its rail.
"""
TILES = ("near_s-12500", "near_s-12000")  # the ground tiles the station lies under
STATION_S = (-12107.6, -11852.14)  # its box, from headwall to headwall (build_station_san_bruno.py gap)
BOX_L = (-2.4, 14.2)  # between the box's two walls
STREET_U = 8.6  # the hall's floor and the plain top of the box (san_bruno_hall.py FLOOR_U)
# What the station's model draws at street level itself, as (s0, s1, l0, l1): the hall, and the three openings to the sky with
# their parapets (san_bruno_roof.py OPENINGS, san_bruno_hall.py HALL and WALLS). Each edge lies 5 to 7 cm inside the model's concrete,
# which is higher there, so no slit stays open.
HALL = (-12021.68, -11915.0, -2.35, 16.05)
# The first opening's side bay starts 4.7 m after its end: before it only the box itself is cut out.
CUTS = ((-12053.7, -12048.9, -2.35, 14.15), (-12048.9, -12021.68, -2.35, 16.5), HALL, (-11915.0, -11904.3, -2.35, 16.5), (-11883.0, -11872.3, -2.35, 16.5))
