"""The delivery truck, the semi and the three buses of build_road_vehicles.py.

Their sizes:
  box_truck  a cab-over with a 16 ft box on a 150 in wheelbase, cab 81.3 in wide and 91 in high
             (https://www.isuzucv.com/pdfs/2027_Pocket_Guide.pdf); the box's height is a guess
  semi       a 72 in sleeper tractor: 4.52 m from bumper to cab back with a 60 in one, 4.07 m high
             (https://www.freightliner.com.au/siteassets/documents/cascadia-spec-sheet-126-2024.pdf), plus a foot;
             the trailer is 53 ft by 102 in by 13 ft 6 in. It has the side skirts most need in California
             (https://www.truckinginfo.com/156547/a-look-at-the-california-compliant-trailer), and its wheels
             stand well forward, as the state allows 40 ft from the kingpin to the last axle (Vehicle Code 35400)
  buses      40 ft by 102 in (https://www.actransit.org/gillig-40-footer), 116 in high on a 284 in
             wheelbase (https://en.wikipedia.org/wiki/Gillig_Low_Floor); the pods on the roof stand above that, by eye
The buses' colours are plain versions of the liveries in Wikimedia Commons photographs (AC Transit 1631, Muni
8004, SamTrans 429): no names, numbers or marks. Their signs say NOT IN SERVICE, so they name no route: the one over
the windscreen and the side sign at the top of the first window behind the front door, where a transit bus shows its
route to the people at the stop (https://en.wikipedia.org/wiki/Destination_sign).
The box truck carries the lamps of a truck 80 in or more wide (49 CFR 393.11, FMVSS 108 Table I): amber clearance lamps
at the box's front top corners, three red identification lamps in the middle of its rear top and a red clearance lamp
either side of them, an amber side marker near the front of each side and a red one near the rear
(https://www.law.cornell.edu/cfr/text/49/393.11).
"""
from road_vehicle_kit import Area, Soup
from road_vehicle_parts import ARCH_SIDES, Stack, arch_trim, lit_sign, mirror, plate, side_sign, solid, upright, wheel, wiper


def box_truck(grade: str) -> list:
    front, back, r = 3.6, -3.55, .39
    cab = upright(1.75, front, 1.03, .50, 2.27, ((4.0, .28), (9.0, .10)), [
        Area("f", 0, 1, .50, .74, "plastic", 1), Area("f", .62, .96, .80, 1.0, "beam", 1), Area("f", 0, .55, .86, 1.12, "gloss", 1),
        Area("f", 0, .95, 1.30, 2.06, "glass"), Area("s", 2.92, 2.20, 1.30, 2.06, "glass"), Area("s", 2.10, 2.088, .6, 2.05, "seal", 2)],
        nose=((0, .02), (.3, 0), (.45, .03), (1, .40)), flank=((0, .97), (.4, 1), (1, .90)))
    s = Soup()
    s.box(back, 1.60, -1.22, 1.22, 1.00, 3.40, "white")
    s.box(back + .1, 1.9, -.45, .45, .55, 1.0, "under")
    if grade != "far":
        for z0, z1 in ((.985, 1.03), (3.36, 3.41)):  # the frame round the box
            s.box(back - .012, 1.612, -1.232, 1.232, z0, z1, "steel")
        s.box(back - .015, back + .05, .86, 1.12, .78, .94, "tail", mirror=True)
        s.box(back - .02, back + .06, -1.1, 1.1, .50, .62, "plastic")
        s.face([(back - .014, y, z) for y, z in ((1.1, 1.1), (-1.1, 1.1), (-1.1, 3.25), (1.1, 3.25))], "silver")  # the roll-up door
        mirror(s, 3.05, 1.06, 1.45, (.10, .20, .42), "plastic")
        for x in (back, 1.54):  # the posts at the box's corners
            s.box(x - .012, x + .06, 1.21, 1.234, 1.0, 3.40, "steel", mirror=True)
        s.box(back + .06, 1.54, 1.22, 1.236, 1.52, 1.60, "steel", mirror=True)  # the rub rail along each side
        s.box(back - .016, back - .006, -.24, .24, 3.29, 3.35, "tail")  # three identification lamps, joined at this size
        s.box(back - .016, back - .006, 1.02, 1.14, 3.29, 3.35, "tail", mirror=True)  # the rear clearance lamps
        s.box(1.60, 1.616, 1.02, 1.14, 3.29, 3.35, "amber", mirror=True)  # the front clearance lamps, over the cab
        s.box(1.30, 1.44, 1.232, 1.242, 1.12, 1.18, "amber", mirror=True)  # side markers
        s.box(back + .14, back + .28, 1.232, 1.242, 1.12, 1.18, "tail", mirror=True)
        s.box(back - .24, back + .02, -.95, .95, .44, .50, "steel")  # the step under the door
    if grade == "close":
        for y in (-.08, .08):  # the gaps between the identification lamps
            s.box(back - .018, back - .016, y - .03, y + .03, 3.285, 3.355, "seal")
        s.box(back - .03, back - .016, -.12, .12, 1.16, 1.22, "chrome")  # the door's handle
        for y in (1.15, -1.15):  # grab handles either side of the door
            s.box(back - .05, back - .016, y - .015, y + .015, 1.25, 2.45, "chrome")
        s.box(.25, 1.10, -1.02, -.66, .42, .80, "chrome")  # the fuel tank, on the right
        for k in range(1, 5):
            z = 1.1 + 2.15 * k / 5
            s.box(back - .018, back, -1.1, 1.1, z - .008, z + .008, "seal")
        s.box(back - .02, back - .012, .88, .98, .80, .92, "reverse", mirror=True)
        plate(s, back - .025, .66, -1)
        plate(s, front + .012, .56, 1)
        wiper(s, cab, "f", (-.70, .48), (-.08, .50))
        wiper(s, cab, "f", (.05, .48), (.68, .50))
    for x, y, width in ((2.50, 1.02, .24), (-1.31, 1.14, .5)):
        wheel(s, x, y, r, width, grade, "steel")
    return [solid(cab, grade, ((2.50, r),), sunk=("glass",)), s.to_object("box")]


