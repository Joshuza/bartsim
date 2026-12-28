# How bartsim works

This guide is for readers who do not write code. It explains what the simulator is, where each piece comes from, how raw data becomes what you see and hear, and how to rebuild each part. The last section says which script does what.

## What the simulator is

bartsim is a BART train cab simulator that runs in a web browser on a computer. (A phone or tablet shows a note asking for one.) You sit in the cab of a Fleet of the Future D car and drive the Red Line, Millbrae to Richmond, in either direction. You move a handle through five power notches, coast and five brake notches, and stop at each platform with the front of the train on the mark. At first the train drives itself between stations and you work the doors; you can take over whenever you like. At the end a results screen shows a log of the trip. `sim/README.md` describes the controls and the settings.

Everything you see is a 3D model built in Blender by a script. The browser code never makes geometry itself; it loads models, places them and lights them.

## Where every piece comes from

The track, the ground and the buildings beside it come from OpenStreetMap, Overture Maps and the USGS lidar and aerial photos. Station names and positions, the timetable and the trains on the other track come from BART's GTFS feed. Where every tunnel, light and sign stands, and how fast the train goes, comes from cab-view videos. Openly licensed photos give the stations and trains their shapes and colours. The sound comes from open recordings, BART's own announcement files and the Lucent voices. [sources.md](sources.md) lists every source with its licence or terms and the scripts that read it, and [credits.md](credits.md) names each single work.

## From raw data to the screen

```mermaid
flowchart LR
  OSM[OpenStreetMap] --> CL[build_centerline.py]
  GTFS[BART GTFS] --> CL
  USGS[USGS 3DEP heights] --> CL
  CL --> CJ[(centerline.json)]
  FILM[Cab-view film] --> AL[align_film.py]
  CJ --> AL
  AL --> FA[(film_alignment.json<br/>sections.json<br/>speed_profile.json)]
  FILM --> GR[film_grade.py] --> LUT[(film.cube)]
  CJ --> BT[build_track.py] --> TG[(track models)]
  FA --> TU[build_tunnels.py] --> TUG[(tunnels/*.glb)]
  FA --> ST[build_station_*.py] --> STG[(stations/*.glb)]
  PHOTOS[Photos and videos, to look at] --> ST
  PHOTOS --> CAR[build_fotf_car.py] --> CARG[(fotf_d_car.glb)]
  CJ --> RL[build_red_line.py] --> RCJ[(centerline_red.json)]
  LIDAR[USGS lidar + OSM] --> AG[build_above_ground.py<br/>build_red_ground.py<br/>build_open_air.py] --> AGG[(ground, buildings, trees)]
  SOUNDS[Recordings, Lucent voices, generated noise] --> AUD[(audio/*.m4a)]
  TG & TUG & STG & CARG & AGG & LUT & AUD & CJ & RCJ & FA --> SIM[sim in the browser]
```

Every file in round brackets ends up under `assets/`, which the sim serves to the browser. The steps, in plain words:

1. **The track.** `pipeline/build_centerline.py` takes the BART line from OpenStreetMap, smooths it, cuts it from 300 m before Balboa Park to 300 m past Embarcadero, and samples it every 2 m. Each point gets an arclength (metres along the track from the start), a position in a local east-north-up frame, and a height. Heights come from USGS ground height in the open cut and from estimated platform depths in the subway (only Embarcadero and Glen Park have published depths; the rest are estimated from OSM level tags, so expect errors of several metres underground). The script checks itself before it writes: the length has to agree with BART's own GTFS route shape within 3 percent, stations have to land on platforms, curves and grades have to be plausible. Output: `assets/sf/centerline.json`.

   That was the first stretch built, and the rest of the Red Line grew out of it. The same script with `--route west-oakland` carries on through the Transbay Tube. `pipeline/build_red_line.py` extends that to the whole line from San Francisco International Airport to Richmond, `pipeline/build_red_millbrae.py` adds the piece from Millbrae to the airport (trains reverse there), and `pipeline/build_reverse_lines.py` makes the tracks for driving the other way. [red-line.md](red-line.md) lists the stations and says how good the heights are.

