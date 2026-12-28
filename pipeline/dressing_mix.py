"""What each Red Line station has standing, hanging and lying about, as its photos show it. pipeline/place_dressing.py finds the places.

SEEN is the kinds of things a photo of that station shows, how many of them by eye, with the photo's name (data/reference/stations/<station>/ and data/stations/<station>/).
USUAL is what no photo on hand shows there, but which other BART stations' photos do or any station has: [ASSUMED], and kept few.
Cameras, hanging signs and advert frames are in the station models already, so they are only listed where a model lacks them.
The notices hang on walls and piers, never on legs on the platform, where they were in riders' way.
Nothing thrown away lies about: no cups, papers, gum or spills.
"spots" are what goes to one part of a platform first, where a rider otherwise looks along bare walls and floor: kind, metres along from
the platform's middle, metres from the track. They count toward the numbers above them.
"bare" is a piece of wall a film shows empty: metres along from the middle, from the track, and how far round.
The names are the kinds of blender/build_station_dressing.py; notice, case, gum, scuff and streaks stand for all of their versions.
"""

# marks on the floor and on the walls: how many, for a station of this floor
POLISHED = {"scuff": 44, "worn": 22, "streaks": 12, "smear": 8}  # marble and terrazzo, which are buffed
TILED = {"scuff": 44, "worn": 30, "streaks": 14, "smear": 10}
OPEN = {"scuff": 28, "worn": 36}  # bare concrete in the open air, with no wall across the track
FRESH = {"scuff": 26, "worn": 12}