def tractor(grade: str, r: float) -> list:
    """The semi's bonnet, and its cab with the sleeper and the tall roof that clears the trailer. The cab's foot
    stands back from the front wheel, or the sim would take it for part of the wheel and turn it."""
    front, cab_back = 10.95, 6.13
    hood = upright(9.1, front, 1.08, .42, 1.78, ((2.6, 1.0), (9.0, .1)), [
        Area("f", 0, 1, .42, .66, "plastic", 1), Area("f", 0, .46, .74, 1.48, "gloss", 1), Area("f", .62, .97, 1.02, 1.26, "beam", 1), Area("f", 0, .50, 1.48, 1.53, "chrome", 2)],
        nose=((0, .03), (.2, 0), (.6, .08), (1, .42)), flank=((0, 1), (.5, 1), (1, .78)), crown=.10)
    cab = upright(cab_back, 9.55, 1.23, .62, 3.95, ((2.8, .62), (9.0, .1)), [
        Area("f", 0, .97, 1.86, 2.68, "glass"), Area("s", 8.72, 7.95, 1.86, 2.68, "glass"), Area("s", 8.9, 6.3, .62, .95, "plastic", 1),
        Area("s", 7.82, 7.808, .95, 2.75, "seal", 2), Area("s", 7.2, 6.7, 2.0, 2.45, "glass", 2)],
        nose=((0, .47), (.15, 0), (.36, .04), (.64, .46), (1, 1.25)), flank=((0, 1), (.7, 1), (1, .90)), crown=.05)
    return [solid(hood, grade, ((9.70, r),)), solid(cab, grade, sunk=("glass",))]


def semi(grade: str) -> list:
    """The semi's tractor, in the place it has ahead of the trailer: it turns about the kingpin, over its rear axles."""
    r = .51
    s = Soup()
    s.box(2.6, 9.0, -.45, .45, .62, 1.10, "under")
    if grade != "far":
        s.box(2.55, 2.62, .78, 1.2, .74, .88, "tail", mirror=True)
        s.box(2.6, 5.2, .60, 1.22, 1.06, 1.09, "plastic", mirror=True)  # the mudguards over its rear wheels
        mirror(s, 8.75, 1.30, 1.75, (.12, .20, .62), "plastic")
        s.box(6.3, 8.0, 1.0, 1.21, .40, .86, "chrome", mirror=True)  # fuel tanks
    for x in (9.70, 4.55, 3.22):
        wheel(s, x, 1.22 if x < 9 else 1.12, r, .58 if x < 9 else .30, grade, "steel")
    return [*tractor(grade, r), s.to_object("chassis")]


