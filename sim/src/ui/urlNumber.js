// Numbers in the page's address (?s=9500, ?speed=8). Addresses are shared and mistyped: one that is no number counts as not
// there, where it used to put the train at no place at all.

/**
 * @param {URLSearchParams} params
 * @returns {number | undefined} held between least and most
 */
export function urlNumber(params, key, least = -Infinity, most = Infinity) {
  const text = params.get(key)?.trim();
  const number = Number(text);
  return text && Number.isFinite(number) ? Math.min(Math.max(number, least), most) : undefined;
}

/** Whether the address asks to drive at once, for the browser checks and for debugging. */
export const skipsTitle = (params) =>
  params.has('centerline') || (params.has('play') && params.get('play') !== '0') || ['s', 'speed'].some((key) => urlNumber(params, key) !== undefined);
