# bartsim

![A Fleet of the Future train in the simulator](docs/bartsim.jpg)

BART Simulator is a free fan-made unofficial train simulator in your browser. Drive across the San Francisco Bay Area's premier rapid transit system, with 20+ stations spanning 30+ miles.

**Play it at [bartsimulator.com](https://bartsimulator.com).** It's free, with no ads and nothing to install.

[Watch the trailer on YouTube](https://www.youtube.com/watch?v=xMUSIDWn6Cc)

## Why I made this

I'm an Astrophysics + CS major at UC Berkeley originally from a Boston suburb, and since I came to the Bay Area for the first time, I've fallen in love with the transit!

Over the past month or so, I've been working on a free 3D BART simulator with the goal of making it as realistic as possible yet efficient enough to run in a web browser. I used publicly available reference pictures + recordings, as well as many of my own, to create a Three.js game where you can drive the new Fleet of the Future as well as the legacy fleet for the nostalgia.

Unfortunately RAM usage is too high for it to work on phones but it runs just fine on my desktop from 2017 so it should run on your computer too. It's 100% noncommercial.

Only the Red Line has been done so far, but I plan on getting the rest of the system finished in the new year.

Also obligatory disclaimer: 3D modeling (done in Blender using Python scripts) and most of the code were done w/Claude Opus 5.5/5.6, and the menu music and a few sound effects were made w/ElevenLabs. And obviously not affiliated with BART in any way hence the parody logo!

## What's in the game

- The Red Line in both directions, on track laid along the real alignment, with the timetable from BART's public schedule data.
- The Fleet of the Future and the legacy fleet, each with its own cab, announcements and sounds.
- Three ways to drive. In Manual you run the handle and the doors, in Semi you close the doors and the train does the rest, and in Auto you just ride.
- Views from the cab, a passenger seat, outside the train and beside the track.
- Time of day and weather. The number of people on each platform follows BART's own ridership counts for that hour.

## What's in this repository

| Folder | What it holds |
|---|---|
| `sim/` | The game itself, in JavaScript with [three.js](https://threejs.org) and Vite |
| `blender/` | Python scripts that build the 3D models in Blender: track, tunnels, stations, trains, scenery |
| `pipeline/` | Python scripts that turn maps, lidar and schedules into what the models and the game need |
| `assets/audio/` | The sounds and announcements |
| `docs/` | How it works, where everything comes from, and research notes |

The finished 3D models aren't here because they're too large for a git repository. The films and photos I used as references aren't here either.

## Run it

Install the LTS version of [Node.js](https://nodejs.org) (22.12 or later). If you just installed it, open a new terminal so it can find Node and npm.

### Windows (download and play)

1. Save [Download and Play BART Simulator.cmd](https://raw.githubusercontent.com/Joshuza/bartsim/main/Download%20and%20Play%20BART%20Simulator.cmd) to **Downloads**. If the link opens as text, right-click the link and choose **Save link as**. Make sure the saved filename ends in `.cmd`.
2. Double-click **Download and Play BART Simulator.cmd** in File Explorer. It downloads the latest ZIP, extracts it into a fresh folder under `%LOCALAPPDATA%\BART Simulator\Builds`, and starts the game.
3. Wait for Vite to print a **Local** URL. The launcher opens it in your default browser. If you prefer another browser, copy the **Local** URL into it. Keep the launcher window open while you play.

You can also start the saved downloader from any PowerShell folder:

```powershell
& "$env:USERPROFILE\Downloads\Download and Play BART Simulator.cmd"
```

To replay the same version, open the game folder printed by the downloader and double-click **Play BART Simulator.cmd** there.

### macOS (download and play)

1. Download and extract the [latest game ZIP](https://github.com/Joshuza/bartsim/archive/refs/heads/main.zip). It includes **Download and Play BART Simulator.command**. You can keep a copy of this file anywhere.
2. Double-click **Download and Play BART Simulator.command** whenever you want a fresh copy. It downloads and extracts the latest build under `~/Library/Application Support/BART Simulator/Builds` and opens the game in your browser.
3. To replay your extracted copy without downloading it again, double-click **Play BART Simulator.command** instead.

From Terminal in the folder where you saved the downloader:

```sh
bash "./Download and Play BART Simulator.command"
```

### Use the ZIP on Windows or Mac

1. [Download the latest ZIP](https://github.com/Joshuza/bartsim/archive/refs/heads/main.zip). On Windows, right-click the ZIP and choose **Extract All**. On Mac, double-click the ZIP to extract it.
2. Open the extracted folder containing `README.md` and the `sim` folder. On Windows, double-click **Play BART Simulator.cmd**. On Mac, double-click **Play BART Simulator.command**.
3. Leave the launcher window open. It installs dependencies when needed, picks an available port, and opens the game. Use the **Local** URL it prints if the browser stays closed.

On Windows, to keep any error visible, open the extracted folder in File Explorer, press **Alt+D**, type `cmd`, and press **Enter**. Run this in the new window:

```bat
".\Play BART Simulator.cmd"
```

From PowerShell in the extracted folder, run:

```powershell
& ".\Play BART Simulator.cmd"
```

From Mac Terminal in the extracted folder, run:

```sh
bash "./Play BART Simulator.command"
```

### Start manually in Zed or another terminal

1. Open the **`sim` folder** in Zed using **File → Open Folder**. Confirm the file list includes `package.json` and `index.html`.
2. Open a **new terminal** in that folder. On Windows PowerShell, run:

   ```powershell
   Test-Path .\package.json
   npm.cmd ci
   npm.cmd run dev -- --host 127.0.0.1 --no-strictPort --open
   ```

   Continue past the first command once it prints **True**. On Mac or Linux, run:

   ```sh
   ls package.json
   npm ci
   npm run dev -- --host 127.0.0.1 --no-strictPort --open
   ```

3. Open the **Local** URL Vite prints. Port 5173 is the default. If another app is using it, Vite will print a different port.

### If it won't start

- **npm can't read `package.json`:** Open a new terminal inside `sim`, where `package.json` is visible.
- **The launcher says “Press any key to continue”:** Read the error above that line. To keep the output visible, run the launcher from an existing Command Prompt or PowerShell window.
- **The browser opens but the first trip loads slowly:** The game downloads 3D models from bartsimulator.com on demand and saves them in `assets/`. The first trip needs an internet connection.

`W` and `S` move the handle, `O` opens the doors, `X` closes them, `Space` is the emergency brake and `Esc` pauses. [sim/README.md](sim/README.md) has the rest of the controls and explains how the game works inside.

`npm test` runs the tests that work without the models. `npm run test:models` runs the ones that check the full-size models, which only work once you've built them.

To build the models yourself, start with [docs/how-it-works.md](docs/how-it-works.md). It's a long job, and some of the hand-measured tables it uses aren't included.

## How it was made

The track comes from OpenStreetMap, and the ground and buildings beside it from public lidar and aerial photos. The stations and trains were modeled from photos and videos, used as reference only. [docs/sources.md](docs/sources.md) lists every source, and [docs/credits.md](docs/credits.md) credits each work.

Some things are estimated. Most underground depths aren't published, so a tunnel can sit a few meters off. A few slow stretches are faster than on the real line, because the real crawl wasn't much fun to drive.

## License

The code is under the [GNU Affero General Public License, version 3](LICENSE). You can use it, change it and share it. If you publish a changed version, or let people use one over a network, you have to share its source under the same license.

The license doesn't cover the work of others in this repository, which keeps its own terms:

- The sounds in `assets/audio/`. Some are openly licensed and some aren't, including the Lucent platform voices, BART's own announcements and the BBC recordings. `manifest.json` in that folder says where each one came from. Check it before you reuse any of them.
- The Open Sans font (OFL 1.1) and the code ported from the RVO2 Library (Apache 2.0).
- The 3D models and textures that the development server downloads. They're © eddyzow, except for the parts credited to others.
- BART's name, train designs and signs.
