// Entry point: show the main menu, and load the game behind it.
//
// The menu must be up and answer to keys at once, so nothing this file imports needs three.js
// (test/menuFirst.test.js checks that). Once the page's own files are in, the game's code loads
// (game.js, with three.js). The train, the stations and everything else in 3D load behind the loading
// screen, once the player has picked a trip and pressed Drive.
//
// URLs with ?s=, ?centerline=, ?speed= or ?play=1 skip the title and go straight to driving,
// for the browser checks in scripts/ and for debugging. ?line=yellow&from=Glen Park&to=Powell St
// picks the trip, and the old ?route=west-oakland still works (ui/trip.js tripFromUrl).
import { count, countErrors, setCounting, showChoice } from './analytics.js';
import { hostFirst } from './fileHost.js';
import { makeSteady } from './steadyFetch.js';
import { noteVersion } from './siteVersion.js';
import { showCredits } from './ui/credits.js';
import { pageLoaded } from './ui/dom.js';
import { addressAsks, dropAsked } from './ui/addressAsks.js';
import { createInput } from './ui/input.js';
import { createLoading } from './ui/loading.js';
import { createMenus } from './ui/menus.js';
import { createNetworkMap } from './ui/networkMap.js';
import { showCannotStart } from './ui/notice.js';
import { browserStorage, carriedSettings } from './ui/settings.js';
import { tripFromUrl } from './ui/trip.js';
import { skipsTitle } from './ui/urlNumber.js';

// Every download from here on, three.js's too: one that goes silent is asked for again instead of waited for without end.
globalThis.fetch = makeSteady(hostFirst(globalThis.fetch.bind(globalThis))); // the heavy ones may come from a second host (fileHost.js)

const params = new URLSearchParams(window.location.search);

/** The player picked a value by hand: the address no longer asks for another, now or when the page is loaded again. */
function playerPicked(key) {
  if (!dropAsked(params, key)) return;
  const query = params.toString();
  window.history.replaceState(window.history.state, '', window.location.pathname + (query && `?${query}`) + window.location.hash);
}

/** Visitor counts (analytics.js), once the page is up and the browser has nothing better to do. */
async function countVisits(menus) {
  const menuS = Math.round(performance.now() / 100) / 10;
  showChoice();
  await pageLoaded();
  await new Promise((resolve) => (window.requestIdleCallback ? requestIdleCallback(resolve, { timeout: 3000 }) : setTimeout(resolve, 1000))); // Safari has no idle callback
  setCounting(menus.settings.analytics);
  menus.onChange((settings) => setCounting(settings.analytics));
  countErrors();
  count('load_time', { what: 'menu', seconds: menuS });
}

async function start() {
  const skipTitle = skipsTitle(params);
  // The opening move plays on every start of a ride: after Drive, and on an address that asks for it, as Restart's does.
  const playOpening = !skipTitle || params.get('opening') === '1';
  const menus = createMenus({ skipTitle, playOpening, urlTrip: tripFromUrl(params), overrides: addressAsks(params), playerPicked, carried: carriedSettings(params, browserStorage()) });
  window.gameStarted?.(); // the page has its own words until here (index.html)
  noteVersion();
  countVisits(menus);
  // Keys and gamepad work from the title on; the driving actions are filled in once the sim has loaded.
  const actions = { pause: () => (menus.driving() ? menus.pause() : menus.back()), look() {} };
  // The BART system map (ui/networkMap.js): its HUD-bar button and the N key. The main menu's map is the Play screen.
  const networkMap = createNetworkMap();
  actions.toggleNetworkMap = networkMap.toggle;
  // While the map covers a menu, a gamepad moves between the map's buttons, and B closes it.
  createInput(actions, {
    driving: menus.driving,
    covered: networkMap.isOpen,
    menu: () => (networkMap.isOpen() ? document.getElementById('network-map') : menus.menu()),
    back: () => (networkMap.isOpen() ? networkMap.close() : menus.back()),
  });

  const loading = createLoading();
  const codeTask = loading.task('the simulator');
  // The game's code is small next to the film behind the menu and comes with it, so Drive waits only for the trip.
  const filmFirst = Promise.resolve(skipTitle ? undefined : menus.loadReel(params.get('reel') ?? undefined));
  const loadGame = async () => {
    if (!skipTitle) await pageLoaded();
    const game = await import('./game.js');
    codeTask.done();
    return game;
  };
  const game = loadGame();
  game.catch(() => {}); // a missing game.js is told when Drive is pressed, below
  filmFirst.then(showCredits).catch((error) => console.error('The credits list did not load', error)); // unless Credits was opened before that

  for (const button of document.querySelectorAll('[data-open="credits"]')) button.addEventListener('click', showCredits);

  const route = await menus.waitForDrive();
  const loadingShown = menus.showLoading();
  const { startGame } = await game;
  await startGame(route, { params, menus, loading, loadingShown, actions, networkMap });
}

start().catch((error) => {
  window.gameStarted?.();
  showCannotStart(error);
});