def trailer(grade: str) -> list:
    """The semi's trailer, in the same frame as the tractor when the two are in line."""
    tail, trailer, r = -10.95, 5.20, .51
    s = Soup()
    s.box(tail, trailer, -1.295, 1.295, 1.16, 4.11, "white")
    s.box(tail + .3, -4.6, -.45, .45, .62, 1.16, "under")
    s.box(-5.3, 2.4, 1.20, 1.23, .38, 1.16, "white", mirror=True)  # the skirts
    if grade != "far":
        for z0, z1 in ((1.14, 1.26), (4.03, 4.12)):
            s.box(tail - .012, trailer + .012, -1.305, 1.305, z0, z1, "steel")
        s.box(tail - .02, tail + .06, .78, 1.2, 1.00, 1.14, "tail", mirror=True)
        s.box(tail - .02, tail + .06, -1.15, 1.15, .50, .60, "steel")
        s.box(tail, tail + .08, .55, .65, .55, 1.16, "steel", mirror=True)
        s.box(1.55, 1.67, .62, .76, .30, 1.16, "steel", mirror=True)  # the legs it stands on when it is parked
    if grade == "close":
        s.box(tail - .018, tail, -.012, .012, 1.3, 4.0, "seal")
        for k in range(1, 13):  # the posts along the trailer's sides
            x = tail + (trailer - tail) * k / 13
            s.box(x - .02, x + .02, 1.295, 1.303, 1.26, 4.03, "silver", mirror=True)
        plate(s, tail - .03, .66, -1)
    for x in (-6.55, -7.85):
        wheel(s, x, 1.22, r, .58, grade, "steel")
    return [s.to_object("trailer")]


LIVERIES = {  # the body's colour, then bands along it: bottom and top above the road, colour
    "actransit": ("white", ((1.06, 1.30, "green"),)),
    "muni": ("silver", ((.32, .86, "red"), (2.50, 2.80, "red"))),
    "samtrans": ("white", ((.32, 1.10, "blue"), (1.10, 1.24, "red"))),
}
BUS_HALF, BUS_FRONT, BUS_LOW, BUS_HIGH = 1.295, 6.095, .32, 2.80
BUS_AXLES = ((BUS_FRONT - 2.25, .49), (BUS_FRONT - 2.25 - 7.21, .49))
BUS_DOORS = ((5.45, 4.55), (-.35, -1.5))  # on the kerb side
PILLARS = (4.35, 2.95, 1.5, .05, -1.4, -2.85, -4.0)


def bus_shell(livery: str, grade: str) -> Stack:
    base, bands = LIVERIES[livery]
    ahead, behind = BUS_FRONT - .38, -BUS_FRONT + .16
    areas = [Area("s", ahead, behind, z0, z1, colour) for z0, z1, colour in bands]
    areas += [
        Area("s", ahead - .25, behind + 1.1, 1.42, 2.40, "glass"), Area("s", ahead, ahead - .12, 1.18, 2.40, "glass", 2),
        Area("f", 0, 1, BUS_LOW, .62, "plastic", 1), Area("r", 0, 1, BUS_LOW, .66, "plastic", 1),
        Area("f", 0, 1, 1.42, 2.40, "glass"), Area("f", 0, 1, 1.18, 1.42, "glass", 1), Area("f", 0, 1, 2.40, 2.72, "gloss", 1),
        Area("f", 0, .008, 1.18, 2.40, "seal", 2),  # the windscreen is in two halves
        Area("f", .58, .94, .72, .96, "lamp", 2), Area("f", .62, .90, .76, .92, "beam", 1),
        Area("r", 0, .84, 1.42, 2.40, "gloss"), Area("r", 0, .84, 2.40, 2.62, "gloss", 1),
        Area("r", .84, .96, .85, 1.40, "tail", 1), Area("r", .84, .96, 1.04, 1.21, "amber", 2), Area("r", .84, .96, .85, 1.02, "reverse", 2)]
    areas += [Area("s", x + .035, x - .035, 1.42, 2.40, "gloss", 2) for x in PILLARS]
    areas += [Area("s", ahead - .25, behind + 1.1, 2.05, 2.09, "gloss", 2)]  # the windows open above this bar
    areas += [Area("s", x + .006, x - .006, BUS_LOW, 1.40, "seal", 2) for x in (2.95, 1.5, .05, -2.3, -4.4)]  # the skirt's panels
    areas += [Area("s", -4.6, -5.6, .80, 1.22, "plastic", 2)]  # the engine's side grille
    areas += [Area("r", 0, .62, .76 + k * .075, .80 + k * .075, "seal", 2) for k in range(8)]  # the slats of its door
    if grade == "mid":
        areas.append(Area("f", 0, .50, 2.53, 2.59, "sign", 1))
    return upright(-BUS_FRONT, BUS_FRONT, BUS_HALF, BUS_LOW, BUS_HIGH, ((6.0, .38), (10.0, .16)), areas, base, .13,
                   nose=((0, .04), (.2, 0), (.5, .03), (1, .16)), flank=((0, .99), (.4, 1), (.85, .985), (1, .955)))