2. **Lining a film up with the track.** `pipeline/align_film.py` works out where the filmed train was on the track in every frame of the San Francisco stretch (frames 26716 to 46662, about 14 minutes). The camera rode on the nose, so everything beside the track slides outward from the vanishing point as the train moves; how far the trackbed and wall patterns slide between two frames says how far the train moved. That gives an odometer with no 3D reconstruction. Its scale comes from the tunnel liner rings, which are 30 in (0.762 m) wide according to J. D. Rogers, "Engineering Geology of the BART System, 1964-75". The odometer is then pinned to the eight station stops, the blue milepost plates on the tunnel wall (32 m apart) act as a second ruler at speed, and one hidden cut in the film (frame 38152, after 16th St) is handled on its own. Before the pins stretch it, the measured distance between stations agrees with the centerline to within 2.5 percent (up to 6 percent along a platform, where the train is slow; `legs` in `assets/sf/film_alignment.json`). The script also turns a hand-read table of what the film shows (box tunnel, ring-lined bore, smooth bore, open cut, crossover) into arclengths, finds the lights and milepost plates, and finds the speeds the train held. Outputs: `assets/sf/film_alignment.json` (film frame to arclength and speed), `assets/sf/sections.json` (tunnel types and landmarks by arclength) and `assets/sf/speed_profile.json` (the speed limits the sim can enforce). `pipeline/align_film_extend.py` does the same through the Transbay Tube. North and south of the film, BART's Cab Cam videos show what is where (`pipeline/align_cabcam.py`).

3. **The film's look.** `pipeline/film_grade.py` measures the film's teal-and-orange colour grade by comparing film frames of each platform with ungraded Commons photos of the same platforms, and saves it as a colour lookup table (`assets/grade/film.cube`). Models keep true colours; the sim applies the grade to the whole picture at the end (`sim/src/grade.js`), so every station gets the same look. The `L` key turns it off.

4. **The 3D models, built in Blender.** Each script runs Blender without a window, builds one model along the real centerline, checks it, exports it as glTF (`.glb`) in the track's frame, and renders preview pictures beside the matching film frames so the result can be checked by eye.
   - `blender/build_track.py`: rails, third rail and cover board, ties or concrete slab, fasteners, for both tracks. Dimensions come from BART's Facilities Standards and System Facts.
   - `blender/build_tunnels.py` (with the `tunnel_*.py` helpers): San Francisco's tunnels, from a repeating kit (liner rings, walkway, cables, lights), placed by `sections.json`. Each section's colour and brightness are matched to the film: `pipeline/tunnel_film_colour.py` renders the kit as the sim draws it, applies the film's grade, and compares the average with the film's moving frames there. The output is one file per stretch between stations, in `assets/sf/tunnels/`. `build_transbay_tube.py` builds the tube under the bay, and `build_red_tunnels.py` builds the rest of the Red Line's tunnels from the same kit.
   - `blender/build_station_*.py` (with `station_kit.py`, `station_film.py` and a `*_textures.py` per station): one script per station (two scripts build a pair each), modelled after the film, Cab Cam and open web photos. The walls, floors and posters are drawn by code (`procedural_textures.py` and a `proc_*.py` per station). Each station has its platforms and the ways up or down from them, with a lit piece of the concourse or the hall at the other end.
   - `blender/build_station_dressing.py`: the everyday things on the platforms, such as bins, cones, notices, pigeons, scuffs and stains, as one set of small models that all stations share. `pipeline/dressing_mix.py` says what each station has. Where a photo of the station shows a thing, the photo is named; the rest is assumed from other stations and kept sparse. `pipeline/place_dressing.py` finds a place for each one against the finished station. There are about 5,100 in all, most of them marks on floors and walls.
   - `blender/build_crossovers.py`: the switches where a train can change tracks. Six are built so far, in pairs: before West Oakland, south of MacArthur and before El Cerrito del Norte.
   - `blender/build_fotf_car.py` and `build_fotf_e_car.py` (with the `fotf_*.py` helpers): the D car with its cab, and the E car for the outside view.
   - `blender/build_above_ground.py`: the open stretch between Balboa Park and the Glen Park portal (terrain, retaining walls, the other track, bridges, trees and buildings) from lidar and OpenStreetMap.
   - `blender/build_red_aerial.py`, `build_red_ground.py` and `build_open_air.py`: the raised track, the ground with its streets, and the buildings, trees and poles beside the rest of the open track, measured by the `open_air_*.py` and `red_line_*.py` scripts in `pipeline/`. `build_far_city.py`, `build_far_terrain.py` and `build_far_trees.py` fill in the view beyond them. `build_far_world.py` carries it on to 5 km from the track: ground, roads, houses and trees, in stretches of 3 km of track, from what the `far_world_*.py` scripts in `pipeline/` measure.
   - `blender/landmarks_east.py` and `landmarks_west.py` (with their helpers): the buildings and bridges a local would know by sight.
   - `blender/build_people_rocketbox.py` and `build_riders.py`: the passengers on the platforms and in the trains. `blender/build_road_vehicles.py`: the cars, trucks and buses, which follow the lanes `pipeline/road_traffic.py` works out.
   Each model drops a small JSON file into `assets/sf/models.d/`, and `pipeline/build_models_index.py` merges them into `assets/sf/models.json`, the list the sim loads.

