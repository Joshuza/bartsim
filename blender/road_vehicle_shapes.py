"""The cars build_road_vehicles.py models: the sizes and lines of each kind, as a table. In the game only the far grade,
past 75 m, is made from it; nearer by the bodies are those of road_vehicle_ready.py, at the same lengths.

No make or model is copied. Each kind has the overall size of a common car of that kind in California, so
it fits its lane and its parking bay, and generic lines of its own. What sold here in 2025 is from the
California New Car Dealers Association's Auto Outlook, 4Q 2025
(https://www.cncda.org/wp-content/uploads/Cal-Covering-4Q-25.pdf). Length x width x height, wheelbase, in
inches unless marked mm; widths leave out the mirrors:
  sedan_compact   184.8 x 70.9 x 55.7, 107.7   Honda Civic sedan (https://www.hondainfocenter.com/2025/Civic-Hatchback/Feature-Guide/Civic-Hatchback-Specifications
                                               for the hatch, which shares all but the length)
  hatch           168.8 x 70.4 x 57.6, 103.6   Volkswagen Golf GTI (https://www.edmunds.com/volkswagen/golf-gti/2024/st-402010169/features-specs)
  sedan_mid       4920 x 1840 x 1445 mm, 2825  Toyota Camry (https://www.carexpert.com.au/toyota/camry/2025/dimensions)
  sedan_electric  4694 x 1850 x 1443 mm, 2875  Tesla Model 3 (https://www.tesla.com/ownersmanual/2017_2023_model3/en_cn/GUID-56562137-FC31-4110-A13C-9A9FC6657BF0.html;
                                               the manual's width is with mirrors, so 1850 is a guess)
  hatch_electric  163.2 x 69.5 x 63.4, 102.4   Chevrolet Bolt EV (https://www.edmunds.com/chevrolet/bolt-ev/2023/features-specs)
  crossover_electric
                  4797 x 1920 x 1624 mm, 2890  Tesla Model Y (https://www.tesla.com/ownersmanual/modely/en_gb/GUID-1E76B638-7B12-4D9A-8767-94B7F1E92A0E.html;
                                               width as above)
  crossover       180.9 x 73.0 x 67.0, 105.9   Toyota RAV4 (https://www.kbb.com/toyota/rav4/2025/specs/)
  suv_large       210.7 x 81.0 x 75.8, 120.9   Chevrolet Tahoe (https://www.iseecars.com/car/2024-chevrolet-tahoe-dimensions)
  pickup          231.7 x 79.9 x 77.2, 145     Ford F-150, four doors (https://www.iseecars.com/car/2025-ford-f__150-dimensions)
  minivan         203.7 x 78.5 x 69.7, 120.5   Toyota Sienna (https://www.kbb.com/toyota/sienna/2025/specs/)
  van             235.5 x 81.3 x 86.6           as long as a Ford Transit, with the ordinary roof of the model it stands for
                                               (road_vehicle_ready.py)
The lines between those sizes (shoulder, pillars, lamps) are drawn by eye.

How to read a kind. x is forward from the middle of the car. `shoulder` is the height of the body's upper
edge along the car, from tail to nose. `nose` and `tail` say how far each height of the bumpers lies back
from the very end (height 0 at the sill, 1 at the shoulder); `flank` is the half width there, as a share.
`screen` and `back` are the foot and head of the windscreen and of the rear window, on the middle line.
`panes` are the side windows, as shares of the side from front to rear. `doors` are the gaps between doors;
a van's are places along it, in metres. `lid` is the gap round the boot lid or hatch: how far out its sides are, as a share, and the height of its foot.
"""

FLANK = [(0, .925), (.22, .985), (.5, 1.0), (.78, .985), (1, .945)]
TALL_FLANK = [(0, .94), (.2, .985), (.55, 1.0), (.85, .99), (1, .96)]

