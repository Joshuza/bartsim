// What the Play screen's panel tells about each station of the Red Line besides its street (ui/stationStreets.js): the
// kind of platform and the year it opened to passengers. Read 2026-12-16 from each station's English Wikipedia article
// (https://en.wikipedia.org/wiki/<the station>), the years checked against BART's own chronology
// (https://web.archive.org/web/20131013054420/http://www.bart.gov/docs/BARThistory.pdf): 1972-09-11 Fremont to
// MacArthur, 1973-01-29 to Richmond, 1973-11-05 Montgomery Street to Daly City, 1974-09-16 the Transbay Tube,
// 1976-05-27 Embarcadero, 1996-02-24 Colma, 2003-06-22 the line to SFO and Millbrae. Where the article gives no
// platform kind, its text does: Richmond's tracks are at street level, Millbrae's platforms at ground level. San
// Bruno's is left out: its article says underground in its text and open cut in its table, and its engineers describe a
// platform below grade under an open roof (https://opacengineers.com/projects/BARTSanBruno).
export const PLATFORM_KINDS = { underground: 'Underground', elevated: 'Elevated', ground: 'Ground level', cut: 'Open cut' };

/** @type {Record<string, {platform: keyof typeof PLATFORM_KINDS | null, opened: number}>} */
export const STATION_FACTS = {
  R60: { platform: 'ground', opened: 1973 },
  R50: { platform: 'elevated', opened: 1973 },
  R40: { platform: 'elevated', opened: 1973 },
  R30: { platform: 'underground', opened: 1973 },
  R20: { platform: 'underground', opened: 1973 },
  R10: { platform: 'underground', opened: 1973 },
  K30: { platform: 'elevated', opened: 1972 },
  K20: { platform: 'underground', opened: 1972 },
  K10: { platform: 'underground', opened: 1972 },
  M10: { platform: 'elevated', opened: 1974 },
  M16: { platform: 'underground', opened: 1976 },
  M20: { platform: 'underground', opened: 1973 },
  M30: { platform: 'underground', opened: 1973 },
  M40: { platform: 'underground', opened: 1973 },
  M50: { platform: 'underground', opened: 1973 },
  M60: { platform: 'underground', opened: 1973 },
  M70: { platform: 'underground', opened: 1973 },
  M80: { platform: 'cut', opened: 1973 },
  M90: { platform: 'elevated', opened: 1973 },
  W10: { platform: 'cut', opened: 1996 },
  W20: { platform: 'underground', opened: 2003 },
  W30: { platform: null, opened: 2003 },
  Y10: { platform: 'elevated', opened: 2003 },
  W40: { platform: 'ground', opened: 2003 },
};