5. **The sound.** Real recordings of Fleet of the Future trains were cut into clips (rolling loops, door chimes, announcements) and cleaned where needed. George and Gracie speak every platform line, each rendered whole by the Lucent engine. The announcer inside the train is joined from BART's own files. The wheel, brake, door and crowd noise is generated, and kept only where it measures like the real recordings; the motor's whine is made from tones measured on the rides. The finished clips are in `assets/audio/`, and `manifest.json` there says where each one came from.

6. **The sim.** `sim/` is a Vite and three.js web app. `sim/src/main.js` shows the menu. Behind it `sim/src/game.js` loads the model list, the train, the sounds and the grade, and once a trip is chosen its centerline and models, then runs the loop: `train.js` moves the train as a point on the line under the handle's force, `run.js` handles stops, overspeed and who drives, `models.js` shows the models near the train, `audio/` picks and mixes the sounds from what the train is doing, and `hud.js` and `ui/` draw the instruments and menus in plain HTML. `qualityLevels.js` is the table behind the four picture levels, Light, Balanced, High and Best: how sharp the picture is, how far you see, and how many trees, cars and people there are. `sim/src/config.js` holds every tunable number with its source.

## The coordinate frame

Everything shares one frame so that models built by different scripts line up without adjustment. In Blender: x east, y north, z up, in metres, from a fixed origin near Glen Park (37.7369, -122.4352, the middle of the OpenStreetMap track nodes). glTF and the sim use x east, y up, z = -north; the glTF exporter does that turn. Position along the line is always arclength in metres from the start of `centerline.json`.

## Building the models yourself

The repository has the scripts and the sounds. The models, textures and tables they make (about 4 GB) are not in it, and neither are the lidar, maps and photos they start from. The films and photos used as references are not in it either.

A full rebuild takes days and has no single command. Each script's header says what it reads, what it writes and how to run it. Python scripts run with [uv](https://docs.astral.sh/uv/), and Blender 5.2 runs without a window: `blender --background --python <script> -- <options>`. The order is:

1. The track: `pipeline/build_centerline.py`, then `--route west-oakland`, `build_red_line.py`, `build_red_millbrae.py`, `red_line_incline.py`, `millbrae_second_track.py`, `red_line_open.py`, `build_reverse_lines.py` and `build_other_trains.py`.
2. The track, tunnel, station and train models in `blender/`.
3. The open air: the measuring scripts named in the headers of `build_above_ground.py`, `build_red_ground.py` and `build_open_air.py`, then those three and `build_red_aerial.py`.
4. The landmarks, the far city, the far world, the people and the road vehicles.
5. `pipeline/build_models_index.py`, then `npm run optimize` in `sim/` for the small copies the browser loads.