MIX = {
    "Embarcadero": {"marks": POLISHED, "seen": {
        "pigeon": 1,  # APigeonWaitingForATrainAtEmbarcaderoStation
        "danger": 2, "warning": 1,  # Transbay_tube_east_tube_from_Embarcadero_station
        "case": 5,  # Embarcadero_BART_station_platform_1, the blue notice on the pier
        "outlet": 3, "no_smoking": 1,  # Antioch_bound_train July 2020
    }, "usual": {"notice": 7, "call_box": 2, "hose_cabinet": 4, "extinguisher": 1, "alarm": 2, "junction_box": 2}},
    "Montgomery Street": {"marks": TILED, "seen": {
        "cone": 1,  # Montgomery_Station_45241012545, by the elevator
        "junction_box": 3, "warning": 1,  # BART_platform_at_Montgomery_Street_station_May_2005
        "no_smoking": 1,
    }, "usual": {"notice": 8, "call_box": 2, "hose_cabinet": 4, "alarm": 2, "case": 5}},
    "Powell Street": {"marks": TILED, "seen": {
        "cone": 2,  # Powell_Station_44337524300
        "wet_floor": 1,  # Powell_Station_46154636131, the yellow folding sign
        "junction_box": 2, "danger": 1,  # Powell_Station_46154579251
    }, "usual": {"notice": 10, "call_box": 2, "hose_cabinet": 4, "extinguisher": 1, "alarm": 2, "no_smoking": 2, "case": 6},
        "spots": [("case", 67, 4), ("wet_floor", -3, 4.2), ("hose_cabinet", 72, 4)]},
    "Civic Center / UN Plaza": {"marks": POLISHED | {"streaks": 18, "smear": 14},  # San_Francisco_Civic_Center_BART_with_new_electrical_insulators, Civic_Center_UN_Plaza_BART_2022
        "seen": {
            "bicycle": 1,  # San_Francisco_Civic_Center_BART_with_smoke, Civic_Center_Station_46104314362
            "warning": 2, "notice": 8,  # BART_Yellow_Line_train_approaching_Civic_Center_January_2026
            "no_smoking": 1,
        }, "usual": {"cart": 1, "call_box": 2, "hose_cabinet": 3, "alarm": 2, "case": 5, "cone": 1},
        "bare": [(-104, 4.0, 2.0)]},  # the south end wall beside the gate, BART's Cab Cam 2025
    "16th Street / Mission": {"marks": TILED | {"streaks": 18}, "seen": {
        "warning": 1, "notice": 7,  # Platform_and_Arrival_Display_at_16th_St_Mission_Station_October_2021
        "case": 5,  # Antioch_train_at_16th_Street_Mission_station_October_2020
    }, "usual": {"call_box": 2, "hose_cabinet": 4, "alarm": 2, "no_smoking": 2, "cone": 1, "outlet": 2}},
    "24th Street / Mission": {"marks": TILED | {"streaks": 18}, "seen": {
        "cone": 2, "call_box": 2, "notice": 7,  # 24th_Street_Mission_Station_2972_10 and 2975_13
    }, "usual": {"hose_cabinet": 3, "alarm": 2, "no_smoking": 2, "case": 4},
        "bare": [(-107, 4.6, 2.6)]},  # the south end wall, BART's Cab Cam 2025: one pink notice
    "Glen Park": {"marks": POLISHED | {"streaks": 14}, "seen": {
        "no_smoking": 6, "notice": 5, "outlet": 4,  # Southbound_train_at_Glen_Park_station_March_2018: on the piers
        "horn": 5, "speaker": 2,  # Northbound_train_at_Glen_Park_station_March_2018, Glen_Park_station_skylight
    }, "usual": {"call_box": 1, "hose_cabinet": 4, "alarm": 1, "case": 5}},
    "Balboa Park": {"marks": TILED | {"streaks": 0, "smear": 0}, "seen": {
        "cone": 3,  # South_end_of_Balboa_Park_station_platform_March_2018
        "case": 5, "notice": 5,  # Balboa_Park_station_platform_with_bench_March_2018: the white sheet on the pier
        "pipe_run": 2,  # Concrete_wall_detail_at_Balboa_Park_station_March_2018
    }, "usual": {"pigeon": 4, "call_box": 2, "alarm": 2, "no_smoking": 2, "hose_cabinet": 4}},
    "Daly City": {"marks": OPEN, "seen": {
        "cone": 2,  # BART_trains_at_Daly_City_January_2026
        "alarm": 4, "notice": 4,  # Platforms_1_and_2_of_Daly_City_station_north and _south August 2026
    }, "usual": {"camera_box": 4, "pigeon": 4, "call_box": 1, "extinguisher": 1, "no_smoking": 2, "bin_square": 1}},
    "Colma": {"marks": OPEN, "seen": {
        "cone": 3,  # Under_the_mezzanine_at_Colma_station_March_2018
        "alarm": 2, "case": 3, "pipe_run": 1,  # Platforms_and_fare_mezzanine_at_Colma_station_March_2018
    }, "usual": {"camera_dome": 4, "pigeon": 3, "notice": 4, "call_box": 1, "no_smoking": 1, "bin_round": 1}},
    "South San Francisco": {"marks": POLISHED, "seen": {
        "hose_cabinet": 4, "warning": 1, "notice": 4,  # Northbound_BART_train December 2020, South_end_of_South_San_Francisco_station
    }, "usual": {"alarm": 3, "call_box": 2, "no_smoking": 3, "cone": 1, "case": 5, "speaker": 4, "junction_box": 2, "outlet": 3, "camera_dome": 2}},
    "San Bruno": {"marks": POLISHED, "seen": {
        "cone": 2,  # South_end_of_San_Bruno_station_platform_June_2018
        "alarm": 2,  # Platforms_of_San_Bruno_BART_station August 2026
    }, "usual": {"notice": 6, "call_box": 2, "no_smoking": 3, "hose_cabinet": 4, "case": 5, "speaker": 4, "junction_box": 2, "outlet": 3, "camera_dome": 2}},
    "San Francisco International Airport": {"marks": FRESH, "seen": {
        "belt": 2,  # Train_at_SFIA_station_February_2020
        "camera_dome": 4,  # YouTube HAr5kodQNsE t123.5, Train_at_SFIA_station_February_2020: domes in the ceiling over the platform
        "ceiling_speaker": 8,  # the same photo and BART_trains_at_SFO_station_May_2025: a small disc between every two lamps
    }, "usual": {"notice": 6, "junction_box": 2, "outlet": 3, "no_smoking": 2, "alarm": 2, "call_box": 1, "extinguisher": 1, "bin_round": 1}},
    "Millbrae": {"marks": OPEN, "seen": {
        "cone": 3, "junction_box": 2,  # Platform_3_of_Millbrae_BART_station_north August 2026
        "notice": 5, "extinguisher": 1,
        "camera_dome": 2, "bin_round": 2,  # BART Cab Cam yYVpPqd66FA at the stop: domes under the canopy, tall round bins
    }, "usual": {"pigeon": 3, "call_box": 2, "no_smoking": 3, "alarm": 2, "pipe_run": 3, "outlet": 3, "horn": 3, "speaker": 3}},
    "West Oakland": {"marks": OPEN, "seen": {
        "bin_square": 1, "bin_round": 2, "cone": 1,  # Blue_Line_train March 2025, New_BART_train December 2018, BART_Fleet_of_the_Future_train
        "notice": 4,
    }, "usual": {"camera_box": 3, "pigeon": 4, "call_box": 1, "alarm": 1, "no_smoking": 1}},
    "12th Street / Oakland City Center": {"marks": POLISHED, "seen": {
        "bicycle": 1,  # SFO_bound_train_at_12th_Street_Oakland_station_July_2018
        "notice": 8, "no_smoking": 2, "outlet": 2,  # Platform_stairs_at_12th_Street April 2021, Red_Line_train May 2024
    }, "usual": {"call_box": 1, "hose_cabinet": 1, "alarm": 2, "cone": 1, "wet_floor": 1, "case": 1}},
    "19th Street Oakland": {"marks": POLISHED, "seen": {
        "cone": 2,  # Yellow_Line_train_at_19th_Street_Oakland_station_April_2024
        "alarm": 4, "notice": 7, "warning": 2,  # Red_Line_train_at_19th_Street_Oakland_station_April_2024, Stairs_in_19th_Street January 2020
    }, "usual": {"call_box": 1, "hose_cabinet": 1, "no_smoking": 1, "outlet": 2, "case": 1}},
    "MacArthur": {"marks": OPEN, "seen": {
        "cone": 2, "cart": 1,  # Pleasant_Hill_train_at_MacArthur_station_January_2018: a cleaner at work beside a cone
        "notice": 5,  # Yellow_Line_train_at_MacArthur_station_August_2019; its bins are in the station model
    }, "usual": {"pigeon": 6, "alarm": 1, "call_box": 1, "no_smoking": 2}},
    "Ashby": {"marks": TILED, "seen": {
        "hose_cabinet": 4, "outlet": 3, "pipe_run": 2,  # Southbound_train_at_Ashby_station_March_2018
    }, "usual": {"notice": 7, "call_box": 1, "alarm": 1, "no_smoking": 2, "cone": 1, "case": 5}},
    "Downtown Berkeley": {"marks": POLISHED, "seen": {  # photos looked at only: IMG_4236, 4245, 4249, 4250
        "alarm": 4, "outlet": 5, "warning": 3, "drinking_fountain": 1, "junction_box": 2, "call_box": 2, "notice": 7,
    }, "usual": {"hose_cabinet": 4, "cone": 1, "bicycle": 1, "no_smoking": 1, "case": 5}},
    "North Berkeley": {"marks": TILED, "seen": {
        "case": 5,  # North_Berkeley_BART_station_2016_1, the framed sheets on the pier
    }, "usual": {"camera_dome": 3, "notice": 5, "call_box": 1, "hose_cabinet": 4, "alarm": 2, "no_smoking": 2, "cone": 1, "speaker": 4, "junction_box": 2, "outlet": 3, "horn": 2}},
    "El Cerrito Plaza": {"marks": OPEN, "seen": {
        "case": 2, "notice": 4,  # Under_the_canopy_at_El_Cerrito_Plaza_station_July_2018
    }, "usual": {"camera_box": 3, "pigeon": 4, "bin_round": 1, "alarm": 1, "call_box": 1, "no_smoking": 2, "cone": 1}},
    "El Cerrito Del Norte": {"marks": OPEN, "seen": {
        "camera_box": 4,
        "cone": 1, "junction_box": 2, "pipe_run": 2,  # Northbound_train_leaving_El_Cerrito_del_Norte_station_March_2021
        "case": 1, "notice": 4, "alarm": 1,  # Southbound_train_at_El_Cerrito_del_Norte_station_March_2018
    }, "usual": {"pigeon": 4, "bin_stone": 1, "call_box": 1, "no_smoking": 1}},
    "Richmond": {"marks": OPEN, "seen": {
        "cone": 3, "bin_round": 3,  # Under_the_canopy_at_Richmond_station_April_2018; three in one view in a photo of November 2025
        "notice": 5, "case": 2,
    }, "usual": {"camera_box": 4, "pigeon": 5, "alarm": 1, "call_box": 1, "no_smoking": 1}},
}
# The platforms of one track, a floor down at 12th and 19th St and across the tracks where there are two side platforms, take this share of it.
SECOND_PLATFORM = 0.7

