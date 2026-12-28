# sim

The simulator as a browser game: a main menu, a cab view of the Red Line from Millbrae to Richmond, in either direction, with a throttle and brake handle and station stops, a pause menu, settings, and a results screen. Vite and three.js.

This code loads, places and renders assets. It never builds geometry. The track, tunnels, stations and the train are glTF models built in Blender, and everything else on screen is HTML and CSS.

## Run it

```
cd sim
npm install
npm run dev
```

Open http://localhost:5173/.

URLs with `?s=`, `?centerline=`, `?speed=` or `?play=1` skip the main menu and go straight to driving, for the browser checks below and for debugging. `?s=9500` starts the train at that arclength with the next station ahead as its stop.

The game needs the line's centerline files, the models listed in `assets/sf/models.json` and their textures. They are not in the repository. When one is missing from `assets/`, the development server downloads it from bartsimulator.com the first time the game asks for it and keeps it there (`scripts/site-assets.mjs`; `SITE_ASSETS=off` turns this off). To use models of your own, build them with the pipeline and Blender scripts. After adding one to `assets/sf/models.d/`, run `python3 pipeline/build_models_index.py` from the repo root to rebuild `assets/sf/models.json`, then reload.

## Controls

| Key | Gamepad | Action |
|---|---|---|
| `W` or up arrow | RT or D-pad up | Move the handle one notch toward power. Held, the handle keeps moving and stops at Coast |
| `S` or down arrow | LT or D-pad down | Move the handle one notch toward brake, and held the same way |
| `T` | A | Who drives: Manual, Semi or Auto, in turn. Moving the handle under way goes to manual |
| `O` | D-pad left | Open the doors (stopped on the mark) |
| `X` | D-pad right | Close the doors: the announcement, the chime, then the doors |
| `Space` | Y | Emergency brake. It resets once the train has stopped with the handle at coast or brake |
| `Q` | X | Horn, the electronic one: sounds while held |
| `A` | | Air horn: louder, sounds while held |
| Mouse drag, left and right arrows | Right stick | Look around, in every view |
| `C` | Right stick click | The view back to how it started |
| `V` | B | The next view: Cab, Outside, Passenger, Trackside. `Shift+V` goes back one. RB and LB zoom |
| `E` | Left stick click | The next spot in the view: the other end of the train, the next seat, the next place beside the line (see Views) |
| `B` | | Show or hide the line map in the corner |
| `N` | | The BART system map, also the BART map button at the top right: drag or the arrow keys to move, scroll, pinch or `+` and `-` to zoom, `0` for the whole system, `C` to find the train, `Esc` or `N` to close |
| `H` | View or Back | HUD: full, off or none |
| `?` | | HUD guide: holds the train and labels every item |
| `F` | | Frame rate counter |
| `Esc` or `P` | Menu or Start | Pause menu; in a menu, go back |
| `M` | | Sound on or off |
| `L` | | Film colour grade on or off (also `?grade=0` for off or `?grade=0.6` for 60%) |
| `K` | | Credits |
| `R` | | Restart |

The list lives in `src/ui/input.js`, and the Controls screen prints it from there. Gamepads use the browser's standard layout; in the menus up and down move between controls, left and right change the one selected, A presses and B goes back. The arrow keys, Enter and Esc do the same.

The handle has five power notches, coast, and five brake notches. Brake 5 is full service braking. The handle has travel: it starts moving at once but takes 0.12 s to reach each notch, clicking as it does, and the HUD's quadrant lights each notch it passes (the setting "Handle travel between notches" turns this off). The train follows the handle as fast as a jerk limit of 5 mph/s per second lets its acceleration change, and a standing train starts to move as soon as power is asked for.

### Touch screens

