# What BART's Cab Cam videos show

Findings from BART's 2025 Cab Cam series, compared with a 2023 cab-view film and with the simulator. The two Yellow line videos cover the San Francisco stretch in both directions: SFO to Antioch (2KqdAlQvj1A, called "east" below, the film's direction) and Antioch to SFO (A0pzxLuFbIs, "west", the other track). The videos are BART's, on YouTube. The frames cited here (`data/cabcam/frames/`) are not in the repository, and no picture from them goes into the project.

The measurements are made by `pipeline/align_cabcam.py` and stored in `assets/sf/cabcam_alignment.json`. Times called "video s" are seconds into the video; every other time is real seconds.

## The time-lapse factor

Every Cab Cam video plays at about ten times real speed. Real time cannot be read from the picture, and the music soundtrack carries no ride sound, so the factor was checked against things whose real duration is known.

Leg times, from the departure to the next stop, in the film's direction:

| Leg | Film 2023, real s | Cab Cam, video s | Ratio |
|---|---|---|---|
| Balboa Park to Glen Park | 114.9 | 11.51 | 9.98 |
| Glen Park to 24th St | 143.4 | 15.08 | 9.51 |
| 24th St to 16th St | 93.1 | 9.21 | 10.11 |
| 16th St to Civic Center | 101.3 | 10.68 | 9.49 (the film has a hidden cut on this leg, so its time is short) |
| Civic Center to Powell St | 64.5 | 6.31 | 10.22 |
| Powell St to Montgomery St | 67.0 | 6.68 | 10.03 |
| Montgomery St to Embarcadero | 54.2 | 5.21 | 10.40 |
| Embarcadero to West Oakland | 375.0 | 39.80 | 9.42 |

Three more checks:

- Dwells at ten times come out at 22 to 31 s east, about what the film shows (21 to 29 s).
- Braking from 30 mph to the stop takes 15.5 to 16.7 s at ten times, against the film's 15.9 s.
- Whole trips run about a tenth of the GTFS schedule on every line: 9.2 to 10.7 times, 10.15 and 10.11 for the two Yellow line videos.

Everything below uses exactly 10. The leg ratios scatter by about ±4 %. Part of that is real, because the 2025 train is a different train under the same speed codes, so the factor is good to about ±3 %. The time-lapse also looks uniform: stops show identical frames for 2.2 to 3.2 video seconds, and nothing suggests a change of speed inside a leg.

## Acceleration and braking

Speed comes from trackbed odometry. In each frame the strip of trackbed between the rails is resampled on the inverse of its height in the image, which is proportional to distance ahead. The strip then simply shifts as the train moves, and the shift between frames is tracked as in `pipeline/align_film.py`. The scale comes from the centerline distance between stops: 1120 per unit shift on the west ride, with the seven legs agreeing within ±4 %. On the east ride it is 980, from the three legs where the tracker held. In the dark bores at speed it loses the blurred trackbed, so the east legs scatter from 838 to 1299. Above about 50 mph the tracker is unreliable on both rides; plots are in `data/cabcam/frames/speed_A0pz_418_516.png` and `speed_2Kqd_106_240.png`.

Accuracy: the time factor (±3 %) counts twice in an acceleration, and the scale adds ±4 % west and about ±8 % east. Rates are good to about ±10 % west and ±15 % east.

### From a standing start

Median real seconds from the first movement to each speed, over every San Francisco departure:

| | 10 mph | 20 mph | 30 mph | 40 mph | 50 mph |
|---|---|---|---|---|---|
| Cab Cam 2025, west (8 departures) | 3.7 | 7.5 | 11.2 | 15.0 | 20.0 |
| Cab Cam 2025, east (9 departures, 6 reach 50) | 3.0 | 7.3 | 10.3 | 13.0 | 18.7 |
| Film 2023, legacy cars (`assets/sf/film_alignment.json`) | 3.5 | 7.3 | 10.7 | 14.4 | 24.5 (3 legs) |
| Simulator on 5 December, from zero acceleration | 4.0 | 7.4 | 10.8 | 14.6 | 19.7 |
| Simulator on 5 December, starting from full service brake | 5.2 | 8.6 | 12.0 | 15.8 | 20.9 |
| Simulator now, from rest | 3.5 | 6.7 | 9.8 | 13.5 | 18.2 |

