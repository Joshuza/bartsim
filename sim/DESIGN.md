# How the sim's screens look, and why

This note covers everything in the browser that is not the 3D view: the main menu, the Play screen, loading, pause, settings, controls, credits and results, the page phones get, the HUD over the cab, the map, and the touch controls. The CSS custom properties at the top of `src/ui/base.css` are the design system; this note explains the choices behind them.

## What the train simulators do

Train Sim World puts a small cluster in a corner: speed, the line speed, the distance to the next speed change and to the next stop, and lets players switch each item off. SimRail keeps its driving aids in one compact block and leaves the rest of the screen to the cab. Derail Valley has almost no HUD at all: the cab instruments carry the information and the map is an object you hold. Metro Simulator relies on the cab's own screens. Players of all of them ask for the same thing in forums: fewer, smaller panels, numbers they can read at a glance, and a way to hide the whole thing.

What we take from them:

- The cab is the interface. HUD panels sit on the parts of the view that are cab (the pillars and the sun visor), never on the windshield's middle. The console screens are too small to read while driving, so the HUD shows speed and the next stop as well.
- One block per job, always in the same place: the next stop at the top left, the track ahead across the top, the buttons at the top right with the line map under them, and the doors over the instruments at the bottom left.
- Numbers first. Speed and distance are the biggest type on screen, set in tabular figures so they do not jitter as they change.
- Colour shows state: green for go and doors open, amber for braking and caution, red only once something is wrong, BART blue for the player's own train and for what can be pressed. It is not used for decoration.
- `H` steps the HUD through Full, Off (the buttons only) and None, and the menus never leave the player wondering how to get back.

## What the HUD tells the driver, and in what order

Three kinds of source set the order.