Phones and tablets get a page asking for a computer instead of the game (see Screens and settings). On a computer with a touch screen the sim can show touch controls (`src/ui/touch.js`, with the lever's arithmetic in `src/ui/lever.js`). On the right edge is the master controller: drag it up toward power and down toward brake, with the same notches as the keys, Power 5 to Coast to Brake 5. The emergency brake sits past a red gate below Brake 5, so it takes a deliberate extra pull of two notches' travel beyond full service braking. The lever moves only when the finger moves, so a tap never changes the notch. The HUD's own buttons (Drive, Open and Close, and the row at the top right) work by touch as they are. Dragging on the view looks around, and the view drifts back to straight ahead about a second after you let go. Phones that support the Vibration API tick on each notch.

They show when the main pointer is a finger (`pointer: coarse`). Settings > Touch controls turns them on for any device, or off. On a phone (a touch screen whose short side is at most 600 CSS pixels) Render scale starts at 60% and Draw distance at 400 m, unless you have already chosen them. The HUD and the menus fit a phone held either way, and an upright phone suggests turning it sideways for a wider view.

## How a run works

You pick a starting station and a direction, and start at rest at its platform with the doors open while riders get on and off. Your first move is to close them with `X`, as at any stop: "The doors are closing", the chime, and the doors shut. BART's doors are interlocked with propulsion, so the train takes no power while a door is open (`src/operation.js` has the sources). Then in semi-automatic the train leaves by itself and in manual it waits for power (`W`). In automatic it closes its own doors after the dwell. BART trains normally run semi-automatically, and so does the sim unless you choose otherwise (`src/operation.js`; the screen calls it Semi): between stations the train drives itself under automatic train operation, and at each station it stops with its front on the mark and opens the doors on the platform side, as BART's trains do; you close them, as a BART operator does. BART centres a train on the 700 ft platform, so this 8-car train stops one car (21 m) short of the head end, and a 10-car train would stop at the end. The HUD counts down to the door warning. The doors stand open 20 s, or at the nine stations where the film stops, the filmed train's whole stand (21 to 29 s) less the 8.2 s from the door chime to moving off. So a train stands about 28 s at the other stations, where BART's timetable allows 20 s for the whole stop. Press `X` when you are ready and the train says "The doors are closing", then the chime sounds and the doors shut, 12.6 s in all, and the train leaves by itself. The run ends at the end of the line, where the doors open, with a results screen: the distance, the run time, and for each station when you arrived and how far from the mark you stopped. Nothing is scored.

The switch in the instruments shows who drives: Manual, Semi or Auto. Click a mode, or press `T` for the next one. Moving the handle between stations goes to Manual, and the train stays in Manual until you choose again; one click on Semi gives it back. In manual you drive with no help and also work the doors: stop within 3 ft (0.91 m) of the mark, BART's own stopping tolerance, and press `O` to open them. Stop short and you can pull forward; stop past it and the doors stay closed. Automatic (Auto, or `?mode=auto`) does everything, doors and departures included; `?mode=manual` starts in manual.

Automatic train operation (`src/ato.js`) pulls away at full power, holds 2 mph under the cab speed command as BART's train control does, brakes late and firmly at 2.7 mph/s for a lower command and for the programmed stop, and stops on the mark, from any distance: it counts the time the brake takes to build at the jerk limit, so even a creep of a few centimetres ends within 5 cm of the mark. Driving the whole Red Line this way takes a little over an hour, while BART's timetable gives 74 minutes northbound and 77 southbound. From Balboa Park to Embarcadero it runs for about 600 s between stations, 6% quicker than the train in a cab-view film (638.4 s), which brakes into stations at about 2 mph/s (`scripts/drive-auto.mjs`, then `scripts/compare-speeds.py`).

The train's performance is one block, `PERFORMANCE` in `src/config.js`, with a source next to each figure: 3.2 mph/s from a standstill held to 31 mph (Wikipedia's "Bay Area Rapid Transit rolling stock" and Sandia's 2000 report on BART's train control give 3.0; the departures in BART's Cab Cam videos fit 3.2), then constant power falling to 0.78 mph/s at 80 mph (Wikipedia), 3.0 mph/s full service braking (Wikipedia, Sandia, the CPUC and BART, all of the older cars: BART sets the new cars stopping distances instead), 3.3 mph/s emergency braking, and a 5 mph/s per second jerk limit, fitted to the departures in BART's 2025 Cab Cam videos (the 1980 US transit core car specification asks for 2.5). From a standstill at full power the train reaches 30 mph in 9.9 s and 50 mph in 18.2 s, and full service braking stops it from 50 mph in 17.1 s.

Speed limits are off by default (Settings, or `?limits=1` for one visit). They come from `assets/sf/speed_profile.json`, the speeds a real train holds in a cab-view film, where the film covers the line; between two of its plateaus the higher limit applies. Elsewhere, or when the file is missing, the limits in `centerline.json` apply. Each limit becomes the cab speed command, the next BART speed code up (80, 70, 50, 36, 27, 18, 6 or 0 mph). With limits on, or in semi-automatic and automatic operation, the HUD shows the command beside the speed and marks it on the speed scale.

Hold a speed more than 3 mph over the command for 3 seconds and the train applies a penalty brake. It releases once you are under the limit with the handle at coast or brake. The HUD also shows the next lower limit ahead, and turns amber when it is time to brake for it.

The end of the track is protected in every mode, with limits on or off. Before a reversal (SFO, where the line folds back on itself) the track ends at the platform's far end; past it, or on a line with no reversal, at the end of the line (`track.endAhead`). Near the end the cab speed command becomes a braking curve: the speed from which a stop at 2.7 mph/s, with the brake building at the jerk limit, ends on the stop mark 10 m short of the end (`stoppingSpeed` in `src/ato.js`). The HUD and the cab screens show it as the command. From the point where a normal stop just reaches the mark, the train makes that stop by itself, whatever the handle asks for: there is no penalty brake here. From 80 mph that begins about 550 m out. A driver can still brake harder and pull forward afterwards.

At SFO the operator changes ends. Every train there boards at one island, on its left going in and on its right once it has turned round, so the doors open on that side only (`platformSideAt` in `src/doors.js`). Once the doors are open (or straight away after an overshoot, when they stay shut) the view takes 4 s to get to the other cab, with "Changing ends at SFO Airport" in a small caption near the bottom (`src/views/changeEnds.js`). From the cab it goes out through the cab door's window, down the platform beside the stopped train and in through the window of the new cab's door. The other views stay where they are: Outside goes on watching the same end of the train, and a passenger keeps the seat. The train turns round halfway through, while the view is between the two cabs, and the next stop is then the one beyond SFO. Any key skips to the new cab. The doors can't be closed until the change is over. The timetable's turnaround dwell still runs, and in semi-automatic or manual you can close the doors as soon as you're in the new cab.

## Views

Four views, and the View picker at the top right names the one on show. `V` goes on to the next one in the order Cab, Outside, Passenger, Trackside, and `Shift+V` goes back one. `E` goes to the next spot in the view on show. `C` puts a view back to how it started, and each view keeps its angle and zoom for the whole trip. In every view a drag looks around and scrolling or pinching zooms. On a touch screen two taps on the picture do what `E` does.

| View | What it is | `E` |
| --- | --- | --- |
| Cab | The operator's eye | Looks straight ahead |
| Outside | An orbit round the train, from beside a car to 700 m over the city. A right drag pans | The other end of the train, or from high up north at the top of the picture |
| Passenger | A seat in the first car | The next seat, or standing in the aisle |
| Trackside | On the platform past where the train stops, or beside the line. A long lens, up to six times, brings a far train close and eases out as it comes. The view moves on to the next place once the last car has gone by | The next place |

Zooming out from Outside is one path. Up to 300 m the angle holds. Farther off the camera tilts over until it looks down on the whole train and the city, and zooming in brings it back the same way. A tilt by hand from up there holds. From 300 m outward a "Front of train" tag shows where the train is. Every zoom slows down before the end of its range.

Where the camera stands or sits, the picture stays under the pointer in a drag. In the open Outside goes round the train, once for a drag as long as the window is high, and from high up the map goes round with the pointer. The view glides a little when the drag ends, unless the system asks for reduced motion (`src/views/hand.js`). While the player has hold of the view, and for two seconds after, it never goes dark or to another place by itself.

In the open air nothing moves the Outside camera: bridges, signs, trees and buildings pass by, and it only stays a metre over the ground.

That holds as long as any car is under the open sky. While the train goes into a tunnel or comes out of one, the camera stays at the mouth. Through a short tunnel or an underpass, up to 260 m, it rides along inside, 15 m past the end of the train it watches, and is outside again as soon as that end is. From 60 m off it goes on over a short tunnel. On the way out Outside changes once the front is 30 m past the mouth, when the train is in its picture. Underground the train leaves no room to go round it, so the camera stands still and a drag looks round from there, all the way round. In a tunnel it stands over the track past one end of the train, 15 m at first and between 5 and 60 m with a scroll (`src/views/underground.js`). At an underground stop it stands on the platform, and a scroll takes it back along the train. `E` goes to the other end. It keeps about a metre clear of the walls, columns, stairs and ceiling. The picture goes dark for a moment when the last car is in or the first one is out, and in the open air the player's own angle and distance are as they left them. `node scripts/camera-room.mjs` measures the room along the whole Red Line both ways and prints the ten tightest places. `node scripts/open-sky.mjs` measures in the models where the sky is open over or beside the track.

Until the player turns or zooms it, Outside picks its own angle. It is behind the lead car, above and to the left. At the open-air stops where a canopy hides the train from there, it comes down onto the platform.

Each trip opens with one unbroken camera move (`src/views/opening.js`). It starts on the line about 12 m ahead of the train at eye height, looking back at the front of the lead car, and pushes in along one gentle curve. Over its 4.25 s the view turns half round toward the platform, at no more than about 81°/s, and the camera backs in through the operator's windshield to rest exactly where the cab view has it. There is no cut and no fade, and the camera's speed and its turn rate each rise and fall once. `node scripts/opening-room.mjs` measures how far ahead each station has room to start and writes it to `src/views/openingRoom.js`: the camera needs room all along its path and a clear view of the train's front, and under a roof every part of its first picture must show a model. Every Red Line station has room both ways: the move starts 12 m ahead, or 10 m northbound at SFO. Behind the black, before the move plays, the game poses the view along its way and compiles and uploads everything each pose shows. It lifts the black once two frames in a row take under 20 ms, and holds the later downloads (sounds, other trains, the sky, the scenery further along and the far world) until the move ends. The HUD waits until the move ends. The train answers to every control from the first frame, and a key, a click or the wheel plays the rest of the move within 0.6 s. Settings > Look > Opening camera move turns it off. It plays on every start of a ride: after Drive, on Restart, and on reloading a restarted ride, whose address carries `opening=1`. Other URLs that skip the title never show it.

The daylight, fog and sky follow the camera, not the front of the train. A change of view goes through a third of a second of dark. Where the camera can glide it does, as with `C` in the open air, unless the system asks for reduced motion.

`src/views/placesTable.js` holds what the views need to know about places: the stops with a canopy in the way, and where to stand on each platform and beside the track. `scripts/camera-places.mjs` measures it in the models. Run it again after a station, a wall or a bridge has changed.

`src/views/tunnelPlaces.js` has the tunnel places Trackside takes when its next spot is round a bend and would show an empty tunnel for more than about two seconds. `node scripts/tunnel-places.mjs` measures them, without a browser, and `node scripts/tunnel-places.mjs waits` says how often the train is still out of sight. Run it again after a tunnel or `placesTable.js` has changed.

`node scripts/train-in-sight.mjs` rides Outside and Trackside along the whole Red Line without a browser and lists every place where a wall, a bank, a bridge or the distance hides the train, or leaves close to the camera fill most of the picture, in about 40 seconds. `test/trainInSight.test.js` keeps those short. A train behind leaves, wire fences or glass counts as seen.

`src/views/pathTable.js` has the way Outside's camera takes beside the track, so that it sees the train and goes through no deck, pier, wall or tree, also while it glides from one angle to the next, and `src/views/nearPlaces.js` has more places for Trackside where the next one is too far off or has something in front of it. `node scripts/outside-path.mjs` and `node scripts/near-places.mjs` write them, in about one and a half and two minutes. Run them again after ground, trees, walls, bridges, stations or tunnels have changed.

`node scripts/view-screens.mjs 5185` takes the views through the Glen Park and Balboa Park portals and into Glen Park station, and writes the frames and the frame time of each view to `data/sim_screens/view_fixes/`.

## Screens and settings

The page opens on the main menu: Play, Map, Settings, Controls and Credits, with the last trip on offer once there has been one. Play opens the trip screen (line, start station, direction, time of day) with the Drive button.

The menu comes first, and it answers before three.js has been asked for (`src/main.js`). The game's code comes in behind it, and nothing of the 3D world is fetched until Drive is pressed; `test/menuFirst.test.js` checks both. After Drive the loading screen waits for what the cab can see and no more (`src/tripStart.js`). A trip that starts deep in a tunnel gets its sky, hills, houses and road cars after it is under way; the hills and houses wait until open air is within 3 km. `node scripts/load-order.mjs <built folder>` measures it on an emulated 20 Mbit/s line and lists any file fetched twice.

Behind the menu is a still picture of the game, the first frame of the reel. The reel (`src/ui/reel.js`) is the first file the page fetches, and the game's own files wait up to 3 s for it; it starts to move once the browser can play it through. It stops while the tab is hidden, and people who prefer reduced motion or save data keep the still. `scripts/reel.mjs` films it with the page's clock turned by hand, one step per frame, so it is smooth on a busy computer. While it films, the page sees further than in play (`scripts/reel-further.mjs`), every shot waits with the clock held until nothing more is loading, and a shot in which anything still appears or changes is refused.

On a phone or tablet the page shows a short note asking for a computer and downloads nothing else. A few inline lines at the top of `index.html` decide, and `scripts/computer-only.mjs`, a Vite plugin, keeps every file name out of the page's markup, because browsers start fetching files named there before any script runs. A laptop with a touch screen still gets the game. To try the touch controls on a phone anyway, as `scripts/touch-screens.mjs` does, run `localStorage.setItem('bartsim.phone', 'play')` on the page and reload.

A first visit starts with one question, how good the picture should be (`src/ui/qualityScreen.js`). It offers Light, Balanced and High; Best is only in Settings. The four are one table in `src/qualityLevels.js`: the pixels, the sun's shadows, the darkening in corners, the glow, the reflections, the size and sharpness of the pictures, and how much scenery, traffic and how many people are drawn. `src/recommendQuality.js` picks one from the graphics chip's name, the screen, the memory and the processor, and that one is marked and already selected. The answer is kept with the settings, so the question comes once. Anyone with saved settings from before keeps them and is not asked. A chosen level stays as it is. Only Auto, in Settings > Performance, changes the picture by itself to keep the frame rate up.

`src/ui/menus.js` runs the screens: the main menu, Play, loading, the pause menu, Settings, Controls, Credits and results. The loading screen has one bar for everything that loads (weighted by bytes), what is loading now, and a fact about BART or the line. Screens fade into each other, and the page, the cab view after loading, and quitting fade through black (`src/ui/transitions.js`). The motion is slow to settle on purpose, so the menus feel heavy, and the buttons click with a recorded switch (`src/ui/uiSound.js`); `DESIGN.md` has the timings. Settings are kept in the browser's localStorage under `bartsim.settings` (`src/ui/settings.js`). They cover volume and mute, who drives, speed limits and units, how the lever moves, the time of day, trains on the other track and people on the platforms, the picture (quality, frame rate, sharpness, how far ahead things are drawn, glow, darker corners, smoother dark gradients and the film's colours), the field of view, how much the cab shakes (0 to 150%), the opening camera move, what shows on screen and how large, interface animation, and the touch controls.