Some steps lean on tables that were measured by hand from reference films, and those tables are not here, so expect to fill gaps. A few comments also name research notes or one-off measuring scripts (under `docs/`, `data/logs/` or `data/stations/`) that were working files and are not in the repository. The numbers they gave are in the code beside the comment.

## Top-level folders

| Folder | What it holds |
|---|---|
| `sim/` | The browser game: `src/` (the game), `scripts/` (browser checks and the site build), `test/` and `test-models/` (tests), `fixtures/` (a made-up line for trying the controls) |
| `blender/` | Blender scripts that build every 3D model and export glTF |
| `pipeline/` | Python that fetches map data, measures it and prepares it for the models |
| `assets/audio/` | The finished sounds |
| `docs/` | This guide, the sources, the credits and research notes on the line and the trains |

## Script index

The tables name the main scripts one by one and the rest by group. The first lines of every script say what it does, what it reads and writes, and how to run it.

### pipeline/

| Script | What it does |
|---|---|
| `build_centerline.py`, `red_line_speeds.py` | Builds the track centerline with stations, tunnel and open-cut segments, speed limits and heights from OSM, GTFS and USGS; the second holds the speed limit rules and the codes read off the Cab Cam |
| `align_film.py` | Finds the filmed train's arclength and speed in every frame; writes the film alignment, the tunnel sections and the speed profile |
| `align_film_extend.py` | Extends the film alignment past Embarcadero, through the Transbay Tube |
| `film_grade.py`, `grade_model.py` | Measures the film's colour grade against open photos and writes it as a lookup table, and models the sim's last colour steps for calibrating |
| `footage_contact_sheet.py` | Contact sheets, brightness series and stop and departure times from the footage |
| `scrape_car_images.py` | Downloads openly licensed photos of BART cars and records each source in `docs/car-sources.csv` |
| `build_models_index.py` | Merges `assets/sf/models.d/*.json` into `assets/sf/models.json` |
| `fetch_lidar.py` | Fetches the USGS lidar point cloud for a corridor around the open stretch |
| `lidar_grids.py` | Turns the lidar points into height grids in the track's frame |
| `plan_above_ground.py` | Measures the open stretch (walls, bridges, trees, buildings) from lidar and OSM for the Blender build |
| `fetch_ortho.py` | Fetches the aerial photo that colours the terrain beside the open stretch |
| `above_ground_textures.py` | Makes the above-ground textures and writes their credits |
| `west_oakland_textures.py` | Cut West Oakland's first textures out of openly licensed photos of the station. The station now uses the drawn ones of `blender/proc_west_oakland.py` |
| `above_ground_compare.py` | Puts above-ground renders beside film frames in one sheet |
| `tunnel_film_colour.py` | Measures the tunnel's colour and brightness in the film and compares the tunnel kit with it |
| `tunnel_sections.py`, `red_line_sections.py` | Cuts across the finished tunnel and station models that show what stands beside the track, and the Red Line's own tunnels added to `assets/sf/sections.json` past the film's end |
| `tunnel_seams.py`, `tunnel_plates.py` | The thin seams and the larger holes where tunnel models and stations meet, for `blender/build_tunnel_seams.py` to close |
| `align_cabcam.py`, `fit_cabcam_speeds.py` | Line BART's Cab Cam videos up with the track, read speeds off them, and cut still pictures at known places |
| `build_red_line.py`, `red_line_finish.py`, `red_line_decks.py`, `red_line_sfo.py`, `build_red_millbrae.py`, `build_reverse_lines.py`, `other_track.py`, `transbay_profile.py`, `alignment.py`, `millbrae_second_track.py`, `oakland_wye.py`, `red_line_san_bruno.py`, `red_line_incline.py` | The tracks of the whole Red Line in both directions and their heights, the second track from SFO to Millbrae, the Oakland Wye's tracks to Lake Merritt, and San Bruno's track and the climb from Oakland to MacArthur where the lidar sees them |
| `red_line_stations.py`, `red_line_open.py`, `red_corridor_tracks.py`, `red_line_ground.py` | The layout of each newer station, the tracks beside ours, and the ground along the line |
| `build_other_trains.py` | The timetable of the trains on the other track |
| `build_route_map.py`, `build_geo_map.py`, `build_street_map.py`, `build_play_map.py` | The route map, the full-screen map of BART and the Play screen's map |
| `open_air_*.py`, `lidar_shelf.py`, `house_atlas.py`, `building_uses.py`, `roof_tones.py`, `fetch_street_trees.py`, `west_oakland_surroundings.py` | Measure the buildings, trees, poles, walls, freeways and railroads beside the open track from lidar, OpenStreetMap, the cities' street tree lists and the aerial photo, and draw their surfaces |
| `freeway_sign_faces.py` | The faces of the freeway guide signs: the words, shields and arrows of each panel, drawn into one picture |
| `street_*.py`, `road_profile.py`, `piers_off_streets.py`, `mouth_ground.py`, `shoreline.py`, `verge_growth.py`, `on_ground.py`, `port_mouth.py`, `port_mouth_ground.py`, `underpass_ground.py`, `san_bruno_ground.py`, `san_bruno_huntington.py`, `macarthur_cut.py`, `macarthur_fill.py` | Streets, bridges, the ground and walls at tunnel mouths, the water's edge, weeds and shrubs, the streets over and in front of San Bruno station, the open cut before MacArthur, and the bank north of it that carries the other lines' tracks up beside ours |
| `road_traffic.py`, `lane_network.py`, `lane_room.py`, `traffic_clear.py`, `fetch_road_signals.py`, `signal_places.py` | Where the cars beside the line drive and park, clear of every tunnel, column and wall, and where the traffic lights and stop signs stand |
| `far_city.py`, `far_trees.py`, `fetch_far_terrain.py` | The city, trees and hills beyond the detailed scenery |
| `far_world_*.py`, `fetch_overture.py` | The far world's ground, streets, houses, trees and ground picture, out to 5 km from the track |
| `night_lamps.py`, `far_lights.py` | The lights at night: the station lamps and the street lamps near the open track, then a lamp along every street and a lit window in some houses out to the hills |
| `landmark_sites.py`, `muni_yard.py`, `port_yards.py`, `port_sites.py`, `sfo_*.py`, `airfield.py`, `freeway_in_sight.py`, `parked_yards.py`, `power_lines.py` | Where the landmarks, the port, the tram yard, the airport's parts and its airfield stand, the freeway past SFO, the vehicles parked in rows in yards, and the high-voltage lines by Millbrae and the airport |
| `station_grounds.py` | A station's car parks, bus plazas and islands that OpenStreetMap draws as multipolygons, which the near ground tiles cannot read: bay lines, parked cars, bus stops, standing buses and lamps, with the concrete strips, fence and shelters of del Norte's bus lanes (El Cerrito del Norte, West Oakland) |
| `people_ridership.py`, `people_platforms.py`, `people_floors.py`, `people_benches.py`, `rider_load.py`, `rider_standing.py` | How many passengers there are, how full each car is, and where they may walk, stand and sit |
| `place_dressing.py`, `dressing_mix.py` | The small things in the stations: what each station has, from its photos, and where each thing touches a wall, a ceiling or the floor. Run the first after a station model changes, then `people_floors.py` |
| `place_mileposts.py` | Where the blue milepost plates hang in the tunnels, and what each one says |
| `wall_tags.py` | The spray paint on the concrete round the tunnel mouths by MacArthur. Run it again when one of those walls has moved |
| `rust_screen.py` | The picture of the brown metal mesh on the walls at the Berkeley subway's two mouths |
| `sign_fonts.py` | Cuts the fixed weights of Open Sans and Arimo that the station signs need |
| `drawn_nature.py`, `ground_tile.py`, `roof_grain.py` | Pictures of bark, leaves, concrete, ground and roofing, drawn by code |
| `built_wear.py`, `wall_paint.py`, `street_grid.py`, `trackside_map.py` | What `sim/src/builtWear.js` and `wallPaint.js` read: a drawn picture of stains and cracks, another of the paint rolled over the walls beside the track, the way each street runs, and how far the ground is from the track |
| `check_*.py`, `station_faces.py`, `near_model.py`, `tube_compare.py`, `test_*.py` | Checks of the finished models and of the scripts |
| `part_surfaces.py`, `replace_texture.py` | Fixes made to finished models in place: surfaces that flicker, and a redrawn texture |

