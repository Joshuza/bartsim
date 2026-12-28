// Picks a trip on the open Play screen with the keys, as a player does, for the browser checks:
// the station (Home for Millbrae, then the up arrow toward Richmond), Enter, and the way if there are two.

/** Wait for the main menu. */
export async function passFirstQuestion(page, options) {
  await page.waitForSelector('#title:not([hidden]) button:focus', options);
}

/** Press Drive. A first visit then asks for the graphics quality, last, and Start takes the one recommended (src/ui/qualityScreen.js). */
export async function pressDrive(page, press = (selector) => page.click(selector)) {
  await press('#drive-button');
  await page.waitForSelector(':is(#quality, #loading):not([hidden])', { timeout: 30000 });
  if (!(await page.isVisible('#quality'))) return;
  // A first visit's questions, on one screen (menus.js): the graphics quality and who drives, with the recommended selected.
  await page.click('#quality .first-start');
}

/** Back to the first step, from whichever the screen shows. */
export async function openFirstStep(page) {
  for (let i = 0; i < 3 && (await page.getAttribute('#trip', 'data-asks')) !== 'start'; i++) await page.keyboard.press('Escape'); // Esc on the first step would leave Play
}

const ANY_STATION = 'Glen Park'; // for a check that does not mind where it starts

/** The trip the Play screen offers again, as "Ashby to Richmond", or null. At the last step: the trip picked. */
export const offeredTrip = (page) =>
  page.evaluate(() => {
    const [shown, named] = document.getElementById('trip').dataset.asks === 'time' ? ['drive-button', 'trip'] : ['trip-again-box', 'trip-again'];
    return document.getElementById(shown).hidden ? null : document.getElementById(named).dataset.trip;
  });

/** Take the last trip again. */
export async function pickLastTrip(page) {
  if (await page.isVisible('#trip-again')) await page.press('#trip-again', 'Enter');
  if (await page.isVisible('#trip-train-next')) await page.press('#trip-train-next', 'Enter'); // the train of last time
  if (!(await page.isVisible('#drive-button'))) throw new Error('The Play screen has no last trip to take again');
}

/**
 * @param {import('playwright').Page} page on the Play screen
 * @param {{from?: string | null, way?: 'north' | 'south'}} trip from: the station's short name; without one, the station shown already or any
 */
export async function pickTrip(page, { from = null, way = 'north' } = {}) {
  await page.waitForSelector('#play:not([hidden]) #trip[data-state="ready"]', { timeout: 30000 });
  const asks = () => page.getAttribute('#trip', 'data-asks');
  const shown = () => page.textContent('#trip-from');
  await openFirstStep(page);
  await page.focus('#trip-from');
  const start = from ?? ((await page.getAttribute('#trip', 'data-station')) === 'none' ? ANY_STATION : null);
  if (start) {
    await page.keyboard.press('Home');
    for (let i = 0; i < 40 && (await shown()) !== start; i++) await page.keyboard.press('ArrowUp');
    if ((await shown()) !== start) throw new Error(`The trip cannot start at ${start}`);
  }
  await page.keyboard.press('Enter');
  if ((await asks()) === 'way') {
    await page.press(`#trip-ways button[value="${way}"]`, 'Enter');
    await page.waitForSelector('#trip:not([data-asks="way"])', { timeout: 30000 }); // a way still loading is taken once it is in
  }
  if ((await asks()) === 'train') await page.press('#trip-train-next', 'Enter'); // the train picked last
  if ((await asks()) !== 'time') throw new Error(`The Play screen still asks for the ${await asks()}`);
  const taken = await page.getAttribute('#trip-ways button[aria-pressed="true"]', 'value');
  if (taken !== way) throw new Error(`No train goes ${way} from ${await shown()}`);
}
