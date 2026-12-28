// Facts about BART and the line, shown one at a time on the loading screen (ui/loading.js).
// Each is a plain sentence taken from the source given beside it.

export const LINE_FACTS = [
  // https://en.wikipedia.org/wiki/Bay_Area_Rapid_Transit
  'BART opened to passengers on September 11, 1972.',
  // https://en.wikipedia.org/wiki/Bay_Area_Rapid_Transit
  "BART's rails are 5 ft 6 in apart. That is wider than the standard gauge of most railways in North America.",
  // https://en.wikipedia.org/wiki/Bay_Area_Rapid_Transit
  'The cars are built for 80 mph. In service they run at up to 70 mph.',
  // https://en.wikipedia.org/wiki/Bay_Area_Rapid_Transit
  'The trains take their power from a third rail at 1,000 volts DC.',
  // https://en.wikipedia.org/wiki/Glen_Park_station
  'Glen Park station opened on November 5, 1973. Ernest Born designed it with Corlett & Spackman, and he also drew the graphics for the whole BART system.',
  // https://en.wikipedia.org/wiki/Glen_Park_station
  'Skylights at Glen Park bring daylight all the way down to the lower platform.',
  // https://en.wikipedia.org/wiki/Embarcadero_station
  'Embarcadero station opened on May 27, 1976, about two and a half years after the other Market Street stations. Its shell was built into the subway in advance.',
  // https://en.wikipedia.org/wiki/Embarcadero_station
  'At Embarcadero, Muni Metro uses the second level and BART the third. The two platforms have no direct connection.',
  // https://en.wikipedia.org/wiki/Embarcadero_station
  'Embarcadero and Montgomery Street are usually the two busiest stations on BART.',
  // https://en.wikipedia.org/wiki/Transbay_Tube
  'The Transbay Tube is 3.6 miles long and reaches 135 feet below sea level. Trains began running through it on September 16, 1974.',
  // https://en.wikipedia.org/wiki/Transbay_Tube
  'The Transbay Tube was built on land in 57 sections, which were towed out, sunk and fastened to the floor of the bay.',
  // https://www.bart.gov/node/44291 (2025), BART's press release at https://www.masstransitmag.com/rail/press-release/12392718/bay-area-rapid-transit-bart-barts-new-train-cars-now-in-service
  'BART ordered the Fleet of the Future cars from Bombardier, now part of Alstom. They are assembled in Plattsburgh, New York. The first ten-car train carried passengers on January 19, 2018.',
  // https://en.wikipedia.org/wiki/BART_rolling_stock
  'Each Fleet of the Future car has three doors on each side, one more than the older cars, so passengers get on and off faster.',
  // CPUC Decision 81248 (1973), linked at ATC in src/config.js, where the sim keeps the same codes
  'BART signals tell each train how fast it may go through the running rails, as codes for 0, 6, 18, 27, 36, 50, 70 and 80 mph. The train you drive follows the same codes.',
  // assets/sf/centerline.json "sources": OpenStreetMap ways, USGS 3DEP elevation
  'The track in this game follows the real line. Its curves come from OpenStreetMap and its hills from elevation data by the US Geological Survey.',
];