The simulator rows come from `sim/src/config.js` PERFORMANCE run through the formulas in `sim/src/train.js` on level track. On 5 December it reached 60 mph at 26.0 s and 70 mph at 33.8 s. Now it reaches them at 24.1 s and 31.7 s.

Today's trains average 2.7 to 2.9 mph/s from 0 to 30 mph. Between 10 and 30 mph they average 2.7 mph/s in both directions (7.3 to 7.5 s), against 2.9 mph/s for the simulator (6.8 s); the difference is inside the error, so the real plateau is close to the config's 3.0 mph/s or slightly under it. From 30 to 50 mph they average 2.3 to 2.4 mph/s, against 2.2 for the simulator's constant-power curve. Above 50 mph the only usable stretch is the west run from 24th St toward Glen Park, which climbs from 50 to about 65 mph at roughly 1.4 mph/s. That is rough.

The real trains are not faster than the simulator's 3.0 mph/s. Counted from the first movement, the simulator's curve is within about 1 s of the real trains at every speed up to 50 mph, which is inside the measurement error. The "from full service brake" row is the same curve 1.2 s later: that simulator wound the brake down at the jerk limit before it applied power, and the train stood still during that time. A higher jerk limit alone changed little; at 4 or 5 mph/s² it still needed 3.7 to 3.8 s to reach 10 mph from rest. The 2023 film's legacy train matched today's trains to 40 mph and was 4 to 6 s slower to 50 mph.

The recommendations for `PERFORMANCE` on 5 December: keep `accelMph` at 3.0 and the constant-power curve. If the simulator feels slow, look at the 1.2 s before it moves (brake wind-down before power) and at how the handle and automatic operation apply power, not at the traction rate. A rate above about 3.2 mph/s is not supported by these measurements. Since then `sim/src/train.js` applies power at once from a stand, and `sim/src/config.js` sets `accelMph` to 3.2 and `jerkMph` to 5.0, fitted to the same videos' times (`data/cabcam/work/perf_table.txt`). That gives the last row of the table.

### Braking into stations

Median real seconds before the stop at which the train is still at each speed:

| | 30 mph | 20 mph | 10 mph |
|---|---|---|---|
| Cab Cam 2025, west | 15.5 | 11.3 | 5.2 |
| Cab Cam 2025, east | 16.7 | 11.3 | 4.3 |
| Film 2023 | 15.9 | 11.3 | 6.3 |
| Simulator's automatic operation at 2.7 mph/s (about) | 11.6 | 7.9 | 4.2 |

Real automatic station stops average about 1.9 mph/s from 30 mph. The firmest part is 30 to 20 mph, at 2.2 to 2.5 mph/s, followed by about 1.5 mph/s from 20 to 10 mph and a gentle last 10 mph. Nothing near the 3.0 mph/s full service rate appears in normal stops. The film's train did the same, so this has not changed with the new cars.

The simulator's automatic operation brakes at 2.7 mph/s (`atoBrakeMph`), so it starts braking later and stops harder than the real trains. A target of 2.0 to 2.2 mph/s with the same jerk limit would match better. `sim/src/config.js` keeps 2.7, the bottom of the published full service band.

Platform entry to stop takes 21 to 26 s real, against the film's 24 to 28 s.

### Dwell times