- The European cab display (ETCS) gives its main areas to the target distance, the speed, and a planning area that places speed changes and stopping points by distance. Under automatic operation it adds the next stopping point's name and the estimated arrival time ([ERA driver handbook, Full Supervision](https://www.era.europa.eu/assets/driver-manual/content/FS.html) and [control elements](https://www.era.europa.eu/assets/driver-manual/content/CNT.html)).
- The Fleet of the Future's own VATC screen shows the requested acceleration, the actual speed, the operating speed, the command, the limit and the distance to the stop (docs/car-references.md).
- Train simulators show the next stop, the next speed change and the speedometer as separate items. Open Rails has them in its Track Monitor and Train Driving Info windows ([manual](https://open-rails.readthedocs.io/en/1.4/driving.html)). Train Sim World players can switch each one on and off ([forum post](https://steamcommunity.com/app/2967990/discussions/0/4852154959745170941)), and SimRail puts the limit and the signal in one block ([forum post](https://steamcommunity.com/app/1422130/discussions/0/5643629075668549849)).

The HUD's order follows from them:

1. Speed, the largest type on the screen (40 px), with the limit beside it as a plate with dark figures on white. The plate and the speed turn red only while the train is over the limit. Under the plate is the next change of limit and how far off it is ("36 in 900 ft"), in amber once it is time to brake for it. In a long slow stretch with a known reason it says which place that is, how far it goes on and the limit after it ("Oakland Wye, 0.3 mi, then 27"), because a limit that stays at 18 for half a mile looked stuck.
2. The handle's notch, or what the automatic operation is doing, and under it what the train is doing (power, coasting, brake, holding), beside the throttle lever described below.
3. The next stop: the line and where it goes, the station, the distance and the time to it. The time assumes the train keeps to the limits and then brakes at the programmed rate (`secondsToStop` in `src/ui/timetable.js`), and it reads in minutes, then in seconds in the last minute ("3 min", "45 s"), so it never looks like the due time beside it. For the last 150 m, and while the train stands at the mark, the stop gauge joins the instruments and takes over the distance.
4. The doors: their state, which side, and the two buttons near and at a platform.
5. The clock, when the train is due, and whether it is on time.
6. Who drives: Semi, Manual or Auto.

Each figure appears once. The instruments share three lines (caption, value, detail) through a CSS subgrid, so they line up whatever they hold.

## What BART does

BART's signs are white type on near-black panels, set in Frutiger. BART's own facilities standard says so: "Typical signs shall use Frutiger 65 Bold. Maps and Diagrams: Various Frutiger fonts for emphasis and clarity", and it shows Frutiger 55 Roman, 57 Condensed and 67 Bold Condensed beside it ([BART Facilities Standards, Wayfinding and Signage, R3.0, January 2013, section 5.4](https://www.bart.gov/sites/default/files/docs/Criteria%20-%20Architecture%20-%20Wayfinding%20and%20Signage.pdf)). Frutiger is not openly licensed, so the sim stands in for it with Open Sans (SIL Open Font License, by Steve Matteson and the Open Sans Project Authors). It is a humanist sans like Frutiger, with the same open shapes that read at a glance, and the station name signs in the 3D stations use the same file, so the HUD and the signs match. Open Sans is one variable font with a width axis, so the HUD can do what BART's maps do: the menus and text are set at full width, and the instruments, captions and maps at 87.5% width (the family `Open Sans Condensed` in base.css). Fira Sans and before it Hind were used earlier; Hind read as a generic screen font. Its figures are tabular wherever numbers change.

The line colours are BART's own, from the `route_color` field of its GTFS feed: yellow FFFF33, orange FF9933, green 339933, red FF0000, blue 0099CC. A line is always shown in its colour, as a solid band or bullet, the way BART's maps and the Fleet of the Future's exterior destination signs show it.

The Fleet of the Future's interior screens put the system map on the left with a "you are here" marker and the next stop on the right. The HUD keeps both: the next stop is a sign, and the route map, behind the Line map button, shows where the train is.

The HUD is a set of strips at the edges of the window: dark where the words are and faded into the picture past them, with no boxes and no frames. Train Sim World draws its driving screen this way. Every panel sits in a corner, apart from the detailed track ahead at the top centre (below). The top left has the next stop with the action line under it. The top right has the buttons, one even gap apart, with the line map under them. The map has no panel behind it: the bands, the dots and the names carry their own dark edges, so the view shows between them. The bottom left, on the cab's side wall, has one column: speed and limit side by side with the lever beside them and the next limit on one line under them, then who drives on a row of its own. The doors stand over it for the last stretch to a platform, while the train is at one and whenever they are not closed, and go between stations, when they have nothing to say. Each control is as wide as its words and key. The bottom right and the middle of the console stay empty because the cab's own displays are there. The action line is yellow when the player has something to do and dark otherwise.

The throttle is a lever that stands at the handle's notch, power up and brake down from Coast, with a tick for each notch. The bar in its slot is what the train gives: power in green, the electric brake in orange, the friction brake after it in grey. While the train drives itself the lever follows what the train asks for, dimmed. On a touch screen the large lever at the right edge does this job.

Settings > Detailed track ahead adds a larger view near stations. It lays the track out straight, left to right in the direction of travel, with the front of the train near the left edge. Train Sim World's track monitor works this way: it shows the speed changes and signals over the next 2 km ([Dovetail's HUD notes](https://support.dovetailgames.com/hc/en-us/articles/28572764655122)), and a railway track chart draws a line the same way. The view shows everything an operator looks ahead for, in rows on one distance scale:

- the cab speed command as a step line, with a board at each change giving the new command and how far off it is. BART runs on cab signals and has no lineside speed boards, so these boards are the commands the train will receive;
- each platform at its real length, with the yellow edge strip and its name, and the stopping mark with its distance;
- the line, dark in tunnel and light in the open, the train car by car in BART blue, and the trains on the other track in white;
- the height of the rail, with the grade of each quarter of the window;
- round distances from the front of the train.

It picks its own length: between stations it shows four service-braking distances at the present speed, up to 2 km, and it closes in on the stopping mark as the train runs in. The length eases from one zoom to the next instead of jumping. Its − and + buttons pick a length until the next station, and Auto goes back to the length it picks itself.

## The timetable and the operator's information

The next stop sign shows how far the stop is and how long it takes to get there. A click on that row opens BART's timetable for the next stations, with how long this leg has taken and the time of day. The times come from BART's GTFS run times and the dwell at each station (`src/ui/timetable.js`). Nothing on screen judges the player's train against them.

## The route map

The route map follows the graphic in the corner of a cab-view film. In the film the Red, Yellow, Blue and Green lines run as parallel bands up a diagonal at about 60 degrees, with a dark dot for each station on each band and a thin dark edge between the bands. The station names are stacked to the left in plain white type, one row per station, with their right edges lined up against the bands. A white train marker rides on the bands. After Embarcadero the bands turn toward West Oakland at a shallow angle, and the name sits above them. There is no panel behind it, only a soft shadow under the type. The graphic scrolls as the train moves, so the train stays in about the same place and the stations slide past.

The sim's map keeps the parallel bands in BART's GTFS colours, the even station spacing, the names in plain white type beside them, and the scrolling. Its shape follows the line map on the screens inside the Fleet of the Future cars ([BART's picture of them](https://www.bart.gov/sites/default/files/images/basic_page/PassengerInformationScreens.jpg)): straight runs at 45 degrees, upright or level, with small round corners and no small bends, so it is a diagram of the line and not its geography (`src/ui/lineDiagram.js`). The band of the line being driven runs straight through where other lines join. The player's train is a white arrowhead on that band, centred on the cab's place and turned the way the train goes (`src/ui/minimap.js`). Stations are measured from stop to stop, so at a stop the arrowhead is on the station's dot and halfway in miles is halfway on the map. It adds what a driver uses: passed stations turn white, the next stop is bold with the distance to its mark beside it, and the trains on the other track show as small grey dots next to the bands. It fades out at its top and bottom edges so it reads as scrolling on. The film's own mark in the corner of the graphic is not copied.

## The system

- Colour: one near-black panel colour at two opacities (solid for menus, slightly see-through for the HUD), three ink levels for text, a hairline colour, the five line colours, and the three state colours. Defined once on `:root` and used by name everywhere. White type on red uses `--alarm-fill`, a darker red than `--alarm`, because white on `--alarm` is only 3.4:1; every pair of text and background passes 4.5:1 except disabled buttons.
- Type: one family, six main sizes (12, 14, 16, 20, 28 and 40 px) with a few between them on the HUD and the Play map, and 72 px for the game's name. Weights are 400 for text, 600 for labels and buttons, 700 for names and numbers. Small uppercase labels are kept for instrument captions, as on a real panel, and nowhere else.
- Space: a 4 px grid (4, 8, 12, 16, 24, 32, 48).
- Shape: square-cut panels, buttons and fields, as BART's signs and a cab's instruments are. Only the line bullets and station dots are round. No coloured stripe along the edge of a panel, no gradients, glows, blurs or shadows used as decoration (a HUD strip's fade is its edge; the one blur is the paused world behind a menu, which keeps the eye on the menu), no emoji, no pill shapes, and no divider lines between menu entries or settings groups (space separates them). The line's colour appears as a line bullet or on the map's bands.
- Buttons: one primary per screen, in BART blue; the rest are plain dark buttons with a hairline border. Every button is at least 44 px tall, and has a visible focus ring for the keyboard and gamepad.
- Key hints: every HUD button has its key on it as a small square cap, read from the bindings in `src/ui/input.js` where the button calls a driving action. A touch screen hides them. The Controls screen lists them all in groups named for what the player wants to do, under a picture of the keyboard with a word on each key (`src/ui/controlsScreen.js`). A small square on the key has the colour of its group. `?` holds the train and names everything on screen.

## Loading and moving between screens

Open-world and simulator games treat loading as part of the world. Forza Horizon, The Crew and Microsoft Flight Simulator fill the screen with a picture of the place you are going and put one progress indicator and a line of text at the edge. Train Sim World and Euro Truck Simulator 2 show one bar with a tip or a fact about the route underneath. None of them lists every file. Between screens they fade: through black for the big changes (into the world, back to the menu) and quick cross-fades for menus over the game.

The sim does the same. The loading screen keeps the menu's picture full screen and along the bottom, on a soft shade: the start station and the direction, a fact about BART or the line that changes every few seconds, what is loading now, and one bar. The bar is a strip map of the trip like the maps inside BART's cars, with a dot for every station and as many names as fit, and a white pill for the train. The bar weighs every part by its size in bytes, so the percentage is honest, and it never runs backwards. The facts are real and cited in `src/ui/lineFacts.js`.

Every change of screen moves. The page opens on black and fades in. The menu, Play and loading cross-fade over one picture that stays put. When loading is done the screen fades to black, the cab view is drawn behind the black for a few frames, and then it fades in, so the first thing seen is a finished picture of the cab. Menus fade and rise in over the game and fade out when closed, and the veil behind them fades with them. Quitting and restarting fade to black before the page changes. The curtain never lifts before the type has loaded, so text is never seen in a stand-in font that then jumps. With reduced motion turned on in the system settings, everything switches at once.

The picture behind the menu is the sim itself: a reel of 13 shots along the line in about 72 s, from the platform at Downtown Berkeley to West Oakland seen from above, looping without sound (`src/ui/reel.js`, filmed from the list in `scripts/reel-shots.mjs`). Its first frame (`assets/ui/reel_poster.jpg`) shows until the video can play, and stays for people who ask for reduced motion or save data.

In every menu up and down move between controls, left and right change the one selected, Enter or A presses, and Esc or B goes back. A list of choices such as the lines counts as one control. On a screen that is there to be read, with one or two buttons (Controls, Results), up and down scroll it first. The keys, the gamepad and the pointer all move the same selection, so only one thing is ever highlighted. The pointer takes the selection only when it moves; a pointer left lying over the menu does not.

## Motion and sound

The menus are meant to feel heavy and still smooth. Weight in motion comes from the easing more than from the length: a heavy thing starts moving at once and takes its time to come to rest. Menu screens share one motion, so opening and closing look alike and nothing pops into place.

- A screen arrives in 200 ms. It rises 12 px as it fades in, eased evenly at both ends, and the whole screen moves as one.
- A screen leaves with the same motion played backwards. The next screen starts when the old one has 50 ms left, so the two are never seen together and a change takes 350 ms from the press. A change of mind part way turns the motion round from where it is (ui/transitions.js).
- Every shade over the film (the title's, the veil behind menus, and Play's dark land) darkens at once over 200 ms and lightens only once the old screen has all but gone, 150 ms later. So in a change the film only dims and comes back, never brighter than either screen. The film behind the title fades over 600 ms. The black curtain takes 800 ms each way and eases in and out evenly.
- The loading bar glides to each new share instead of jumping.
- Hover and focus changes take 260 ms. A menu entry is dimmed until it is pointed at; then it brightens and a fill sweeps in from the left.
- A button has travel. It goes 2 px down in 120 ms when pressed and comes back up slowly. The primary button also shrinks very slightly.
- HUD panels that come and go (a message, the detailed track ahead, the whole HUD on `H`) fade in and out over 420 ms instead of popping. The HUD's scale is worked out with the stop gauge and the doors panel open, so nothing changes size as a station comes up.
- Settings > Interface animation turns all of this off, as the system's reduced motion setting does.
- Buttons click. Pressing plays a real switch going down and letting go plays it coming back up (a public domain recording, credited in `src/ui/uiSound.js` and the credits). Stepping through a menu with the keys or a gamepad plays the release click softly. The clicks follow the volume and mute settings.
- The main menu and the screens opened from it play calm music, which fades out when a trip starts to load and follows the same settings (`src/ui/menuMusic.js`).
- Nothing heavy runs while a screen is moving. The sim starts building the line only once the loading screen has finished arriving, so that fade never stutters.

## Text on screen

Every label, heading, button and message is either a short label ("Settings", "Doors", "Field of view") or a full sentence that says what it means.

Use railway and game terms (Coast, dwell, Render scale), with no explanation in brackets. Write "12 s of dwell left". Lists ("speed, command and handle") are fine.

## Screens

A first visit opens on one question over the menu's picture: graphics quality. The four levels are four plates of one size, one under another, each with one short line and what it downloads. The suggested one is marked and has the focus, so Enter takes it. Esc takes it too, because there is no earlier screen to go back to. The menu follows, and the question does not come again.

The main menu is the game's name over a full-screen film. At the foot on the left are the two ways to drive, Play and Last trip, as plates of one size, and on the right Settings, Controls and Credits. "Unofficial fan project" stands under the name, and the last line says that BART has no part in it. The selected one is a solid white bar, the same reversed sign BART uses for emphasis, and the keys or gamepad buttons that work are named at the bottom right.

Settings has six groups, Driving, World, Sound, Look, Performance and Privacy, and shows one at a time under a row of tabs. Train Sim World divides its settings the same way, into General, Controls, HUD and Gameplay, Audio and more ([Dovetail Games support](https://support.dovetailgames.com/hc/en-us/articles/35574942592658-How-to-set-up-Train-Sim-World)). The tabs are one choice for the keys, changed with left and right, and LB and RB change them from anywhere on the screen, as in Sea of Thieves, which Microsoft gives as an example of consistent menus ([Xbox Accessibility Guideline 112](https://learn.microsoft.com/en-us/gaming/accessibility/xbox-accessibility-guidelines/112)).

What other games do, and what the menu takes from them:

- Train Sim World puts the route and the kind of drive behind one main menu entry, To The Trains ([Dovetail Games support](https://support.dovetailgames.com/hc/en-us/articles/29235950071314)). Here everything about the trip sits behind Play, so the first screen stays short.
- Forza Horizon 5 plays cinematic videos of the game behind its start screen (its [January 2025 release notes](https://support.forza.net/hc/en-us/articles/37792435504275-FH5-Release-Notes-January-28-2025)). That is the model for the reel.
- Moscow Metro Driver 3D sets up a drive on one screen with one Start button. Play has one Drive button.
- No source was found for SimRail's main menu, so nothing is taken from it.

Play is a diagram of BART like the line map inside the cars, with the bay behind it. The stations stay roughly where they are, but the runs are level, upright or at 45 degrees, and the stations are spaced so each one is easy to hit. `pipeline/build_play_map.py` lays it out into `assets/map/play_schematic.json` and `src/ui/playMap.js` draws it. Lines that share track run side by side as BART runs them until 9 pm in the timetables in effect from 10 August 2026: Red and Orange from Richmond to MacArthur, Red, Orange and Yellow on to 12th St, Red, Yellow, Green and Blue from West Oakland to Daly City, and Red and Yellow south of there, with Yellow ending at SFO. A square with the line's letter stands at each end of a line. The Red Line's names are written as BART's own map writes them ("16th St Mission", "12th St/Oakland City Center"), on the map and in the panel alike.

Only the Red Line runs, so its 24 names are white and larger and the other stations' names are grey. The key at the foot says so. The map is drawn whole when every name has its room and stations stand at least 44 px apart for a finger, or 28 px for a mouse, which picks the nearest station within 26 px; a 1280 x 800 window shows every line. Where it does not fit, a mouse gets the Red Line alone fitted whole with all its names on every step, down to 24 px apart, and the other lines drawn round it without theirs. Where even that does not fit, or on a touch screen, it is drawn at the finger size and moves with a drag, opening on the last trip's start, and a name cut by the edge is hidden. While the direction is asked, such a map draws the whole Red Line smaller instead, with only the start and the two ends named, since the ways are named by their ends; a tap on either end takes that way. The white names and the panel's text pass 4.5:1 against what is behind them (`test/playContrast.test.js`).

The panel stands at the right at one width for each size of window, and along the foot in a narrow or upright window. At its top are Back and the three steps, then a plain heading naming the step, the station's picture with its name and street, and under them what the step asks.

The screen asks three things and shows one at a time:

1. Start station. Pointing at a white name, or stepping along the line with the arrow keys or a gamepad, shows that station: the lines that stop there, the kind of platform, the year it opened (`src/ui/stationFacts.js`, with its sources) and how far each end of the line is. A click takes it. On a touch screen the first tap shows the station, and a second tap or Start here takes it. The last trip is a button that goes straight to step 3. Before any trip has been taken, the trip loaded behind the menu is the Red Line north from Downtown Berkeley, four stops to Richmond, short enough for a first try (`DEFAULT_TRIP` in `src/ui/trip.js`).
2. Direction. A button for each end of the line gives the number of stops after the start and the minutes ("4 stops · 8 min"). Pointing at a station north or south of the start lights the stretch to that end, because the trip goes on past the station clicked. The card keeps the chosen start. Millbrae and Richmond have one way out, so this step is passed over there, going on and going back.
3. Departure time. The trip in three rows, the times, and Drive. A click on the other side of the start still turns the trip round.

Back, Esc and B go one step back, and from the first step to the main menu. The screen is then as it was before that step was answered: back on the first step no station is picked, and back on Direction no way is taken. The arrow keys go on from the old start.

The station a click or Enter would take, whether pointed at, reached with the keys or a gamepad, or picked, has its name on a white plate, the reversed sign that marks the selected entry on the main menu. Held down, the plate turns the grey of a pressed button. On Direction the end of the line a way runs to has the plate too, and so does its button. What leads where is one function, `nextStep` in `src/ui/trip.js`.

Each step opens with its answer in focus, so Enter or a gamepad's A goes all the way through. After a click the focus is not drawn, because one direction would look chosen. The direction step then has its question in focus, so Enter does nothing until the arrow keys reach a direction. The eight times are ticks on a strip with the colours of the day's sky, and a line under them says how many people then wait at the station for a train that way. A time when the line does not run from that station cannot be chosen, and a second line gives the first and last train (`src/ui/tripTimes.js`). The time changes the sun, the sky and the lamps, the crowd, the trains on the other track and which of BART's departures the player's train takes. It is the same setting as in Settings. The chosen direction is filled; nothing is marked by a border on one side.

Drive is the blue button of the other screens at its largest. Under the pointer it turns into the white plate that marks the selected entry on the main menu.

The stations' pictures are frames of the game (`scripts/station-pictures.mjs`), each from a spot chosen by hand, and are fetched only once their station is pointed at. The loading screen lies over the menu's film, which plays on while the trip loads.

A phone or tablet gets a landing page in place of the game. Its first screen is a short silent film of trains coming at the viewer (its still for people who ask for less motion or save data), and under it, on plain ground within reach of a thumb, the name, one line, and two buttons: one opens the share sheet to send the link to a computer, the other copies it. The film ends above the words, so nothing runs behind them. On its side each part fills the screen, with the film at the left and the words at the right, and scrolling comes to rest on one part at a time. It is set in the game's Open Sans, from the same file. Below come the cab, the stations in a row to swipe, both trains, the map, what you need to play, the fan-project line and the credits. Its look is written in the page itself. The pictures load as they come near, about 1.3 MB comes before the first scroll (2 MB on a phone that cannot play HEVC), and nothing of the game is downloaded.

Pause is a column down the left like the main menu's, with the paused world blurred beside it. Settings, controls and credits are the same sign panel at one width, so their Back and their heading stand in one place; the results are the same panel, a little wider. Back is at the top left of the first three, as on Play, with its key on it, and stays there while the rest scrolls. Results give the run in a few figures, then one row per stop, with no score.

The HUD grows and shrinks with the window and the HUD size setting, but never so far that two panels meet: `src/ui/hudFit.js` takes the largest scale at which every panel keeps 6 px clear of the others and inside the window. On a narrow window the scale also stops growing where the action line would reach the line map. `scripts/hud-layout-check.mjs` checks that at desktop sizes from 1280 x 720 to 2560 x 1440 and on a phone. The window's size alone never takes the scale under 0.85 (`wantedHudScale` in `src/ui/settings.js`), so the smallest type stays near 12 px. A window under 500 px tall, or narrow and upright, shows fewer things (`src/ui/hudPhone.css`). Upright, the HUD is one column: the next stop sign and the action line at the top, then the doors and the instruments at the bottom. On a touch screen the right edge belongs to the master controller lever.

The View button at the top right names the view on show, and each click goes to the next one: Cab, Outside, Passenger, Trackside. `V` and a tap do the same. Nothing opens under it, so the line map below never moves and nothing covers it.
