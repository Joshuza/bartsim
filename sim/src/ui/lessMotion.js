// Whether the player's system asks for less motion. macOS and phones have a setting of that name. On Windows the browser
// reports the same when "Animation effects" is off, which is mostly done, by hand or by "best performance", to speed up an
// older PC: there the film behind the menu stood still and the opening move and the sliding hints were skipped for players
// who never asked for that. So on Windows only the game's own settings decide: Opening camera move,
// Interface animation and Cab shake.
const asked = () => window.matchMedia?.('(prefers-reduced-motion: reduce)');
export const lessMotion = () => Boolean(asked()?.matches) && !/Windows/.test(globalThis.navigator?.userAgent ?? '');

/** Call back when the player turns the system's setting on or off. */
export const onLessMotion = (callback) => asked()?.addEventListener?.('change', callback);