### blender/

| Script | What it does |
|---|---|
| `build_track.py`, `third_rail.py`, `track_open_air.py`, `build_red_line_track.sh`, `build_corridor_tracks.sh`, `track_switch.py` | Rails, third rail, ties or slab along both tracks, the other lines' tracks beside ours, and the switch machines |
| `build_tunnels.py`, `tunnel_other.py` | San Francisco's tunnels from a repeating kit, placed by the film's section types |
| `build_red_tunnels.py`, `build_transbay_tube.py`, `oakland_wye.py`, `build_tunnel_seams.py` | The Red Line's other tunnels, the tube under the bay, the Oakland Wye's tunnels, and the strips that close the seams where tunnels and stations meet |
| `tunnel_common.py` | Shared tunnel paths, measured dimensions, command line and the track lookup |
| `tunnel_geometry.py` | Each kit's cross-section and the code that bends it onto the centerline |
| `tunnel_layout.py` | Which kit goes where, lights, headwalls and 250 m chunks |
| `tunnel_parts.py` | Small kit parts: light fittings, blue-light cabinets, cable hangers, ring flanges, the double box's piers, the bulkhead ring, signals, switch machines, the airport boxes' railing posts, the Peninsula boxes' cross passage doors and the plates pointing to them |
| `tunnel_materials.py` | Tunnel materials and baked kit textures |
| `tunnel_decals.py` | Stains, streaks, rust and soot so the repeating kit does not look stamped |
| `tunnel_shots.py` | Cab views of the built tunnel for comparing with the film |
| `build_station_balboa_park.py`, `build_station_glen_park.py`, `build_station_24th_mission.py`, `build_station_16th_mission.py`, `build_station_civic_center.py`, `build_station_powell.py`, `build_station_montgomery.py`, `build_station_embarcadero.py` | San Francisco's stations, one each, as seen from the cab |
| `build_station_millbrae.py`, `build_station_sfo.py`, `build_station_san_bruno.py`, `build_station_south_san_francisco.py`, `build_station_colma.py`, `build_station_daly_city.py` | The stations south of San Francisco; `build_station_sfo_outside.py` adds the airport station's outside |
| `build_station_west_oakland.py`, `build_station_red_oakland.py` (12th and 19th Street), `build_station_macarthur.py`, `build_station_ashby.py`, `build_station_downtown_berkeley.py`, `build_station_north_berkeley.py`, `build_station_el_cerrito.py` (Plaza and del Norte), `build_station_richmond.py` | The East Bay stations |
| `build_red_stations.py` | The first plain versions of the newer stations, since replaced by the scripts above |
| `*_climbs.py`, `*_hall.py`, `station_concourse.py`, `station_down.py` | Stairs, escalators and lifts, and what they lead to |
| `ashby_*.py`, `balboa_*.py`, `daly_city_*.py`, `downtown_berkeley_*.py`, `el_cerrito_*.py`, `macarthur_*.py`, `millbrae_concourse.py`, `richmond_canopy.py`, `richmond_pylon.py`, `san_bruno_*.py`, `south_san_francisco_walls.py`, `west_oakland_street.py` | One station's own parts, each imported by that station's build script (San Bruno's street and railing by `build_red_ground.py`) |
| `station_open.py`, `station_details.py`, `station_fittings.py`, `station_escalator.py`, `station_rooftop.py`, `hall_fittings.py` | Parts many stations share: open-air platforms, fittings, escalators, roofs and fare halls |
| `*_signs.py`, `*_boards.py`, `sign_*.py`, `wall_names.py`, `station_map_drawn.py`, `station_posters*.py` | Station signs, boards, maps and posters, drawn by code |
| `fresh.py`, `cycles_gpu.py`, `lightmap_keep.py`, `lightmap_smooth.py` | Shared helpers: builds refuse stale inputs, Cycles uses the GPU when it can, and station lightmaps keep their layout and lose their noise |
| `station_baking_check.py`, `track_casts.py`, `tunnel_clearance.py`, `station_ground.py`, `test_third_rail.py` | Checks: a bake keeps no piece whose layout changed, no model or tunnel part enters the space the trains run in, underground stations stay under the street, and the third rail stops for each switch |
| `procedural_textures.py`, `proc_*.py` | Draw the stations' walls, floors and concrete from measured layouts and colours |
| `station_kit.py` | What every station script imports; it gathers the next three |
| `station_modelling.py` | The shapes and materials stations are built from |
| `station_baking.py` | The light pictures and the export to a file the game loads |
| `station_pictures.py` | Pictures of a station beside the film |
| `station_kit_mission.py` | The pieces the two Mission Street stations share |
| `station_spacing.py` | Places at even steps along a platform, for posts, lamps and boards |
| `station_film.py` | Measuring a station from the film and photos, and cutting textures |
| `balboa_park_textures.py`, `glen_park_textures.py`, `mission_textures.py`, `civic_center_textures.py`, `powell_textures.py`, `montgomery_textures.py`, `embarcadero_textures.py` | The other pictures of each San Francisco station: signs, posters, ceilings, and the colours measured in photos |
| `build_fotf_car.py` | The Fleet of the Future D car (the cab car) |
| `build_fotf_e_car.py` | The Fleet of the Future E car (no cab) |
| `fotf_parts.py` | Parts shared by the D and E cars |
| `fotf_d_nose.py` | The D car's cab end from outside |
| `fotf_d_cab.py` | The D car's operator cab from the seat |
| `fotf_d_cab_parts.py`, `fotf_d_cab_console.py` | The cab's shared pieces, texture atlas and materials, and the operator's console and seat |
| `fotf_saloon.py`, `fotf_saloon_plan.py`, `fotf_saloon_parts.py`, `fotf_saloon_seats.py`, `fotf_saloon_walls.py`, `fotf_saloon_cards.py`, `fotf_end_doors.py` | The passenger saloon: its plan after BART's floor plan, the seats, poles and straps, the side walls, the signs and posters, and the ends with their doors |
| `fotf_door_leaves.py`, `fotf_doors.py` | The passenger door leaves and door lamps, and how they open and close |
| `fotf_layout.py` | Every size on the outside of the cars, measured from photos |
| `fotf_paint.py` | The drawn paint: nose, flag, logo plate, stripes, car numbers |
| `fotf_side.py` | Window frames, roof fairing and door rails |
| `fotf_underframe.py` | Trucks and the boxes under the floor |
| `build_legacy_car.py` | The legacy train's A, B and C cars |
| `legacy_layout.py`, `legacy_parts.py` | Every size on the legacy cars, and what lets them use the Fleet of the Future's helpers |
| `legacy_body.py`, `legacy_nose.py`, `legacy_c_nose.py`, `legacy_doors.py`, `legacy_paint.py`, `legacy_underframe.py` | The legacy cars from outside: the shell, the A car's slanted nose and the C car's flat one, the doors, the paint and the trucks |
| `legacy_cab*.py`, `legacy_c_cab*.py` | The operator's cabs of the A car and the C car, with their drawn pictures |
| `legacy_saloon*.py` | The legacy cars inside: seats, walls, lamps and signs |
| `fotf_fittings.py` | Couplers, end fittings and roof fittings |
| `build_above_ground.py`, `above_ground_bridges.py`, `above_ground_facades.py`, `above_ground_freeway.py`, `above_ground_growth.py`, `above_ground_right_wall.py`, `above_ground_trees.py`, `bake_facades.py` | The open stretch from Balboa Park to the Glen Park portal |
| `above_ground_shots.py` | Cab renders of the open stretch beside the film |
| `build_red_aerial.py`, `build_red_ground.py`, `build_west_oakland.py`, `build_millbrae_tail.py`, `aerial_shared_deck.py`, `aerial_edge_posts.py` | The raised track and the ground along the rest of the Red Line |
| `build_open_air.py`, `build_open_air_walls.py`, `build_open_air_freeway.py`, `build_open_air_rail.py`, `open_air_fronts.py`, `open_air_drawn.py`, `clear_of_tracks.py`, `tree_shapes.py`, `wall_fittings.py`, `colma_wall_bays.py`, `yard_barrier.py`, `out_folder.py` | Buildings, trees, walls, freeways and railroads beside the open track, kept clear of every track; garages and terminals get open levels or glass, and the older ground builds skip every building these draw. The wall and freeway builders write into the game only with `--install`, and into any other folder with `--out` |
| `build_balboa_footbridge.py` | The footbridge over I-280 by Balboa Park, its folded ramp, and BART's screen beside it |
| `build_peninsula_landmarks.py` | The wide concrete tunnel mouth north of Millbrae, and the tower, footbridge and phone mast at Daly City's north end, measured from lidar and the Cab Cam |
| `build_greenway_underpass.py` | The Richmond Greenway's concrete box over both tracks north of the I-80 tunnel, measured from lidar |
| `build_richmond_footbridge.py` | The steel footbridge over BART and the railroad south of Richmond station, measured from lidar and BART's Cab Cam |
| `build_freeway_signs.py` | Green guide signs over the freeways beside the line (MacArthur maze, El Cerrito del Norte), placed from lidar and the Cab Cam |
| `house_*.py`, `district_*.py` | Houses and shops, and what sets one part of the line apart from another |
| `build_far_city.py`, `build_far_terrain.py`, `build_far_trees.py`, `ground_under.py` | The city, hills and trees in the distance, kept under the near ground |
| `build_far_world.py` | The far world out to 5 km from the track: ground, roads, houses and trees, 3 km of track at a time |
| `landmark_kit.py`, `landmark_faces.py`, `landmarks_east*.py`, `landmarks_west*.py` | The well-known buildings and bridges |
| `build_sfo_airport.py`, `build_sfo_airtrain.py`, `build_airfield.py` | The airport round its BART station, and its airfield |
| `build_port.py` | The Port of Oakland beside the line, from the Transbay Tube's mouth to West Oakland |
| `build_power_lines.py`, `build_lineside_west.py` | The high-voltage towers and wires by Millbrae and the airport, and three places beside the line that no map has |
| `build_station_grounds.py` | Those station grounds as one model laid on the near ground: asphalt, bay lines, raised plazas in concrete or brick with red kerbs by the bus lanes, concrete strips where buses stand, planted islands, a black chain-link fence, bus shelters and lamps |
| `build_mileposts.py`, `plate_lettering.py` | BART's blue milepost plates in the tunnels, and the lettering they share with the signals' plates |
| `build_crossovers.py`, `crossover_shapes.py` | The crossovers between our track and the one beside it: switch points, frogs, guard rails, ties or slab, switch machines |
| `build_wayside_signals.py` | The signals beside the track south of Daly City |
| `build_operator_signs.py` | The signs for the train operator beside the track: the yellow gate plates (M87 over C), the black P on two signal masts, and the yellow diamonds G, CS, S and the speed numbers. The script says which are seen on film and which are assumed |
| `plain_glb.py` | Writes a small model straight from numbers, without Blender; the three above use it |
| `build_people_rocketbox.py`, `people_rocketbox_motion.py`, `build_riders.py` | The passengers on the platforms and in the trains |
| `build_road_vehicles.py`, `road_vehicle_*.py`, `street_signals.py` | Cars, trucks, buses, traffic lights and stop signs |
| `street_lamp.py` | The street lamp. `pipeline/night_lamps.py` and `pipeline/far_lights.py` say where the lamps and the far lights stand |
| `build_station_dressing.py`, `dressing_sheet.py` | The small things in the stations: cones, bins, notices, cabinets, pigeons, and the scuffs and stains on floors and walls, with the one picture sheet they share |

### sim/

The browser game's files are listed one by one in [sim/README.md, under Files](../sim/README.md#files), and its scripts and tests under [Checks](../sim/README.md#checks).