## The ride

The cab view rides with the train so it feels heavy (`src/ride.js`, applied in `src/cameras.js`, numbers and sources in `RIDE` in `src/config.js`). Every motion is a damped spring at the car body's own frequency of about 1 Hz, so it lags, swings a little past and settles. On curves the car body leans outward by the part of the sideways acceleration the track's superelevation does not take up; the curvature is measured from the centerline and the superelevation follows the transit design rules BART was built to (4 in at most in tunnels), with the lean held at the line's 4 1/2 in design limit of unbalance. The operator's head rocks back as the train pulls away and forward as it brakes, more than the real car body pitches, which is too little to see. Each wheelset of the lead car jolts the cab as it runs over one of the two switches mapped from the film (s 5058.5 and 10067.9); `wheelsOver()` decides when, so the sound can click at the same moments. Rail joints do not jolt: the line is welded and no map of joints was found. `node scripts/ride-check.mjs` drives through the curve before 24th St, brakes to a stand and pulls away over the switch, and logs what the view does to `data/sim_screens/ride/`.

## The HUD

The HUD (`src/hud.js`, laid out in `src/hud.css`) sits at the top left, the top right and the bottom left of the view. The middle and the bottom right stay clear, so the cab's own displays are in view. Its design, and why, is in `DESIGN.md`. Point at any part of it for an explanation, or press `?` to name them all (`src/ui/hudHelp.js`).