OTHER = " (other platform)"  # beside the one floors.json knows: Red trains pass it, and people are seen on it across the tracks
# its edges, metres from the track as in floors.json, and which of them have a track (blender/build_station_*.py)
OTHER_EDGES = {"Millbrae": (-14.74, -6.06, "both"), "Daly City": (16.96, 21.95, "low"), "Colma": (16.86, 20.8, "low"), "MacArthur": (18.17, 27.23, "both")}
# The benches and the bins that go with them, where the station's own model has none: kind, metres along from the platform's middle,
# metres from the track. The models already have most of the benches BART's photos show, so this list is what is missing beside them.
# place_dressing.py moves each a little until it has room.
BENCHES = {
    # Platforms_1_and_2_of_Millbrae_BART_station_south and _north August 2026: a pair at the name post, one more by each pair of columns,
    # a tall pale bin beside a column. The same at the other two name posts [ASSUMED],
    # but at the middle one both stand north of the post, since the lift's doors open on its south side. The open north end past
    # the stairs is bare:
    # Millbrae_station_BART_platform January 2026, YouTube yfgO0Z0svCU t66 to 72. The one at the south end [ASSUMED]
    "Millbrae" + OTHER: [("bench_terrazzo", ds, -10.4) for ds in (-72, -35.1, -31.9, -15, 4.9, 8.1, 22, 38.5, 41.7)] + [("bin_tall", -29.0, -8.0), ("bin_tall", 26.2, -8.0)],
    # Riders sit along the outer wall near both ends: Crowds_at_Millbrae_Station_for_Final_BART_Legacy_Scheduled_Run (north) and
    # Two_BART_trains_at_Millbrae_station June 2018 (south, with a tall pale bin), places to about 5 m,
    # each in an opening between the rooms. The middle has none: Platform_3 north and south August 2026. That they are the island's
    # kind [ASSUMED]: BART's art inventory of June 2019 counts 16 at the station
    "Millbrae": [("bench_terrazzo", ds, 8.2) for ds in (-62, 83.3)] + [("bin_tall", -91.0, 5.4)],
    # Platform_3_of_Daly_City_station_south August 2026: slats along the wall of the recess beside the south escalator's guard. _north and
    # _20260813 show bare parapets, so there is none along those
    "Daly City" + OTHER: [("bench_slat", -11.12, 21.4)],
    # YouTube cHIdRNPGTSs t119 to 130: two with backs on the wall north of the canopy, about 8 and 15 m past its last column, and one inside the
    # glass shelter by the stairs; Platform_3_of_Colma_station_20260813 shows one in the south shelter. The shelters are the station's own (SHELTERS)
    "Colma" + OTHER: [("bench_back", ds, 20.05) for ds in (-52.9, 50.0)] + [("bench_back", ds, 19.6) for ds in (69, 76.5)],
    # Antioch_bound June 2018, Yellow_Line July 2023: a disc on a drum by a lamp post, on the open part. The model has the south part's, as
    # slabs, and seats round its shelters. The disc at the lamp north of the canopy [ASSUMED].
    # Under the canopy the middle is taken by closed boxes, with those seats round them
    "MacArthur": [("bench_round", ds, l) for ds, l in ((-87.6, 5.55), (-55.6, 5.55), (-16.6, 6.15), (88.5, 6.15))],
    "MacArthur" + OTHER: [("bench_round", ds, l) for ds, l in ((-87.6, 22.1), (-55.6, 22.1), (-16.6, 22.7), (88.5, 22.7))],
    # 24th_Street and 16th_Street photos September 2017 to February 2019: long slabs in line along the middle, between the piers. YouTube
    # X_ys53VjPd0 t614 to 630: at 16th St one between the tiled pier and the escalator's foot; 24th St is built alike [ASSUMED],
    # and so are the other slabs: no picture shows those places.
    # The slabs nearest the emergency exits, two at 24th St and one at 16th St, keep about 2 m before those doors, which the
    # placing does not know.
    # YouTube RhxxcmFYmvM t36 to 77: at 24th St a ledge along the last tiled pier in the south, on the side toward Richmond
    "24th Street / Mission": [("bench_wide", ds, 4.95) for ds in (-65.4, 41.5, 51.6, 71.5, 90)] + [("bench_ledge", -89, 3.9)],
    "16th Street / Mission": [("bench_wide", ds, 4.95) for ds in (-79.5, 43.5, 53.4, 71.5, 90)],
    # YouTube CjfJ58YJx1M t319 to 326: a pair between the stairs and the end wall. The model has the south pair, the north one [ASSUMED]
    "Montgomery Street": [("bench_round_large", ds, 7.65) for ds in (88.6, 99.2)],
    # BART_platform November 2015, BART_trains December 2023: the same bench, free on the middle line, two in sight about 20 m apart.
    # Between the stairs, their places to a bay or two [ASSUMED]
    "Powell Street": [("bench_round_large", ds, 7.65) for ds in (-89, -36, 28, 93)],
    # the model's drums stop 58 m short of the north end [ASSUMED]
    "Civic Center / UN Plaza": [("bench_round", ds, 7.0) for ds in (88.3,)],
    # BART Cab Cam yYVpPqd66FA t389.8 and YouTube OdRCbAlknHc t142: discs on the open floor in the north, two in sight; t70: wooden ones back to
    # back north of the escalator. Their places to about 10 m
    "North Berkeley": [("bench_round", ds, 5.03) for ds in (62, 88)] + [("bench_wood", 40, 5.03)],
    # The lower platforms only. No photo or film shows a wall bench beside the stairs of the upper ones: their seats are the long brick
    # ones round the columns, which are the station's own (blender/oakland_climbs.py CLIMBS).
    # YouTube c36XY7X89Zs t1177: two with framed maps between them, just before an escalator's foot, about 7.5 m from middle to middle. Our wall
    # has that much room at 86.5 and 94 [ASSUMED]. t1168: one more on another wall, its place [ASSUMED]; the others [ASSUMED].
    # YouTube kVvuYFA3Uus t134 to 161, February 2026, has a long bare wall under a name board, so the wall round ds 5 stays bare
    "12th Street / Oakland City Center (lower level)": [("bench_brick", ds, 4.6) for ds in (-59, -34, 39, 62, 86.5, 94)],
    # Train_on_the_lower_level_at_19th_Street_Oakland_station July 2018: one, beside the framed map before the escalator; which escalator
    # [ASSUMED]. The long wall in Train_on_lower_level December 2017 is bare, ours by ds 5 with it.
    # Yellow_Line_train_at_19th_Street April 2024: another, on the wall just before a steel door; which wall [ASSUMED]: 91. The rest [ASSUMED]
    "19th Street Oakland (lower level)": [("bench_brick_blue", ds, 4.6) for ds in (-86, -58, 41.5, 64, 91)],
}

# What hangs and stands on the platforms across the tracks (OTHER), as on the one beside them of the same station: all [ASSUMED], since the
# photos of them show little but columns and walls. No door or stair of theirs is known, so what stands there keeps farther from the edge.
OTHER_MIX = {
    "Millbrae": {"marks": {"scuff": 20, "worn": 26}, "seen": {}, "usual": {"notice": 5, "call_box": 1, "no_smoking": 3, "alarm": 1, "pipe_run": 3, "junction_box": 1, "outlet": 2, "speaker": 3, "camera_dome": 2, "cone": 1}},
    "Daly City": {"marks": {"scuff": 14, "worn": 18}, "seen": {}, "usual": {"notice": 3, "call_box": 1, "no_smoking": 1, "alarm": 1, "camera_box": 2, "speaker": 2}},
    "Colma": {"marks": {"scuff": 14, "worn": 18}, "seen": {}, "usual": {"notice": 3, "case": 2, "call_box": 1, "no_smoking": 1, "alarm": 1, "camera_dome": 2, "speaker": 2}},
    "MacArthur": {"marks": {"scuff": 22, "worn": 30}, "seen": {}, "usual": {"notice": 5, "call_box": 1, "no_smoking": 2, "alarm": 1, "cone": 1}},
}