CARS = {
    # A short boot under a quick rear window, and a black grille.
    "sedan_compact": dict(
        size=(4.694, 1.80, 1.415), axles=(1.435, -1.30), wheel=.325, sill=.17,
        shoulder=[(-2.35, 1.03), (-1.9, 1.04), (-1.2, .98), (0, .915), (.9, .885), (1.5, .84), (2.0, .78), (2.35, .70)],
        nose=[(0, .10), (.2, .02), (.45, 0), (.75, .05), (1, .20)], tail=[(0, .14), (.3, .02), (.6, .02), (.88, 0), (1, .04)], flank=FLANK,
        ends=((3.0, .62), (3.6, .42)), screen=(1.22, .24), back=(-2.00, -1.12), house=(.885, .63), roof=[(.3, -.03), (-.25, 0), (-1.1, -.075)],
        lamp=(.54, .74, .91), tails=(.56, .62, .86)),
    # Three clear boxes: an upright cabin with a window behind the rear door, and a long flat boot.
    "sedan_mid": dict(
        size=(4.92, 1.84, 1.445), axles=(1.50, -1.325), wheel=.335, sill=.17,
        shoulder=[(-2.46, .99), (-2.0, 1.02), (-1.3, .99), (0, .945), (.95, .925), (1.6, .895), (2.1, .85), (2.46, .78)],
        nose=[(0, .10), (.2, .02), (.42, 0), (.75, .04), (1, .16)], tail=[(0, .16), (.3, .02), (.6, 0), (.85, .03), (1, .09)], flank=FLANK,
        ends=((3.1, .60), (3.8, .42)), screen=(1.18, .30), back=(-1.74, -1.12), house=(.885, .66), roof=[(.3, -.02), (-.3, 0), (-1.1, -.03)],
        lamp=(.56, .72, .90), tails=(.44, .70, .88)),
    # One arc from the nose over a glass roof to a high short tail.
    "sedan_electric": dict(
        size=(4.694, 1.85, 1.443), axles=(1.505, -1.37), wheel=.34, sill=.15,
        shoulder=[(-2.35, 1.04), (-1.95, 1.04), (-1.2, .985), (0, .92), (.9, .89), (1.6, .80), (2.0, .72), (2.35, .63)],
        nose=[(0, .06), (.25, 0), (.5, .02), (.8, .10), (1, .28)], tail=[(0, .14), (.3, .03), (.6, .04), (.88, 0), (1, .03)], flank=FLANK,
        ends=((2.6, .82), (3.0, .52)), screen=(1.62, .34), back=(-2.14, -1.02), house=(.885, .60), roof=[(.4, -.035), (-.1, 0), (-1.0, -.10)],
        lamp=(.56, .75, .89), tails=(.56, .76, .90), electric=True),
    # The roof runs level to the tail and drops nearly straight; the hatch holds the rear window.
    "hatch": dict(
        size=(4.288, 1.788, 1.463), axles=(1.35, -1.281), wheel=.325, sill=.17,
        shoulder=[(-2.14, 1.02), (-1.7, 1.02), (-1.1, .985), (0, .945), (.85, .92), (1.4, .88), (1.8, .82), (2.14, .74)],
        nose=[(0, .10), (.2, .02), (.45, 0), (.75, .04), (1, .16)], tail=[(0, .10), (.28, .01), (.6, 0), (.85, .02), (1, .05)], flank=FLANK,
        ends=((3.1, .58), (4.4, .32)), screen=(1.10, .22), back=(-2.05, -1.70), house=(.89, .68), roof=[(.3, -.025), (-.35, 0), (-1.7, -.035)],
        lamp=(.56, .70, .90), tails=(.62, .58, .90)),
    # Taller and shorter still, with a short steep bonnet and the cabin well forward.
    "hatch_electric": dict(
        size=(4.145, 1.765, 1.61), axles=(1.30, -1.301), wheel=.325, sill=.18,
        shoulder=[(-2.07, 1.12), (-1.6, 1.12), (-1.0, 1.07), (0, 1.01), (.9, .98), (1.4, .93), (1.75, .86), (2.07, .76)],
        nose=[(0, .07), (.25, 0), (.5, .01), (.8, .07), (1, .22)], tail=[(0, .10), (.28, .01), (.6, 0), (.85, .02), (1, .05)], flank=TALL_FLANK,
        ends=((2.9, .62), (4.2, .32)), screen=(1.46, .54), back=(-1.99, -1.62), house=(.89, .67), roof=[(.5, -.035), (-.2, 0), (-1.6, -.06)],
        lamp=(.60, .70, .88), tails=(.60, .70, .92), electric=True),
    "crossover_electric": dict(
        size=(4.797, 1.92, 1.624), axles=(1.50, -1.39), wheel=.36, sill=.19,
        shoulder=[(-2.40, 1.14), (-1.9, 1.14), (-1.2, 1.08), (0, 1.03), (.95, 1.0), (1.65, .93), (2.1, .85), (2.40, .76)],
        nose=[(0, .06), (.25, 0), (.5, .02), (.8, .12), (1, .30)], tail=[(0, .14), (.3, .02), (.6, .02), (.85, 0), (1, .06)], flank=FLANK,
        ends=((2.6, .82), (3.2, .50)), screen=(1.60, .46), back=(-2.26, -1.52), house=(.885, .63), roof=[(.5, -.04), (-.2, 0), (-1.5, -.10)],
        lamp=(.56, .75, .89), tails=(.50, .74, .86), electric=True),
    "crossover": dict(
        size=(4.595, 1.855, 1.70), axles=(1.38, -1.31), wheel=.365, sill=.24,
        shoulder=[(-2.30, 1.16), (-1.8, 1.17), (-1.1, 1.13), (0, 1.09), (.9, 1.07), (1.5, 1.04), (2.0, .97), (2.30, .88)],
        nose=[(0, .12), (.2, .02), (.5, 0), (.8, .03), (1, .13)], tail=[(0, .14), (.3, .02), (.6, 0), (.85, .02), (1, .06)], flank=TALL_FLANK,
        ends=((3.4, .55), (4.2, .34)), screen=(1.26, .42), back=(-2.16, -1.62), house=(.90, .69), roof=[(.45, -.03), (-.4, 0), (-1.6, -.05)],
        lamp=(.56, .70, .88), tails=(.52, .62, .90), clad=True),
    "suv_large": dict(
        size=(5.35, 2.06, 1.925), axles=(1.62, -1.45), wheel=.41, sill=.30,
        shoulder=[(-2.67, 1.28), (-2.1, 1.28), (-1.2, 1.26), (0, 1.25), (1.0, 1.24), (1.8, 1.22), (2.3, 1.17), (2.67, 1.08)],
        nose=[(0, .10), (.2, .02), (.5, 0), (.85, .02), (1, .09)], tail=[(0, .12), (.25, .02), (.6, 0), (.85, .02), (1, .05)], flank=TALL_FLANK,
        ends=((4.2, .48), (5.0, .28)), screen=(1.36, .62), back=(-2.54, -2.26), house=(.91, .74), roof=[(.6, -.02), (-.5, 0), (-2.2, -.03)],
        lamp=(.62, .60, .86), tails=(.80, .45, .95)),
    "pickup": dict(
        size=(5.885, 2.03, 1.96), axles=(1.985, -1.70), wheel=.41, sill=.36,
        shoulder=[(-2.94, 1.34), (-1.0, 1.33), (0, 1.29), (1.2, 1.28), (2.0, 1.27), (2.6, 1.24), (2.94, 1.15)],
        nose=[(0, .12), (.2, .02), (.5, 0), (.85, .01), (1, .07)], tail=[(0, .16), (.2, .04), (.4, 0), (1, .02)], flank=TALL_FLANK,
        ends=((4.6, .46), (9.0, .12)), screen=(1.66, .96), back=(-.86, -.62), house=(.91, .72), roof=[(.9, -.02), (.2, 0), (-.6, -.02)],
        lamp=(.64, .62, .88), tails=(.88, .48, .96), bed=(-.98, -2.82, .80)),
    "minivan": dict(
        size=(5.174, 1.994, 1.77), axles=(1.60, -1.46), wheel=.35, sill=.18,
        shoulder=[(-2.58, 1.13), (-1.9, 1.14), (-1.0, 1.10), (0, 1.07), (1.0, 1.05), (1.7, 1.0), (2.2, .93), (2.58, .84)],
        nose=[(0, .08), (.2, .01), (.45, 0), (.75, .05), (1, .20)], tail=[(0, .12), (.3, .02), (.6, 0), (.85, .02), (1, .06)], flank=TALL_FLANK,
        ends=((3.0, .68), (4.4, .34)), screen=(1.78, .72), back=(-2.46, -2.06), house=(.90, .70), roof=[(.8, -.05), (-.3, 0), (-2.0, -.05)],
        lamp=(.58, .70, .90), tails=(.60, .60, .86)),
    "van": dict(
        size=(5.98, 2.06, 2.20), axles=(1.893, -1.728), wheel=.419, sill=.24,
        shoulder=[(-2.99, 1.22), (0, 1.22), (1.4, 1.20), (2.0, 1.12), (2.7, 1.02), (2.99, .92)],
        nose=[(0, .08), (.2, .01), (.5, 0), (.8, .03), (1, .14)], tail=[(0, .10), (.12, .01), (.4, .05), (1, .06)], flank=TALL_FLANK,
        ends=((3.4, .60), (9.0, .16)), screen=(1.95, 1.15), back=(-2.93, -2.86), house=(.95, .82), roof=[(1.2, -.05), (.4, 0), (-2.8, -.03)],
        pane=(1.75, .55), lamp=(.64, .62, .94), tails=(.88, .40, .92), van=True),
}