East, the film's direction: 22 to 31 s at every stop from Balboa Park to West Oakland, as in the film. West: Embarcadero 47 s, Montgomery St 47 s, Powell St 43 s, Civic Center 32 s, then 24 to 28 s from 16th St to Balboa Park, with West Oakland 51 s and 12th St Oakland 65 s further up the line. The long Market Street dwells westbound may be scheduling on the day of filming. The platforms were empty, so they are not crowd dwells.

## Where trains stop on the platform

This is the clearest change from the film.

In 2025 the train stops with the camera about 17 to 21 m short of the end of the platform, in both directions and at every San Francisco station checked: east Civic Center, 16th St, Glen Park, Powell St and Montgomery St, and west Civic Center, 16th St, Glen Park and Powell St. The figure is read from the stopped frames. The end of the yellow edge strip sits 40 to 64 px below the vanishing point, the camera is 1.0 to 1.2 m above the platform, and the focal length is about 950 px (`data/cabcam/frames/platform_end_crops.jpg`, `stops/*.jpg`). The nose is a metre or two ahead of the camera. Odometry from the platform entry gives 27 to 31 m, but it starts from a brightness jump that comes a few metres after the true platform start, so it reads long.

The 2023 film's train stopped with its camera at or past the platform end. At Powell St and Montgomery St its stopped view looks at the ventilation structure beyond the platform, while the 2025 view still has 20 m of platform ahead (`data/cabcam/frames/cmp_stop_powell.jpg`, `cmp_stop_montgomery.jpg`).

About 21 m is one Fleet of the Future car (21.34 m). An 8-car train of 70 ft cars (171 m) centred on a 700 ft platform (213 m) stands exactly one car back from each end, as the 2025 ride's train does. The camera's train length was not visible. Since July 20, 2026 BART runs Yellow Line trains of 9 cars, 10 on its busiest runs (BART news, July 9, 2026). A red "8 CARS" stopping sign with an arrow hangs on the far wall of the westbound Powell St platform (`data/cabcam/frames/crop_A0pz_powell_8cars_sign.png`), so stopping points by train length are marked in the stations.

What this means for the project:

- For the 8-car trains of 2025 the stopping point is about one car length (21 m) short of the head end. 10-car trains presumably still stop at the end. Shorter trains stop in the middle of the platform: when 5-car trains first ran on the Red and Orange lines, "BART is advising passengers to wait in the middle of the station platforms" (KALW, March 22, 2022). `STOP` in `sim/src/config.js` now does this: it centres a train on the 700 ft platform (`sim/src/track.js`), so an 8-car train stands one car back.
- `blender/station_details.door_marks` lays the door tiles for a 10-car Fleet of the Future train with its nose at the platform end. An 8-car train standing one car back has its doors on the marks of cars 2 to 9 of that pattern, within 7 cm, because D and E car doors sit at nearly the same offsets. So the marks still work for both stopping points.
- The tiles actually on the platforms do not follow that pattern near the head end. In five of the six stopped frames checked, there is one dark door tile about 6 m ahead of the camera and then plain yellow strip for the remaining 13 m or so. The 10-car pattern from the end would put tiles 5.5 m and 15.7 m from the end, so two would be in view. The tiles still on the platforms may be the older 35 ft grid. The tiles are mid-grey in the 2025 frames, not black. No "Middle Door" decals were visible in the stretch ahead of the stopped train.

## What else changed since the 2023 film

The 2025 frames are sharp, colour-neutral and lit by white fluorescent light. The film's teal and orange grade is not in them, so they are a better reference for true surface colours. The project's plan is to grade the whole frame in the sim, so textures should be checked against these neutral frames.