- Top left, the next stop: its name, then on one row how far and how long. That row opens the timetable, with the time of day (`src/ui/timetable.js`).
- Under the sign, the action line (`src/ui/coach.js`): what to do next, and in small type what has just happened.
- Top right, the View picker and the BART map, Menu and Help buttons. They stay when the rest is hidden. Under them is the line map (`src/ui/minimap.js`, laid out by `src/ui/lineDiagram.js`; `src/ui/mapWindow.js` picks the stretch that fits with every name whole), after the route-map graphic in the corner of a cab-view film: the lines as parallel bands, the station names beside them, and the map scrolling as the train moves. Passed stations turn white, the next stop is bold, and trains on the other track show as small grey marks.
- Bottom left, one column. At the top the doors panel (`src/ui/driverControls.js`): the door state, Open and Close, and the time left at the platform. The button that is the next step is lit in BART blue. Under it the speed, the speed limit and the next lower one or the reason for a long slow stretch (`src/ui/slowPlaces.js`), power and brake with the lever, and who drives. The stop gauge joins them for the last 150 m to the mark.

Settings > HUD, or `H`, steps through Full, Off (the buttons only) and None, which leaves nothing on screen. A note the player must act on, such as Try again when some of the line did not load, shows at every level. In Off and None a note says for a few seconds what the next `H` does, and `Esc` still opens the menu. Settings can also show a detailed track-ahead view near stations (`src/ui/trackAhead.js`), which is off at the start.

The very first drive has hints in the action line's place (`src/ui/firstDrive.js`). At the platform there are three, a row each: drag to look around, `V` to change the view and `X` when ready to go. In Manual, Power to leave comes next, and in Manual and Semi, Open the doors at the first stop. Under way the line also points out the horn and the menu. When the player uses one, its key cap presses in and turns green, then it slides off to the side while the others glide into place (`src/ui/hintExit.js`). Driving on without Power skips it after 7 seconds. They never come back (`seenIntro` in the settings).

## Tuning

Every number is in `src/config.js` with its source: train performance, the car model and its operator eye point (`CAR.eye`, which `CAB` follows), stop tolerance, dwell, model display windows, fog, lights and exposure. Vite reloads the page when you save.

## Models

`assets/sf/models.json` lists the models to load, track first. Three of its entries, shortened:

```json
{ "models": [
  { "url": "sf/track_red_s-15648.glb", "kind": "track", "s0": -15648, "s1": -15000, "route": "red" },
  { "url": "sf/tunnels/tunnel_millbrae_s-18500_s-17000.glb", "kind": "tunnel", "s0": -18500, "s1": -17000, "route": "red" },
  { "url": "sf/stations/montgomery.glb", "kind": "station", "name": "Montgomery St", "s0": 9542, "s1": 9788 }
] }
```

`url` is relative to `assets/`, and a model with a `route` is loaded on that line only. The models are in the track's frame and are added as they are. A file with `s0` and `s1` is fetched once the train is within 1.5 km; one without is fetched at the start. Inside a file, every object whose glTF extras give `s0` and `s1` (`tunnel_s09250_s09500`, `station_montgomery_s09550_s09650`) is shown only from 600 m ahead of the train to 300 m behind it. Open-air scenery reaches farther, 1.5 km ahead and 900 m behind (`MODELS.sceneryM`). Without `models.json` the sim loads `assets/sf/track.glb` alone, the first track built, from Balboa Park to Embarcadero. `MODELS.emissiveScale` scales the baked light of each kind of model.

The train is `assets/train/fotf_d_car.glb`. In the cab view only its `cab_interior` is shown, placed so the operator eye of the car is the camera, with the car's heading along the track at the front of the train. The outside view shows the whole car, six cars without a cab (E cars) behind it (`assets/train/fotf_e_car.glb`), each placed along the curve, and a last D car turned round. The two console screens in the cab, the meshes `cab_display_main` and `cab_display_side`, show the live speed, the limit when limits are on, the handle position, the next station and the distance to its mark (`src/cabDisplays.js` draws them on a canvas used as their texture). Every car has a passenger interior, the node `saloon`, drawn only near the camera (within 60 m on Light and Balanced, 300 m on High and 450 m on Best, `SALOON_SHOW_M` in `src/doors.js`), and its door leaves open and close on the platform side while a train stands at a station, the trains on the other track too (`src/doors.js` plays the cars' door animations). Seen from a seat, the car's windows faintly mirror the lit car, as real glass does, which shows most in a tunnel (`src/saloonGlass.js`). Passengers sit in the cars' own seats (`src/riders.js`, with `src/riderChoice.js` to say which seats are taken). They are the platform's people once more, made into still seated figures by `blender/build_riders.py`, and at most 400 are drawn at once.

## Daylight and traffic

Each direction has its own sky, because BART's two Cab Cam films were shot on different days: clear going north, broken cloud going south. `DAYLIGHT.skies` in `src/config.js` names the two photos and how each is tinted. `src/environment.js` takes the sun out of the photo's light and puts it back as a directional sun that casts shadows.

The trains light what is round them (`src/trainLights.js`): the headlights of the nearest fronts light the rails and the tunnel, and one dim lamp lights the nearest end, red at a tail and amber over a front door. A headlight stays inside its own tunnel until the front is close to the mouth: `src/tubeWallsData.js` lists the walls beside both tracks, and `node scripts/tube-walls.mjs` measures them again after a tunnel or the end of a station has changed. Headlights dim to a fiftieth in daylight, and in the dark a train's lamps glare with a halo, as on photos of trains at night (`LOOK` in `src/config.js`).

The time of day chosen for a trip moves the sun (`src/dayTime.js`). It stands where NOAA's formula puts it on 6 March, and at 15:00 exactly where the afternoon light has always been. Once it is lower than 26 degrees, `src/skyMix.js` mixes two of five more sky photos and lays the night sky over them. After sunset the lamps come on: street lamps near the train and points of light as far as the hills (`src/streetLamps.js`, `src/farLights.js`), pools of light on the ground (`src/lampLight.js`), and lit windows (`src/litWindows.js`). `pipeline/night_lamps.py` and `pipeline/far_lights.py` say where the lamps stand; run both again after the ground or the track changes. The posts stand by day as well, so `lamps.bin` and the post's model are fetched the first time the train is in the open; a trip by day fetches none of the other files. In the stations open to the sky (Balboa Park, Glen Park, San Bruno, South San Francisco and SFO) only the lamps' share of the baked light stays after dark, a share assumed until the two are baked apart (`followTheDay` in `src/models.js`). In the open after dark the operator puts out the cab's lamp to see out (`src/cabLight.js`), and the cars on the roads have their lamps lit (`src/vehicleMaterial.js`).

The ground's colour comes from aerial photos at about a metre a pixel. `src/groundDetail.js` adds fine noise to it near the train and darkens it far off, where the trees and shade are too small to draw. It does so only where the camera looks along the ground at a flat angle, because from high up there is little shade in the way.

`src/traffic.js` draws the cars on the freeways and in the streets beside the line. `pipeline/road_traffic.py` writes where they go (`assets/sf/road_traffic.json`), and needs another run whenever the ground, the streets or the freeway files change. `blender/build_road_vehicles.py` makes the vehicles, 16 kinds in three grades of detail, from the sizes in `blender/road_vehicle_shapes.py`, and the traffic lights and stop signs. `src/trafficFlow.js` drives the cars in ten steps a second on the run's clock: each keeps its distance to the one ahead, waits at red lights and takes turns at stop signs. `src/trafficSignals.js` says which light is on at what second, and `src/streetSignals.js` draws the poles. Where a road just stops, no car comes or goes while the camera sees the place within 400 m. Add `?traffic=0` to leave them out.

