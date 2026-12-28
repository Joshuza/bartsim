# The Red Line

This is the research record for driving the whole Red Line, which the game now does from Millbrae to Richmond and back. It lists what the line is today, where each station and structure is along the sim's track, which design family each station belongs to, and how each piece was built. Facts carry their source; anything without one is marked as an assumption.

## The service the sim drives

BART's GTFS feed (version 72, valid 2026-08-10 to 2027-01-08) has the Red Line as routes 7 (Red-S) and 8 (Red-N). Every through Red-N trip runs Millbrae, SFO, then San Bruno and north to Richmond: the train runs up the spur from Millbrae into SFO, reverses there and leaves north (`stop_times.txt`: MLBR, SFIA, SFIA, SBRN, ...). The timetables dated August 10, 2026 confirm the pattern ([weekday PDF](https://www.bart.gov/sites/default/files/2026-07/August%2010%2C%20%202026%20%20WDAY%20Service%20for%20Richmond%20to%20Millbrae%20%28Red%29%20Line.pdf), [weekend PDF](https://www.bart.gov/sites/default/files/2026-10/August%2010%2C%20%202026%20%20Sat_Sun%20Service%20for%20Richmond%20to%20Millbrae%20%2BSFO%20%28Red%29%20Line.pdf)). Red trains run until about 9 pm, after which Orange and Yellow cover the route ([Wikipedia, Red Line](https://en.wikipedia.org/wiki/Red_Line_(BART))). The August 10, 2026 change spaced Red and Yellow 10 minutes apart and moved the Daly City track assignments ([BART, 2026-07-09](https://www.bart.gov/news/articles/2026/news20260709)).

The sim drives all 24 stations in both directions, and like the real train it reverses at SFO. From SFO to Richmond it is 57.4 km between the first and last platform centres, as in BART's own route shape, and 68 minutes in the timetable on every through trip. The leg between Millbrae and SFO is another 2.7 km.

Going north the train runs on the Richmond-bound track the whole way. In San Francisco this is the track the first Balboa Park to Embarcadero and West Oakland routes used, so all of that is reused unchanged. Going south it runs on the other track.

## How the route fits the existing track

`pipeline/build_red_line.py` builds `assets/sf/centerline_red.json`. It takes OpenStreetMap's route relation 2851613 ("BART Red Line: Millbrae => SFO Airport => Richmond"), whose ways are listed in travel order, from the SFO reversal on, follows Richmond's tail track 300 m toward the yard, and smooths it exactly as `build_centerline.py` smooths the San Francisco track. The West Oakland route's points are then copied in unchanged from s 0 to s 20068. The Millbrae leg is a track of its own, `centerline_red_millbrae.json`, from `pipeline/build_red_millbrae.py`, and `pipeline/build_reverse_lines.py` makes the tracks for driving south. The new track before Balboa Park gets negative arclength, so s 0 is still 300 m before Balboa Park and every model already placed by arclength stays where it is. Where the new track meets the old, the small difference between the two smoothings is eased out over 400 m (`BLEND_M`), so the line has no step.

| Stretch | Arclength (m) | Source |
|---|---|---|
| Millbrae to SFO | -18580 to -15650 | New, `build_red_millbrae.py` |
| SFO to Balboa Park | -15648 to 0 | New, `build_red_line.py` |
| Balboa Park to West Oakland | 0 to 20068 | `centerline_west_oakland.json`, unchanged |
| West Oakland to Richmond | 20068 to 42282 | New, `build_red_line.py` |

## Stations

Arclengths are the platform's ends on the sim's track from `centerline_red.json`. "Side" is where the platform is for a northbound train. Sources: Wikipedia station articles (linked by name) and the research notes below; OSM gives the platform positions.