def roof_pods(livery: str, grade: str) -> list:
    """The air conditioning over the middle and the batteries or the hybrid drive toward the back."""
    base = LIVERIES[livery][0]
    back = upright(-5.35, -2.2, .98, 2.78, 3.14, ((3.0, .5), (4.0, .3)), [Area("s", -2.9, -4.9, 2.95, 3.08, "plastic", 1)], base, .05, flank=((0, 1), (1, .90)))
    if grade == "far":
        return [solid(back, grade)]
    middle = upright(.2, 2.5, .86, 2.82, 3.05, ((3.0, .4), (3.0, .4)), [], base, .04, flank=((0, 1), (1, .88)))
    return [solid(back, grade), solid(middle, grade)]


def bus_doors(soup: Soup) -> None:
    """Two doors of two leaves, each a pane in a black frame."""
    for x0, x1 in BUS_DOORS:
        soup.face([(x, -BUS_HALF - .004, z) for x, z in ((x1, .42), (x0, .42), (x0, 2.42), (x1, 2.42))], "seal")
        middle = (x0 + x1) / 2
        for a, b in ((x0 - .06, middle + .04), (middle - .04, x1 + .06)):
            soup.face([(x, -BUS_HALF - .012, z) for x, z in ((b, .52), (a, .52), (a, 2.34), (b, 2.34))], "glass")


def bus(livery: str, grade: str) -> list:
    s, body = Soup(), bus_shell(livery, grade)
    if grade != "far":
        bus_doors(s)
        mirror(s, BUS_FRONT - .1, BUS_HALF - .06, 1.75, (.10, .24, .44), "plastic")
    if grade == "close":
        for x, r in BUS_AXLES:
            arch_trim(s, x, r, r + .07, body, ARCH_SIDES["close"] // 2)
        plate(s, -BUS_FRONT - .012, .70, -1)
        lit_sign(s, body, "NOT IN SERVICE", .60, (2.49 - BUS_LOW) / (BUS_HIGH - BUS_LOW), (2.63 - BUS_LOW) / (BUS_HIGH - BUS_LOW))
        side_sign(s, body, "NOT IN SERVICE", 3.10, 4.20, (2.16 - BUS_LOW) / (BUS_HIGH - BUS_LOW), (2.33 - BUS_LOW) / (BUS_HIGH - BUS_LOW))
        wiper(s, body, "f", (-.75, .37), (-.10, .40))
        wiper(s, body, "f", (.75, .37), (.10, .40))
        for z in (.62, .78):  # the folded rack for two bicycles on the front bumper
            s.box(BUS_FRONT + .02, BUS_FRONT + .05, -.80, .80, z, z + .03, "steel")
        s.box(BUS_FRONT - .02, BUS_FRONT + .05, .30, .33, .56, .82, "steel", mirror=True)
    for x, r in BUS_AXLES:
        wheel(s, x, BUS_HALF + (.008 if grade == "far" else -.03), r, .30 if x > 0 else .58, grade, "steel")
    return [solid(body, grade, BUS_AXLES, sunk=("glass",)), *roof_pods(livery, grade), s.to_object("trim")]


TRUCKS = {
    "box_truck": box_truck,
    "semi": semi,
    "trailer": trailer,
    **{f"bus_{livery}": (lambda grade, livery=livery: bus(livery, grade)) for livery in LIVERIES},
}