Past the detailed scenery comes the far world: ground, roads, houses and trees out to 5 km from the track (`blender/build_far_world.py`; [how-it-works.md](../docs/how-it-works.md#from-raw-data-to-the-screen) says how it and the far city are built). Its files go by their own reaches, `FAR_WORLD_M` in `src/config.js`, and not by the model windows under Models.

## Optimized models

Next to most models sits a smaller copy with `.web` in its name: `assets/sf/above_ground.glb` has `assets/sf/above_ground.web.glb`. The sim loads the copy, so the models download in about half the time. When this was measured, over a 50 Mbit/s home connection, the start of a run went from 108 MB in 18 s to 50 MB in 8.5 s. The game has grown since. The plain files stay what the Blender scripts export, and what everything else reads.

A copy has the same objects, names, extras and textures as its model, and draws the same picture. Its geometry is compressed with [meshoptimizer](https://meshoptimizer.org/) after its numbers are rounded to a fine grid: positions to under 4 mm on a 250 m piece of track and under 1 mm in a station, surface directions to 8 bits. Texture coordinates that run past the picture's edge, as a tiling texture's do, and the places, turns and sizes of copied trees and poles go on grids of their own, 1/8192 of the picture's width and about a millimetre (`scripts/meshoptFloats.mjs`). Texture images are packed smaller (`scripts/webPictures.mjs`): a PNG as WebP without any loss, a JPEG as AVIF at the lowest quality where its small patches keep their colour to within one step of 255. An image used by two or more models is stored once in `assets/textures/` with the copies pointing at it, so the browser downloads and uploads it once (`src/textures.js`). The train's and the people's models keep all their vertex data, their pictures and their floats as they are: the cab screens are drawn through texture coordinates no material in the file reads, and the people are skinned and coloured per vertex. In screenshots of the same views taken with the plain files and with the copies, under 0.5% of pixels differ, all at the edges of rails, ties and leaves, where an edge moves by less than a pixel.

Rebuild the copies after exporting a model:

```
cd sim
npm run optimize            # only models that changed since their copy, a few seconds
npm run optimize -- --force # all of them
```

`scripts/optimize-models.mjs` reads `assets/sf/models.json` and `assets/train/*.glb`, writes each copy, and lists the copies in `assets/optimized.json` with the byte size and date of the file each was made from. Before loading a copy, the sim asks the server for the size and the date of the plain file. If the model has been exported again since its copy was made, they differ, so the sim loads the plain file and warns in the console. A new export always shows up, even before anyone rebuilds the copies. `?web=0` loads the plain files, for comparing.

Two more things keep the sim smooth on an ordinary laptop. A station takes about 200 MB of graphics memory for its textures, so a file with `s0` and `s1` is freed once the train is `MODELS.unloadBehindM` (500 m) past its end. And once a model has loaded, `prepare()` in `src/scene.js` compiles its shaders, uploads its textures and draws each of its meshes once out of sight, a little each frame, while the model is still far ahead. Without that, all of it landed in a single frame of 255 to 290 ms the moment Montgomery St came into view, just as the driver brakes for the stop. With it, that frame takes about 5 ms, and the work happens 1.4 km out instead, in steps of 30 to 230 ms.

`node scripts/perf.mjs` measures all of this (see Checks).

## Colour grade

The picture is graded teal and orange, after a cab-view film. The models keep their textures at true colour, and the sim applies the film's grade to the whole finished frame, so every tunnel and station gets it in the same way.

The grade was measured, not chosen by eye. `pipeline/film_grade.py` takes two film frames per San Francisco station and twelve openly licensed Commons photos of the same platforms. It picks out the same kinds of surface in both (dark trackway, grey concrete, white wall panels, light fixtures, the yellow edge strip, the warm floors) and fits how the film's colours differ from the photos': a smooth rising curve per colour channel for brightness and tint, plus a small colour mixing step for saturation. The result is a lookup table, `assets/grade/film.cube`, with the measured numbers in `assets/grade/film_grade.json`. `src/grade.js` runs it as a post-processing pass after tone mapping. Turn it off with `L` or `?grade=0`. The photos are credited in the credits panel.

## Sound

Most sounds are real recordings of BART trains, or platform lines rendered by the Lucent text-to-speech engine that BART's platform voices run on. There are two exceptions, because the ride recordings carry passenger talk, room noise and codec artifacts: the traction motor tones are resynthesised from measurements of the real recordings, and the wheel, rail, brake, door, passing-train and platform crowd noise is generated with ElevenLabs and kept only where it measures like the real recordings. The clips live in `assets/audio/` with a `manifest.json` that says what each one is for, who made it and under which licence, and whether it was generated.

The sound is three groups mixed together, the way a camera on the front of a train hears it:

- The train. The traction sound follows the train's speed and what it is doing (`src/audio/traction.js`). Its tones were measured in real Fleet of the Future rides: from about 1 mph to 22 mph the inverters hold a steady 1072 Hz tone (with its harmonic at 2144 Hz), above 22 mph that tone sweeps from about 1050 Hz up to 1300 Hz, at steady speed above 37 mph there is a tone at 1254 Hz, and the motors add lines that rise with speed (24.5 Hz per mph inside the car to 51 mph; above that, to 71 mph, the 6.2 Hz per mph line the film hears through the Transbay Tube). Braking runs the same way down, and the 1072 Hz tone stops at about 4 mph, where the friction brakes take over. Coasting has no inverter tones. The speeds come from the film: lining its frames up with its soundtrack shows the tone starting and stopping at those speeds, which then pins the speed of every departure and arrival in the ride recordings. The sim plays each measured tone as a clean sine at its measured frequency and level for the current speed. Under them are the wheels on rail (clips at 15, 35, 45 and 50 mph, tunnel and open air, levelled by speed as the real rides are), the motors' rumble while powering or braking, the car body's low drone (built from plain tones, heard only between 100 and 250 Hz in tunnels, about 10 dB under the wheels' roar, close to the film's balance. It rises with speed and is silent at a stand and in the open air), the friction brakes in the last seconds of a stop, the brake air after it, and squeal on curves tighter than 600 m (the tightest on this stretch is about 140 m, before 24th St). Several clips of each sound take turns with crossfades, from random points, and their level and pitch wander slowly, so short loops do not repeat audibly (`src/audio/layers.js`). The real recordings of the ride were made inside a car, which dulls the sound (most of their energy is below 125 Hz), while the sim shows the view from the front of the train; so all the train's sounds pass through a fixed balance measured against the film's cab-view recording (`AUDIO.cabViewEq`: less rumble below 120 Hz, more of the 400 to 800 Hz wheel roar and of the top end above 2.5 kHz). The reverb changes with the space: ring-lined bore, box tunnel, station, open cut or open air (`assets/sf/sections.json`).
- Trains on the other track. Every sound of such a train is as loud as its nearest part is near, worked out each frame. Its wheels swell as it comes and fall away behind it (`src/audio/rollingBy.js`), from the same wheel clips as the player's own train. On top of them comes the rush of its cars going by (`src/audio/passing.js`): the loud part of a generated recording, checked against two real ones of a Fleet of the Future train passing. It runs round for as long as the cars are beside you, louder the faster the two trains pass, and is silent beside a train that stands. Where the other track shares the space (box tunnels, stations, open cut and open air, from `other_track` in `sections.json`) the train is heard directly from its side; through the wall between two bores it is about 9 dB quieter and dull.
- The cab: the train's own announcements, the door chime and the doors. The announcements are BART's own stored files, joined the way the train joins them.
- The platform: the platform voices (George on platform 2 for this train, Gracie on platform 1 for the trains on the other track), the crowd and the escalators. A train on the other track that stops at the station the player can hear gets its own sequence there (`src/audio/opposite.js`): Gracie's "now approaching" with its real length and destination from the timetable, a real recording of a Fleet of the Future train braking into Powell St heard on the platform (started so the recorded train stops when this one does), its doors, "now boarding", its chime as the doors close, and, as it moves off, a stand-in for a departing train (the arrival recording played backwards). Such a train is left to these sounds instead of the passing recording, and they too are as loud as the train is near. They sound muffled from inside the tunnel, and come from the platform's side (the left, at every San Francisco station). While the player's doors stand open and the other trains run, the platform also gives the next train on the other track and the next train of another line on the player's own track, up to 20 minutes ahead ("train for SFO Airport in 5 minute", with no plural, as BART's voices say it; `nextTrainCue` in `src/audio/opposite.js`). Each is said only if it ends before "The doors are closing" is due.

The sound is heard from the camera (`src/audio/listener.js`). In the cab or a seat it is heard as it is inside a car, and the platform comes in faint and muffled while the doors are shut. From any other view the train gets quieter and duller with distance, the announcements are lower but clear however far off it is (`announcerLevel` and `platformVoiceLevel`), "The doors are closing" is 3 dB over the other lines with the platform's crowd 3 dB down under it, its doors are faint, and the train takes the balance of one heard beside the track (`AUDIO.outsideEq`, measured against two recordings of a Fleet of the Future train passing in Hayward). In the Transbay Tube the wheels take the tube's own balance (`AUDIO.tubeEq`).

The announcements follow BART's order. After departure: "The next station is ...", then "Arriving at ..." about 24 s before the train stops, as in a 2026 recording of five real arrivals (265 m out, `AUDIO.arrivingBeforeStopM`). The platform voice says "8 car Antioch train now approaching platform 2" earlier, when the train is 500 m from the platform, about 45 s before it stops (`AUDIO.platformApproachM`). When the doors open: "Now boarding at ...", and on the platform "now boarding". At the end of the line "Attention, end of line. All passengers must exit the train." follows "Arriving at ...", and as the doors open "This is the last stop. Please remember to take your belongings when exiting the train." takes the place of "Now boarding at ...". Before departure: "The doors are closing. Please stand clear of the doors", the chime, then the doors shut. A station's recordings are downloaded while the train is two stops away. When a line has no real recording, the sim stays silent rather than make one up. The build lists those lines in `manifest.json` under `lines_without_recordings`.

Each clip is transcribed with whisper.cpp when the folder is built, and refused if it says something it should not. A wheel, brake, door or ambience clip must contain no speech, and an announcement must not name any station but its own. Without that check, a motor loop cut from a ride can hold "The next station is Downtown Berkeley", and the voice then speaks every time the throttle goes up. A recording of another train coming in or leaving with the station's PA over part of it keeps only its longest part without speech, and is checked again.

The code is in `src/audio/`. `cues.js` decides what should sound each frame from the run, `announcements.js` has the wording and joins phrase clips into lines, `engine.js` plays it with the Web Audio API, `traction.js` plays the measured motor tones, `passing.js` and `rollingBy.js` the trains going by, `opposite.js` the station sounds of trains on the other track, `horn.js` the horn, `listener.js` works out how near and how muffled each thing is, `platforms.js` says which voice speaks on which platform, `layers.js` has the loops and reverbs, `route.js` gives the space and curve radius at any point, and `sound.js` connects it all to the sim (the volume and mute in the settings reach it through `syncSound` in `src/ui/menus.js`). Browsers only allow sound after a click or key press, so it starts then. Levels and cue timings are in `AUDIO` in `src/config.js`.

## Checks

```
npm run test:models                       # the tests in test-models/, which read the built models and need the whole of assets/ and data/
npm test                                  # all the tests in test/: driving, stops, doors, sound, maps, menus, the check scripts and the names used in every file
npm run drive                             # drives a run in Chromium, saves screenshots
node scripts/drive-auto.mjs               # Balboa Park to Richmond under automatic operation, logs speed by arclength
node scripts/drive-semi.mjs               # the whole run semi-automatic, driven only by the door keys
python3 scripts/compare-speeds.py         # that log against the film's speed: legs, error, plot
node scripts/screens.mjs                  # cab and outside views on the models, credits, frame rate
node scripts/train-screens.mjs            # the train standing at Montgomery St with its doors open, inside and out; outside view frame time
node scripts/load-order.mjs ../data/site   # bytes and seconds to a menu that answers and to driving, at 20 Mbit/s; files fetched twice
node scripts/reel.mjs check [shot ...]    # the same drive and checks as film, two frames a second, nothing kept (SIM_URL: a development server)
node scripts/line-smoke.mjs red north     # drives the whole line fast and stops at the first error; also: red south
node scripts/red-line-check.mjs           # the whole Red Line: stops, doors, sounds and missing files, about 50 minutes
node scripts/build-site.mjs               # builds the public site into data/site; puts nothing online (SITE=https://example.com/ for another address)
node scripts/file-host.mjs                # the heavy files of data/site for a second host, into data/site_files; puts nothing online
node scripts/perf.mjs                     # load time, frame time, GPU memory, station hitch, plain against optimized screenshots
node scripts/clearance.mjs                # sweeps trains through every station on both tracks; lists any station part within 5 cm of a car
npm run optimize -- --check               # self-check of the optimizer's bookkeeping
node scripts/ui-screens.mjs               # every screen, the HUD at stations and in tunnels, the map, on desktop and a phone
node scripts/touch-screens.mjs            # an emulated phone drives from Glen Park to 24th St Mission by touch alone; tablet and desktop checks
node scripts/transition-frames.mjs after   # frames through every screen change, into data/sim_screens/ui_v2/transitions_after/
node scripts/flow-check.mjs                # main menu to driving to pause and back as a player: fresh, cached, Slow 4G, a 404, a broken start, results
node scripts/announcement-log.mjs         # drives Downtown Berkeley to Richmond, checks every announcement against BART's order
node scripts/audio-capture.mjs            # grade screenshots, and recordings of the sound in five situations
python3 scripts/spectrograms.py           # spectrograms of those recordings, to check each layer without listening
node scripts/traction-capture.mjs         # recordings of an automatic leg and a manual power, coast and brake (any server: SIM_URL=...)
```

The other files in `scripts/` are smaller checks of single views, signs, sounds, layouts and scenery, a few writers such as `station-pictures.mjs` and `stationProbeSpots.mjs`, and helpers the commands above share. Each says in its first lines what it does.

The browser scripts look at http://localhost:5181/, which `npx vite --port 5181 --strictPort` starts, and stop when it does not serve the code in this folder. `SIM_URL=http://localhost:5190/` names another server. They refuse port 5173, which is for playing. The sound checks write to `data/sim_screens/audio/`.

The browser checks need the dev server running and `npx playwright install chromium` once. `SCREENS_DIR` moves the drive check's screenshots, `ui-screens.mjs` writes to `data/sim_screens/ui_v2/` and `touch-screens.mjs` to `data/sim_screens/touch/`. Screenshots go to `data/sim_screens/` (`screens.mjs` writes to `data/sim_screens/v2/`).

## Trains on the other track

From San Bruno to Richmond, trains of all five lines run the other way on the other track on BART's weekday timetable (`assets/sf/other_trains_southbound.json` when you drive north, `other_trains_northbound.json` when you drive south, both from `pipeline/build_other_trains.py`). They run on the line you would drive the other way (`src/config.js` `OTHER_TRAINS`). A train that does not run the whole way joins or leaves in a tunnel: at the junction under downtown Oakland, north of 19th Street, in the covered box south of Daly City, or between San Bruno and SFO. Between there and Millbrae the other track is empty, because the two tracks share one line of rails there. At Richmond a train stands at its platform before it leaves and after it arrives, and appears and disappears there. Each is as long as in BART's notice of July 2026: Red Line trains have 10 cars at the peaks and 5 otherwise (a train as a rule keeps its length to Millbrae and back: one that leaves Richmond with 10 cars leaves Millbrae with 10 cars 80 minutes later), the Yellow Line 9, and the Green, Blue and Orange Lines 6, while a train seen on BART's live departures keeps the length it had there. Each train keeps the timetable's longer holds, such as the 3 minutes most Orange Line trains toward Berryessa stand at MacArthur. The red signs on each platform list the trains due there, and on the player's own platform that includes the other lines' trains, as BART's boards do, though only the player's train comes (`src/platformTracks.js`). They list no train before the day's first of its line or pattern or after its last, and give each train's length as BART runs it. Run the script again after a change to the stations in either centerline file. Settings has them on or off and the time of day; `?time=17:30` sets the time for one visit. Your train leaves at the departure of a real BART train of its line nearest the chosen time, so it runs as one of BART's trains (`ownDeparture` in `src/otherTrainsSchedule.js`; weekday Red trains leave Millbrae and Richmond at :11, :31 and :51). `node scripts/other-trains-screens.mjs 5187` takes the browser check's screenshots into `data/sim_screens/other_trains/`.

## People on the platforms

Passengers wait on each platform near the train (`src/people.js`). How many comes from BART's own counts: `pipeline/people_ridership.py` turns BART's 2025 hourly origin-destination ridership into the riders entering each of the 24 stations in each hour of an average weekday, split by direction, into `assets/people/ridership.json`. People arrive at that rate and wait 3.2 minutes on average, a figure fitted to the film: at 19:00, the hour the film's evening light points to, the crowds match the film's counts at seven of the eight San Francisco stations within about a quarter (Balboa Park has 6 against the film's 15). Riders for the East Bay wait on the player's side of the island, riders going south on the other side. The time of day in Settings (or `?time=17:30`) picks the hour, so 07:30 and 17:30 are busy and 23:00 nearly empty. The film frames and the table are in `src/peoplePlacement.js`.

They are copies of 16 people in `assets/people/people.glb`, built by `blender/build_people_rocketbox.py` from the Microsoft Rocketbox avatars and their own animations. The first crowd stands behind the yellow strip on both sides of the island, clear of the columns and of the spots where the Outside and Trackside cameras stand (`outsideStands` in `src/views/places.js`), and only where `assets/people/floors.json` has floor. Each person stands, shifts their weight, looks at a phone or takes a call, from a random point in the clip. Where a platform has benches, about a third of the first crowd sits on them, a share that is a guess (`src/peopleSeats.js`). `pipeline/people_floors.py` and `pipeline/people_benches.py` find the floor and the seats in the finished station models and write `floors.json` and `seats.json`, so run both again after a station changes. `floors.json` also says where a platform has a roof: people under open sky within 40 m of the camera cast the sun's shadow, and under a canopy nobody does, because there the light is baked into the station.

The platform keeps moving while the train is near (`src/peopleFlow.js` has the stairs, escalators, queues and routes):

- New riders come down the stairs and escalators at the rate BART counts them entering the station, and wait near the decals that mark where the doors stop (BART Accessibility Guide, 2024). Escalators carry them standing at 90 ft/min, BART's speed for the shorter ones.
- Nobody moves for a door until it opens, as BART asks. Then the riders that train serves line up on both sides of the nearest door. About half the East Bay crowd downtown takes the Yellow Line to Antioch; a train that ends at Daly City takes only riders going no further.
- The people getting off come out first, one per stream every 1.75 s (the Transit Capacity and Quality of Service Manual's figure for doors with no fares to pay, in TCRP Research Results Digest 116; a 1.37 m door takes two streams). How many get off is the station's arrivals per hour over the trains per hour. They walk to a stair or escalator and go up out of sight. Then the queues walk in through the door and out of sight inside the car.
- On about one train in three, somebody comes running down the stairs 6 to 14 s after the doors open. If the doors shut before they reach one, they stop, wait a few seconds and go back to wait for the next train. In semi-automatic and manual operation the player decides.
- Walking and running clips play at the speed the person moves, so feet do not slide, and people turn toward where they are going.

This works the same for the player's train and the trains on the other track. A crowd appears when the train is 350 m from the platform, and a new one is made for the next visit.

To keep it cheap there are at most 80 people at once (a first crowd over 60, or 45 on Balanced and 30 on Light, is thinned on both sides alike, and arrivals stop 12 under the cap so people can still get off; Embarcadero at 17:30 would hold about 170), only for the platforms near the train, and animations update every frame only within 40 m of the camera (15 times a second to 120 m, 5 times further). Standing mid-platform at 17:30, the busiest hour, with the crowd ahead in view, the frame took 4.8 ms with 68 people against 2.7 ms without at Montgomery St (95th percentile 6.7 against 4.4 ms), and 2.6 against 2.2 ms with 66 at Embarcadero, on an M5 at 1440 x 810 without vsync. Settings has them on or off; `?people=0` turns them off for one visit. `node scripts/people-screens.mjs 5190` takes the browser check's screenshots and frame times into `data/sim_screens/people/`.

Riders also sit and stand inside every train, seen through its windows (`src/riders.js`, `src/riderChoice.js`). How many follows BART's own load per car on the Red Line by hour, spread over the legs by the ridership (`pipeline/rider_load.py` writes `assets/people/rider_load.json`), averaged over the legs the trip rides, and each car gets between 0.75 and 1.25 times that (a guess, `CAR_SPREAD`). They fill the seats the car model lists first, then the standing places in `assets/people/standing.json`, which `pipeline/rider_standing.py` lays out from the car's floor plan. They are the platform's people again, still and with fewer triangles (`blender/build_riders.py` writes `assets/people/riders.glb`), and at most 400 are drawn, nearest cars first. They keep their places for the whole trip. The People setting turns them off too, and `?riders=0` turns off only them.

## Files

```
src/config.js    every tunable number, with sources
src/track.js     lookups on the centerline: position, grade, limits, stations
src/train.js     train physics along the line
src/run.js       speed commands and overspeed protection, who drives, station stops and their timing
src/operation.js semi-automatic, manual or automatic operation, the doors and departures
src/doors.js     the cars' door animations and when each car's interior is drawn
src/ato.js       automatic train operation: holds the speed command, programmed station stop
src/cameras.js   the four views: which is on show, and the change from one to another
src/views/       one file for each view, the places they stand (places.js, placesTable.js), the drag (hand.js) and the glides and fades (moves.js)
src/ui/wheelZoom.js  zooming with a mouse wheel, a trackpad or two fingers
src/outsideView.js  the room the outside camera keeps to in tunnels and stations
src/car.js       the train model: cab interior, exterior and the consist on the track
src/consist.js   where each car stands: both trucks on the rails, couplers meeting the next car's
src/otherTrains.js  trains on the other track (copies of the car models), placed each frame
src/otherTrainsSchedule.js  where each of them is: BART's weekday timetable driven by ATO
src/people.js    passengers on the platforms near the train (copies of assets/people/people.glb): arriving, queueing, boarding, stepping off
src/peoplePlacement.js  where they may stand, how many (from the ridership), and where the train doors are
src/peopleFlow.js  the stairs and escalators they use, the door queues and the routes through the doors
src/peopleFloor.js  where on each platform they can walk, and their way across it
src/peopleSeats.js, peopleBones.js  who sits on the benches, and less work for people who stand still
src/riders.js, riderChoice.js  passengers in the trains, as many as BART counts per car: who sits where, and where the rest stand
src/nearRiders.js  the riders within 4 m of the camera, up to six, drawn as full bodies
src/trainSigns.js, carNumbers.js  the words on the train's signs, and each car's fleet number
src/platformSigns.js, platformSignText.js, platformTracks.js  the red LED signs on the platforms, showing the trains due
src/platformScreens.js  the colour screens that three San Francisco stations have in their place
src/cabDisplays.js, cabScreens.js  the two cab console screens, drawn live from the run
src/ride.js, cabLight.js  how the view moves with the train, and how brightly the cab is lit
src/environment.js, groundDetail.js, skySheets.js  the sky, the sun, the ground's fine detail, and the painted sky over San Bruno's open roof
src/builtWear.js  stains, cracks and runs on concrete and asphalt, and the gravel beside the track (not on Light)
src/dayTime.js, skyMix.js  the time of day: where the sun stands, how strong and warm its light is, and the skies mixed for it
src/stationDressing.js, dressingPlaces.js  the small things in the stations, and the wear on their floors and walls (?dressing=0 leaves them out)
src/streetLamps.js, farLights.js, lampLight.js, litWindows.js  the street lamps (their posts by day too), and at night their light on the ground, the lights as far as the hills, and lit windows
src/traffic.js, trafficPlacement.js, vehicleMaterial.js  cars on the roads beside the line, and their paint
src/trafficFlow.js, trafficSignals.js, streetSignals.js  how the cars drive, when the lights change, and their poles
src/models.js    track, tunnel and station models from models.json, shown near the train, freed behind it
src/scene.js     renderer, tone mapping, fog, lights, glTF loading (optimized copies first), preparing models ahead
scripts/optimize-models.mjs  writes the optimized copies (name.web.glb) of every model
src/landmarks.js the well-known buildings seen from the line, far and near
src/cabGlass.js, saloonGlass.js  the cab windows, and the car's windows seen from a seat
src/trainLights.js, tubeWalls.js, tubeWallsData.js, sunShadows.js, placeLight.js, stationProbe.js, stationProbeSpots.js  headlights, the sun's shadows, and the light of the place the train is in
src/cubeSides.js  draws the six sides of the picture that polished floors and windows mirror
src/renderQuality.js  how many pixels are drawn, so slower computers keep up
src/qualityLevels.js, recommendQuality.js  the four graphics levels with everything each one sets, and which to suggest for this computer
src/carBatch.js, splitByPlace.js, treeLevels.js, textures.js, fastRays.js, fastRays.worker.js, nextFrame.js  less work for the graphics card and the processor
src/compressPictures.js, packPictures.worker.js, blockFit.js, astc.js, bc7.js  the big baked-light pictures packed to a quarter of the graphics memory once loaded (ASTC on Apple's chips, BC7 on Windows); off for now, `?pack=1` turns it on
src/ambientOcclusion.js  the darkening in corners and under edges
src/grade.js     the film's colour grade as a lookup table on the finished frame
src/audio/       the sound: cues, announcements, Web Audio engine, route facts
src/hud.js       the HUD: next stop sign, speed, stop gauge, messages, and the parts below
src/hud.css      where the HUD sits on the cab view
src/ui/coach.js  the action line: what to do next
src/ui/firstDrive.js  the hints of a first drive
src/ui/hintExit.js    how a used hint leaves the action line
src/ui/networkMap.js, streetMap.js  the map of all of BART
src/ui/tripPicker.js  the trip screen; playMap.js, playSchematic.js, stationStreets.js  its map, the map's layout and the stations' streets
src/ui/minimap.js, lineDiagram.js, mapWindow.js  the route map, after the graphic in a cab-view film
src/ui/trackAhead.js, mapGeometry.js  the track-ahead view, and the arithmetic it shares with the route map
src/ui/slowPlaces.js   the places with a long low limit, and their names
src/ui/timetable.js    the timetable, the delay and the time of day for the HUD
src/ui/operatorInfo.css  the look of the timetable, the effort bar and the consist
src/ui/driverControls.js  who drives, and the doors panel
DESIGN.md        why the screens look the way they do
src/style.css    loads the styles below in order; the colours, sizes and type are in src/ui/base.css
src/ui/          title, loading, menus, settings, results, keyboard and gamepad, routes, units
src/main.js      the page's first code: the main menu and the trip screen, with no three.js in it
src/game.js      three.js, the run and the loop, and loading the chosen trip
src/assetUrl.js  the path of every file the sim loads, at the site's root or in a folder
src/fileHost.js  models, textures and recordings from a second host first, and from the site when it fails; off while FILE_HOST is empty
src/analytics.js visitor counts with Google Analytics; off while MEASUREMENT_ID is empty
about/, privacy/ the pages about the game, which load none of it; pages.css is their style
scripts/site-address.mjs  where the game is online, in one place
src/tripStart.js what a trip's first view needs, and when the outdoors is fetched
src/ui/qualityScreen.js  the question about graphics quality on a first visit
src/ui/reel.js   the video behind the main menu: fetched last, shown once it can play through
src/ui/notice.js  messages over the page when something could not load
scripts/site-index.mjs  the built site's list of models: their sizes, and the pictures every trip needs
```