| Station | Platform s (m) | Structure | Platform for Red-N | Opened, architect | Design family |
|---|---|---|---|---|---|
| [SFO](https://en.wikipedia.org/wiki/San_Francisco_International_Airport_station) | -15648 to -15434 | Elevated stub terminal inside an enclosed hall, 3 tracks, 2 island platforms | Middle track, a platform on each side (the 2025 Cab Cam, video s 27 to 33; Wikipedia says the north track serves San Bruno, but the filmed Red train came from Millbrae and left from the middle track) | 2003, HNTB | 2003 airport extension |
| [San Bruno](https://en.wikipedia.org/wiki/San_Bruno_station_(BART)) | -12088 to -11872 | Open cut, island platform, 2 tracks, vaulted roof on delta trusses ([OPAC](https://opacengineers.com/projects/BARTSanBruno)) | Left | 2003 | 2003 airport extension |
| [South San Francisco](https://en.wikipedia.org/wiki/South_San_Francisco_station_(BART)) | -8182 to -7966 | Underground, island platform, 2 tracks, 700 ft platform ([OPAC](https://www.opacengineers.com/projects/BARTSouthSanFrancisco)) | Left | 2003 | 2003 airport extension |
| [Colma](https://en.wikipedia.org/wiki/Colma_station) | -5137 to -4926 | Open cut, 3 tracks, island between the two eastern tracks and a side platform on the west track | Left (island) | 1996 | Colma (one of a kind) |
| [Daly City](https://en.wikipedia.org/wiki/Daly_City_station) | -2584 to -2371 | Elevated, 3 tracks, island between middle and east tracks, side platform on the west track | Left (island); the track a through Red-N train uses since August 2026 is not published | 1973, Gerald McCue & Associates | 1970s aerial island |
| Balboa Park to West Oakland | 300 to 19769 | Already modelled | | | |
| [12th St Oakland City Center](https://en.wikipedia.org/wiki/12th_Street_Oakland_City_Center_station) | 22089 to 22326 | Underground, three levels; level 2 is an island with northbound tracks C1 and CX, level 3 a side platform for southbound C2 | Upper level, track C1, island on the left ([Oakland Wye](https://en.wikipedia.org/wiki/Oakland_Wye)) | 1972, Gerald McCue & Associates; red brick | Oakland two-level subway |
| [19th St Oakland](https://en.wikipedia.org/wiki/19th_Street_Oakland_station) | 22671 to 22908 | Same layout as 12th St | Upper level, track C1, left | 1972, same architect; blue brick | Oakland two-level subway |
| [MacArthur](https://en.wikipedia.org/wiki/MacArthur_station_(BART)) | 25106 to 25319 | Elevated in the SR 24 median, 4 tracks, 2 island platforms | Track 1 (outer), island on the left | 1972, Maher & Martens | 1970s aerial island |
| [Ashby](https://en.wikipedia.org/wiki/Ashby_station_(BART)) | 27893 to 28121 | Underground below Adeline St, island platform, 2 tracks | Left | 1973, Maher & Martens | Berkeley subway |
| [Downtown Berkeley](https://en.wikipedia.org/wiki/Downtown_Berkeley_station) | 29858 to 30071 | Underground below Shattuck Ave, island platform, 2 tracks | Left | 1973, Maher & Martens with Parsons Brinckerhoff | Berkeley subway |
| [North Berkeley](https://en.wikipedia.org/wiki/North_Berkeley_station) | 31537 to 31750 | Underground, island platform, 2 tracks, coffered concrete ceiling | Left | 1973, Kitchen & Hunt | Berkeley subway |
| [El Cerrito Plaza](https://en.wikipedia.org/wiki/El_Cerrito_Plaza_station) | 35072 to 35288 | Elevated, 2 side platforms, concrete canopies over part of the length | Right | 1973, DeMars & Wells | East Bay aerial side platform |
| [El Cerrito del Norte](https://en.wikipedia.org/wiki/El_Cerrito_del_Norte_station) | 38037 to 38251 | Elevated, 2 side platforms, nearly identical to El Cerrito Plaza | Right | 1973, DeMars & Wells; expanded 2017 to 2021 | East Bay aerial side platform |
| [Richmond](https://en.wikipedia.org/wiki/Richmond_station_(California)) | 41771 to 41984 | At grade terminal, island platform, 2 BART tracks, Amtrak platform to the west, dark flat canopy | Left | 1973, Maher & Martens | 1970s at-grade island |

Millbrae, the line's other end, is at grade beside Caltrain, with its platform centre at s -18475.

OpenStreetMap maps SFO's BART platforms only as platform edges; the one platform way there is the AirTrain's. So their ends above are BART's standard 700 ft (10 cars of 70 ft), measured from the bumper at the end of the track.

## Structures between stations

From OpenStreetMap's way tags along the relation (bridge, tunnel, cutting), with the research notes' cross-checks. The full list with arclengths is the `segments` array in `centerline_red.json`.

Peninsula, northbound:
- SFO out to the main line: aerial over Caltrain and US 101 on the wye's north leg, down to grade near San Antonio Ave in San Bruno, then the junction with the line from Millbrae.
- Into the subway near Huntington Ave. San Bruno sits in an open cut; then subway through South San Francisco to just south of Colma. The airport extension is 8.7 mi long: 6.1 mi subway, 1.2 mi aerial, 1.4 mi at grade ([History of BART](https://en.wikipedia.org/wiki/History_of_Bay_Area_Rapid_Transit)), built cut-and-cover under about 20 streets ([Tutor Perini](https://tutorperini.com/projects/rail-mass-transit/bart-san-francisco-airport-extension/)).
- Colma in an open cut, then at grade in a cut past Daly City Yard, with short covered sections under Washington St, School St and I-280.
- Aerial from Junipero Serra Blvd into Daly City, aerial north of it, then at grade and into the box tunnel at Balboa Park (already built from s 0).

East Bay, northbound:
- West Oakland on its aerial structure, then down into the Oakland subway near 5th St and Washington St, through the Oakland Wye (really 18 mph on most tracks and 36 mph on CX; see Speeds) to 12th St and 19th St under Broadway.
- Out of the tunnel near 23rd St, at grade in the SR 24 median with short bridges over cross streets, to MacArthur.
- Aerial for about 1.4 km along Martin Luther King Jr Way, then the portal at Adeline St into the Berkeley subway (Ashby, Downtown Berkeley, North Berkeley). Berkeley voted a tax to put its line underground ([History of BART](https://en.wikipedia.org/wiki/History_of_Bay_Area_Rapid_Transit)).
- The north portal on the Ohlone Greenway in Westbrae, then aerial along the old Santa Fe right of way through Albany and El Cerrito past both El Cerrito stations ([Ohlone Greenway](https://en.wikipedia.org/wiki/Ohlone_Greenway)).
- At grade, a short underpass under I-80, an aerial curve near 23rd St onto the old Southern Pacific alignment, a bridge over Macdonald Ave and the at-grade station at Richmond ([Richmond station](https://en.wikipedia.org/wiki/Richmond_station_(California))).

## What the 2025 Cab Cam shows

BART's Cab Cam ride "Red Line from Millbrae to Richmond (by way of SFO)" (video [yYVpPqd66FA](https://www.youtube.com/watch?v=yYVpPqd66FA), a 10x time-lapse) was read one frame per video second (ten real seconds). It is reference only; frames stay in `data/cabcam/red/`. Times are video seconds.

| Video s | What |
|---|---|
| 0 to 18 | Millbrae, its tunnel, then at grade and onto the aerial wye toward SFO |
| 19 to 34 | SFO: an enclosed hall with a white ceiling and glass walls; the train stands on the middle track with a platform edge on each side |
| 35 to 42 | Aerial out of SFO, then at grade beside a freeway |
| 43 to 50 | Cut-and-cover box tunnel (flat roof, straight walls) |
| 51 to 58 | San Bruno: platform on the left under a curved concrete vault, ribbed metal panels on the right wall |
| 59 to 72 | Box tunnel |
| 73 to 77 | South San Francisco: platform on the left, ribbed metal wall on the right, low ceiling with lamp lines |
| 78 to 88 | Box tunnel |
| 89 to 95 | Open cut, then Colma: platform on the left under the garage's columns, then open sky; a tall wall on the right |
| 96 to 103 | "Daly City Yard" caption, a short tunnel under I-280, a cut with high walls on the right, another short tunnel |
| 104 to 111 | At grade and aerial into Daly City |
| 281 to 287 | Portal past West Oakland, then a box tunnel with flat walls and roof. The track to Lake Merritt leaves on the right beside a white pillar ("Oakland Wye" caption) |
| 287 to 292 | Ring-lined bored tunnel, then a box again for the last 65 m before 12th St, where the track from Lake Merritt joins from the right. Green signals |
| 293 to 298 | 12th St: island on the left, red tile wall band, white wall on the right |
| 299 to 308 | Bore; 19th St: island on the left, blue wall band, large "19th St Oakland" lettering on the right wall |
| 309 to 315 | Box with flat walls and roof, then a portal under the freeway |
| 316 to 341 | At grade in the freeway median; MacArthur: island on the left under a slatted roof, red steel cross-bracing between the tracks |
| 342 to 356 | At grade, a short tunnel, then aerial: a double-track concrete deck with low concrete parapets |
| 357 to 393 | Smooth concrete tunnels with no ring flanges (cut-and-cover, see below); Ashby (island on the left, light panelled walls), Downtown Berkeley (brick walls, platform on the left), North Berkeley (dark ceiling, light panels) |
| 394 to 408 | Concrete tunnel, the north portal in a walled cut, then aerial deck with parapets |
| 409 to 413 | El Cerrito Plaza: side platform on the right with a long concrete canopy |
| 414 to 431 | Aerial deck; El Cerrito del Norte: side platform on the right, canopy |
| 432 to 453 | Aerial, then at grade; Richmond: platform on the left, dark flat canopy, tall lamp posts |

Berkeley's tunnels show no ring flanges in either Cab Cam ride, and the trainway past Downtown Berkeley's platform is a cast concrete vault (75uZBphGvhE s 76). The Berkeley Historical Society has a photo of the "cut and cover process along Hearst Street at Grove", c. 1966 to 1969 ([BART construction](https://hub.catalogit.app/berkeley-historical-society-museum/folder/entry/bart-construction)). The arched shape is ASSUMED, since the kit has no closer section. Open track in the East Bay is mostly aerial. Looked at closely (frame f0805, video s 402), what reads as one deck is two girders side by side, one per track, each with a low kerb and no wall at its edges and a narrow gap between them, as OPAC describes the R Line viaducts. The other track is always in view beside the train.

## The Berkeley subway's shape

Looked at again on 2026-12-15, frame by frame in both Red Line Cab Cams ([yYVpPqd66FA](https://www.youtube.com/watch?v=yYVpPqd66FA) toward Richmond, [75uZBphGvhE](https://www.youtube.com/watch?v=75uZBphGvhE) toward Millbrae). Most of it is a concrete box. The smooth round bore the sim builds there is right only for a short stretch north of Downtown Berkeley. Places are s, metres along our track. They are good to about 10 m on the ride toward Richmond and 50 m on the other.

| Stretch | Shape | How we know |
|---|---|---|
| Adeline portal (27474) to Ashby, and Ashby (28141) to Downtown Berkeley (29838) | box, one per track | seen in both rides |
| Downtown Berkeley (about 30095) to about 30610; on the southbound track to about 30690 | round bore with lengthwise ribs | seen in both rides |
| from there to North Berkeley, and on to the Westbrae portal (32401) | box | seen in both rides |
| about 30780 to 30940 | the box's left wall opens to the other track, with a column | seen in both rides; what stands there (a crossover, by the look of it) is a guess |

Sizes and fittings of the box, from the train's side in either direction, left and right of the middle of the track:

| Part | Where | How we know |
|---|---|---|
| Walls | 2.75 m left, 2.25 m right | measured in blurred frames with the rails as the scale, good to about 0.2 m |
| Roof | 4.45 m over the rail | measured the same way, 4.2 to 4.45 |
| Top corners | cut off by a slope from 3.54 m up the wall to 0.55 m in along the roof | the slope is seen at the mouth north of Ashby (video s 365.3 to 365.5); its size is measured, good to about 0.2 m |
| Walkway | left, edge at 1.67 m, 0.73 m over the rail | measured 1.5 to 1.64 m; the kit's 1.67 m is kept |
| Handrail | left wall, about 1.53 m over the rail | measured |
| Pipes | left: one on the wall at 2.9 m, two on the slope, one where the slope meets the roof. Right: two on the slope. Roof: four thin ones | seen as dark lines; each stands at the angle measured from the camera. How thick they are is a guess |
| Lamps | on the left slope, between its two pipes, about 15 m apart | seen. Only runs of them are lit: s 29281 to 29395, 29500 to 29526, 29590 to 29660 and from 29690 on toward Richmond, and far fewer toward Millbrae. The unlit ones are not seen |
| Milepost plates | high on the left wall | seen in both rides |
| Right wall | plain | seen |
| Third rail | right | seen |
| Space between the two boxes | not known | the tracks are drawn 7.3 m apart or more, which leaves about 1.8 m of concrete: a guess |

Documents agree that it was dug as a trench, and none of them gives a width or a height. BART's 2022 request for developers at North Berkeley calls the subway there a "cut & cover tunnel" (NB RFQ, 6 July 2022, bart.gov). The environmental review for the housing next to that station describes undocumented fill up to 35 ft thick beside the tunnels (NBB PSH ERR, berkeleyca.gov), which would be the filled trench. The Berkeley Historical Society has photos of the open trench on Shattuck Avenue and of the "cut and cover process" on Hearst Street at Grove ([BART construction](https://hub.catalogit.app/berkeley-historical-society-museum/folder/entry/bart-construction)). BART's criteria for cut-and-cover lines describe "reinforced concrete box structures, with walls and slabs acting one-way" (BART Facilities Standards, copy at acgov.org). No document found says how the round stretch was dug.

## Speeds

OpenStreetMap has `maxspeed` on the Peninsula ways (70, 50, 36 and 27 mph steps into stations) and the West Oakland area; the East Bay north of the Oakland subway and San Francisco's subway have none. The sim used BART's 70 mph line speed there (BART System Facts) at first; those stretches now take speeds fitted to the Cab Cam, described below. These are volunteer tags, not BART documents. OSM tags the Transbay Tube 80 mph, its design speed; `way_kmh` in pipeline/red_line_speeds.py caps every tag at 70 mph, the most BART runs. OSM has no maxspeed on the SFO wye or the Millbrae leg. Those speeds are derived from the two 2025 Red Line Cab Cam rides, Millbrae to Richmond (yYVpPqd66FA) and Richmond to Millbrae (75uZBphGvhE), with align_cabcam's trackbed odometry, each leg scaled to the centerline distance between its stops. The held speeds are snapped to BART's fixed speed codes of 0, 6, 18, 27, 36, 50 and 70 mph ([BART Sustainable Communities Operations Analysis](https://www.bart.gov/sites/default/files/docs/BART%20SCOA%20Final%20Report%20June%202013.pdf), Arup 2013, p. 23). Both rides creep at about 6 mph over the last 100 m into SFO's stub, run 18 mph before that and hold 36 mph on the wye's aerial curves. They run 50 mph on the Millbrae leg's open and tunnel track and 27 then 18 mph into Millbrae. The table is `DERIVED_MPH` in pipeline/red_line_speeds.py, and the centerlines mark those rows `derived, Cab Cam`. No fan or BART speed map of the SFO wye was found.

Where OSM has no `maxspeed`, the Red Line's codes come from the Millbrae to Richmond Cab Cam ride (yYVpPqd66FA). That covers San Francisco's subway (s 544 to 10831) and 19th St to Richmond (s 23417 to 42282). On the 70 mph default the sim's automatic run took 14:18 from MacArthur to Richmond, against 18:30 on the Cab Cam and 19:00 in the timetable. `pipeline/fit_cabcam_speeds.py` follows the trackbed through the whole ride with `align_cabcam.py`'s odometry. It scales each leg to the centerline distance between the two stop marks, finds stretches of 250 m or more where the speed holds within 3 mph, and snaps each one up to the next of BART's codes after allowing 3 mph for ATO running under the code. Between two held stretches the higher code applies, and from a stop to the first held stretch, that stretch's code. The rows are `DERIVED_MPH["red"]`. The line the other way takes them beside it, as it takes the forward track's other limits. In San Francisco the forward run still uses the 2023 film's limits.

Over a platform the game holds 36 mph, from 100 m before it to 60 m past it, unless the line has a lower limit there (`withPlatformCodes` in sim/src/track.js). That figure is inferred, because no BART list of codes was found. It rests on four sources:

- The filmed train of 2023 held 32 to 34 mph some 80 to 300 m before 7 of San Francisco's 8 stops (`assets/sf/speed_profile.json`), which is just under a 36 mph code.
- The Millbrae to Richmond Cab Cam ride (yYVpPqd66FA) was down to 42 mph 300 m before El Cerrito Plaza's stop mark and 37 mph at 200 m, and held 34 mph from 400 to 150 m before El Cerrito del Norte's.
- OpenStreetMap tags 36 mph over San Bruno, South San Francisco, Colma, Balboa Park, West Oakland and 12th St, on average from 103 m before the platform to 63 m past it.
- CPUC [Decision 81248](https://files.cpuc.ca.gov/LegacyCPUCDecisionsAndResolutions/Decisions/Decisions_D73751_to_D86500/D81248_19730410_C9445.pdf) (1973) says trains are positioned at stations "by transmission of speed signals".

The fit alone changes code where a train's front stood, so a standing train read one code or the other by centimetres, up to 70 mph. The 36 mph adds 16 s of running to a trip toward Richmond and 40 s toward Millbrae. It is kept short because long slow stretches are no fun to drive.

The fit has limits. Each leg's average speed is exact by construction, but the shape between stops comes from a tracker that loses the trackbed in blur and in dark bores. Held speeds are good to about 3 mph, span ends to about 50 m, and stops to 5 s. The codes are what one 2025 train held on one run, not BART's signal plan: a held 27 mph could be a slow order or a train ahead. The Richmond to Millbrae ride (75uZBphGvhE) could not be used. Its tracker shifts stay near zero at line speed, and the cause was not found. With the fitted codes the automatic run from MacArthur to Richmond takes 16:21. The rest of the gap is in how the real ATO accelerates and brakes: the real train reaches its codes later and leaves them earlier. That part is left to ATO.

SFO's approach is faster than the real line on purpose. The real crawl is too slow to be fun. Both Cab Cam rides creep into SFO's stub at about 6 mph and come in at 18 mph before that. The sim now runs 36 mph until 200 m before the stop mark, then 18 mph, both ways and on the way out. Those rows are marked `gameplay` with that date in `DERIVED_MPH` and in the centerlines, and the real codes are kept in a comment beside them. Under ATO, Millbrae to SFO now takes 186 s (it was 268 s; the timetable gives 240 s and the Cab Cam 248 s), and San Bruno to SFO 193 s (it was 244 s).

The Oakland Wye and the way out of MacArthur are also faster than the real line on purpose. The long slow stretches were realistic but no fun. The real codes are 18 mph through the whole wye, 27 mph before it, and 27 mph southbound from MacArthur to the Oakland tunnel. The sim holds 27 mph only on the wye's tightest curve, about 230 m, and 36 mph on either side of it. Southbound from MacArthur it runs 50 mph along the freeway and 36 mph on the last curves. The short 27 mph before Ashby is 36. No curve changed here asks more than 1.1 m/s² sideways, less than the 1.3 to 1.7 m/s² of the 36 mph curves by 19th St. Under ATO, West Oakland to 12th St takes 175 s each way (it was 240 and 244 s; the timetable gives 180 and 240 s), and MacArthur to 19th St takes 149 s (it was 208 s; the timetable gives 180 s). These rows are marked `gameplay` with that date, and the real codes are in comments in `pipeline/red_line_speeds.py` and `pipeline/build_reverse_lines.py`.

## Heights

Heights for the new track are rough. On open and cut track they are the USGS 3DEP ground; on aerial track the ground plus 6.7 m (BART's 22 ft aerial transition structure, an assumption for every aerial stretch); in the subway the street minus an estimated platform depth (two levels of 5.5 m unless OpenStreetMap gives a level tag), with straight grades between, kept at least 7 m under the surface and held to 4 percent. Each station's `elevation_source` in the centerline says which applies. Where the model ran far off the real deck, the height now comes from the USGS lidar, which sees the deck from the air (`pipeline/red_line_decks.py`). San Bruno's track lies where the lidar sees its platform through the station's open ends, about 7 m lower and up to 7 m to the side of where the map put it; every point keeps its s (`pipeline/red_line_san_bruno.py`). From Oakland's tunnel mouth to MacArthur the rail follows the lidar's trackbed, one even 4 percent climb (`pipeline/red_line_incline.py`). The track at SFO is still too low, by 7 to 8 m: the lidar has BART's deck at 16.5 to 18.7 m and the sim's rail lies at 9.0 to 9.5 m.

## Design families for the station models

Many Red Line stations were built to a shared design. Their first plain models came from one Blender script per family. Each station has since been modelled again in a script of its own (the two El Cerrito stations share one, and so do 12th and 19th St):

| Family | Stations | What differs between them |
|---|---|---|
| Oakland two-level subway | 12th St, 19th St | Brick colour (red, blue), platform length, column rhythm |
| Berkeley subway island | Ashby, Downtown Berkeley, North Berkeley | Ceiling (flat, coffered), wall panels, tile colour |
| East Bay aerial side platform | El Cerrito Plaza, El Cerrito del Norte | Canopy length, railing, lamp posts |
| 1970s aerial or at-grade island | MacArthur, Daly City, Richmond | Number of tracks beside the island, canopy shape and colour |
| 2003 airport extension | San Bruno, South San Francisco, SFO | Vault (open cut or underground), enclosed hall at SFO |
| Colma | Colma | One of a kind; may reuse the extension's parts |

## How the new stretches are built

Each piece is a script that reads `centerline_red.json`, so a change to the line flows through by rerunning them in order.

| Piece | Script | What it rests on |
|---|---|---|
| Our track | `blender/build_red_line_track.sh` (build_track.py in 1 km pieces) | the centerline |
| The other track | `pipeline/red_line_open.py`, then the same shell script | OSM relation 2851612, measured sideways from our track every 2 m and smoothed like the centerline. Its rails are left out from Balboa Park to West Oakland, where the older models lay them, at SFO's platform, and past the crossover on the SFO wye, where it runs on our track (`rails_elsewhere` in `centerline_red_other.json`) |
| Tunnels | `blender/build_red_tunnels.py` | the San Francisco tunnel kit, unchanged: box on the Peninsula, steel rings in the Oakland subway as far as 19th St and a box from there to the mouth by MacArthur, and in the Berkeley subway a box per track from the Adeline portal to Downtown Berkeley and from about s 30690 to the Westbrae portal, smooth concrete only between (BERKELEY_BOXES). The MacArthur and Berkeley boxes take the grey of the 2025 Cab Cam's walls (`tunnel_common.TYPE_FIT` "east bay box") |
| The Oakland Wye | `pipeline/oakland_wye.py` (the lines), `blender/oakland_wye.py` (the tunnels), `blender/build_corridor_tracks.sh` (the rails) | Four tracks that leave ours or the southbound one for Lake Merritt, two on each level, at the switches the Cab Cam shows. Both main tunnels are boxes there and widen toward each switch. The side tunnels end in the dark 100 to 150 m past the wall between the two tracks, out of sight. Their curves after that wall are guessed, and no trains use them yet |
| Crossovers | `blender/build_crossovers.py` | Six, in three pairs: before West Oakland (middles at s 18932 and 19028), south of MacArthur to the middle track (s 24000 and 24310) and before El Cerrito del Norte (s 37888 and 37958). Their ends are OpenStreetMap's `service=crossover` ways, and the parts are sized after BART's Facilities Standards and the Cab Cam. The line has others that are still plain track, among them the pair south of Daly City |
| Aerial structures | `blender/build_red_aerial.py` | one precast girder per track on single-column hammerhead piers ([OPAC](https://opacengineers.com/projects/BARTretrofit) for the R Line; the Structurae paper on the A Line; the Fremont Line retrofit IS/MND for hexagonal columns). The Cab Cam shows a gap between the girders, so the tracks are held at least 4.7 m apart on aerial track. On the SFO extension the girders are troughs with raised edges; elsewhere they have a low kerb and no wall at the edge. Girder depth, edge height and the 25 m pier spacing are assumed: no public source gives them |
| Stations | `blender/build_station_*.py`, one per station or pair, laid out in `pipeline/red_line_stations.py` | OSM platform edges, the Cab Cam, openly licensed photos and BART's station maps. Walls, floors and signs are drawn by code, and the light of the covered stations is baked into them. The models are 3.9 to 20.5 MB, and their web copies 0.5 to 4.5 MB. |
| Ground and buildings | `pipeline/red_line_ground.py`, then `blender/build_red_ground.py` (also part `west_oakland`, the Oakland portal to West Oakland, shared with the Yellow route and so left without a route tag) | USGS 3DEP bare earth, NAIP Plus photos (0.6 m near the track, with San Francisco's close-up detail) and OSM footprints walled with San Francisco's facade atlases; the Port of Oakland's container cranes from OSM on the West Oakland horizon: 10 m cells out to 300 m in 500 m tiles that stream with the train, and 50 m cells out to 3 km that stay loaded for the horizon. Inside San Francisco's far square, `build_far_terrain.py --red-line` sinks that ground along the Red Line so the near tiles lie on top |

Piers stand on the 3DEP ground under the column. The ground is held under open track, clear of the girders under aerial track and over tunnel roofs, then slopes back to the lidar at 1 in 2.

## Open questions

- Which Daly City track a northbound through Red train uses since August 10, 2026.
- Where exactly SFO's platform ends against the bumper.
- Platform depths at 12th St, 19th St and the Berkeley stations.
- Published grades and speed limits on the East Bay R-Line.
- Colma's architect.
- Portal positions from BART documents rather than OpenStreetMap.