- Train type. The film's train was a legacy car: its intro shows the camera pressed onto a legacy car's nose. It passed legacy trains at the opposite platforms at Glen Park and 16th St. In 2025 BART's schedule ran only Fleet of the Future trains ([Top accomplishments of 2025](https://www.bart.gov/node/44821)). Anything in the sim or models taken from the film's own train or its passing trains (stop position, train shapes, door spacing) is legacy-era.
- Advertising. The right-hand wall panels changed between 2023 and 2025. At Montgomery St they were yellow in the film and are lilac-purple in 2025. At Powell St they were red and are teal-blue. At Civic Center there is now a long multicoloured panel near the head end (`data/cabcam/frames/approach_2Kqd_mont_powell_emb_civic.jpg`). Adverts rotate, so the film's colours are one moment, not a fixed fact. The Powell St model's red panels follow the film (`data/stations/powell/shots/powell_compare.jpg`).
- Station name plaques. On the trackside wall near the head end, every Market Street and Mission Street station has a large panel with grey lettering: "Powell Street Station", "Montgomery Street Station", "Civic Center Station", "16th St Mission", "24th St Mission". The panels are in full view from a stopped 2025 train. The Powell St model's plaque was a small card with small lettering, while the real panel is large and its lettering fills it (`data/cabcam/frames/stops/east_powell_street_177.4s.jpg`). The plates in these stations' models are now sized and lettered from these frames (`blender/wall_names.py`).
- Unchanged. The hanging platform signs with the station name and pictograms, the red LED signs over the platforms, the tactile strip, the tiled floors, the orange band along the top of the Powell St wall, and the tunnels and portals all look as they do in the film.

## The outbound direction

The westbound video, toward Daly City and SFO, is the only footage the project has of the other track. In San Francisco it shows the following (`data/cabcam/frames/outbound_sf_overview.jpg` and `stops/west_*.jpg`).

- The platform is on the left at every station, as eastbound: every station is an island platform. The right side is the outer trackside wall.
- Embarcadero: concrete trackside wall; the train comes in from the Transbay Tube end.
- Montgomery St, Powell St and Civic Center: white panelled walls with the station plaques, and the same ceilings and floors as the eastbound side of the island, seen mirrored.
- 16th St Mission: white panels on the trackside wall with the "16th St Mission" plaque. Across the island the far wall has green, yellow and blue mosaic tile panels.
- 24th St Mission: concrete trackside wall with the plaque; across the island, tan and yellow mosaic tiles.
- Glen Park: board-formed, ribbed concrete on the trackside wall; red and blue panels in the ceiling.
- Between stations it is the same kind of tunnel as eastbound: ring-lined bores with blue lights, short boxes at the station ends, and a lit San Francisco ventilation chamber at the tube end. Out of Glen Park the train runs through the bore to a portal at video 501, then through the open cut beside I-280 with the other track on its left, a box tunnel, and Balboa Park. There it stops facing the box tunnel at the south end, with a ribbed retaining wall on the right.
- The westbound track has its own centerline (`assets/sf/centerline_other.json`), and `cabcam_alignment.json` ties the westbound video to it from Embarcadero to Balboa Park. Its station plaques, wall finishes and the open cut can be modelled from these frames, as the film was used eastbound. The westbound Transbay Tube now has a centerline (`assets/sf/centerline_yellow_toward_balboa_park.json`), but `pipeline/align_cabcam.py` does not use it yet, so that part of the video is not aligned.

## The other lines

The other videos cover more of the system. The Red Line videos add Richmond to MacArthur (Berkeley subway) and Daly City to Millbrae by way of SFO. Orange and Green add Lake Merritt to Berryessa (East Bay aerial, the Hayward yard and the Warm Springs extension). Blue adds Bay Fair to Dublin/Pleasanton through the Dublin hills. Yellow adds the whole Concord line to Antioch. Every line, the Oakland Airport connector included, is filmed in both directions.

## Limits

- Real time comes only from the ten times factor. If BART's editor varied the speed inside a leg, the leg-time checks would not catch it.
- The trackbed tracker fails above about 50 mph in dark bores, so speeds above 50 mph and the 50 mph to top speed rate are rough.
- The stopping distance depends on the focal length and camera height measured from the rails (±10 %).
- One train was filmed per direction, on one day each, at quiet times.
