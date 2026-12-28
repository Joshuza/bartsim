// Which platform a train uses at each station, and which of BART's two platform voices
// speaks there: George (Lucent's "John") or Gracie (Lucent's "Grace").
//
// The voice belongs to the platform, not to the direction, and BART pairs them
// differently from line to line. On Market Street George has platform 2 (toward the
// East Bay); from Daly City south he has platform 1 (toward SFO and Millbrae).
//
// Sources:
//   platform numbers: BART's own API, fetched 2026-12-06 with BART's public key
//     (api.bart.gov/api/stn.aspx?cmd=stninfo lists each station's north and south
//     platforms; etd.aspx?cmd=etd gives each departure's platform). The Red Line from
//     Richmond is not in that night's feed, so at MacArthur it takes the platform the
//     Orange Line from Richmond uses on the same track (2). At SFO the station list gives
//     northbound trains platform 1, the Yellow Line's, but BART's GTFS feed (v05, weekday)
//     puts every Red Line call there, both ways, on platform 2 (stop Y10-2), where the train
//     changes ends; Yellow trains use platform 1.
//   voices: BARTchives, "George and Gracie" (bartchives.com/george-and-gracie.html),
//     which lists the voice for each platform line by line. It names Ashby for the
//     Richmond line and Colma for the line to Millbrae and SFO; the stations it does
//     not name are taken to follow their line's pattern.
// 'north' and 'south' are BART's directions (GTFS Yellow-N, Red-S, and so on), the ids in ui/routes.js.

const MARKET_STREET = ['West Oakland', 'Embarcadero', 'Montgomery Street', 'Powell Street', 'Civic Center / UN Plaza',
  '16th Street / Mission', '24th Street / Mission', 'Glen Park', 'Balboa Park'];
const PENINSULA = ['Daly City', 'Colma', 'South San Francisco', 'San Bruno'];
const RICHMOND_LINE = ['Ashby', 'Downtown Berkeley', 'North Berkeley', 'El Cerrito Plaza', 'El Cerrito Del Norte'];

const at = (stations, platform, voice) => stations.map((name) => [name, { platform, voice }]);

const PLATFORMS = {
  north: new Map([
    ...at(MARKET_STREET, 2, 'george'),
    ...at(PENINSULA, 2, 'gracie'),
    ...at(['San Francisco International Airport'], 2, 'gracie'),
    ...at(['Millbrae'], 3, 'george'),
    ...at(['12th Street / Oakland City Center'], 1, 'george'),
    ...at(['19th Street Oakland', 'MacArthur', ...RICHMOND_LINE], 1, 'gracie'),
  ]),
  south: new Map([
    ...at(['Richmond', ...RICHMOND_LINE, 'MacArthur', '19th Street Oakland'], 2, 'george'),
    ...at(['12th Street / Oakland City Center'], 2, 'gracie'),
    ...at(MARKET_STREET, 1, 'gracie'),
    ...at(PENINSULA, 1, 'george'),
    ...at(['San Francisco International Airport'], 2, 'gracie'),
    ...at(['Millbrae'], 3, 'george'),
  ]),
};

/**
 * The platform and voice for a train going `direction` at a station, or null when the
 * table has no entry (a made-up test station): that train's platform lines are then skipped.
 * @param {string} stationName
 * @param {'north' | 'south'} direction
 * @returns {{platform: number, voice: 'george' | 'gracie'} | null}
 */
export const platformAt = (stationName, direction) => PLATFORMS[direction]?.get(stationName) ?? null;

/** The other direction, for the trains on the other track. */
export const oppositeDirection = (direction) => (direction === 'north' ? 'south' : 'north');
