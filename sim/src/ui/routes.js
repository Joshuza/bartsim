// The lines a player can drive, each in either direction. Each direction is built by the
// pipeline into its own centerline, with the models shared; the title screen lists the lines,
// and the player picks a direction and the station to start from (ui/tripPicker.js), then
// drives to the end of the line (ui/trip.js). To add a line, build its assets and add an entry here.
//
// Line colours are BART's own, from the route_color field of BART's GTFS feed
// (routes.txt: Yellow FFFF33, Orange FF9933, Green 339933, Red FF0000, Blue 0099CC). The
// directions are named after where BART's trains in that direction are headed (trips.txt
// trip_headsign: Yellow-S "San Francisco International Airport", Red-S "SF / SFO Airport /
// Millbrae"). The ids follow GTFS: Yellow-N and Red-N are 'north', Yellow-S and Red-S 'south'.
// Each direction's service is what the announcements and the cab's destination display say:
// the line and where the train is going, named as in BART's timetable (SFO trains are
// "SFO Airport", as in assets/sf/other_trains_southbound.json; the Red Line south ends at Millbrae).
// Where a direction's track is not built all the way, `beyond` lists the stops its trains go on
// to past the built end, as BART station codes (ui/bartNetwork.js, from BART's GTFS legs); the
// title's strip shows them greyed.
// Each centerline lists its stations, with their arclength and BART's timetable minutes. A
// direction is offered only when its centerline loads (the picker tries each one).
const ALL_LINES = [
  {
    id: 'yellow',
    building: true, // left out of the first version: all of its track is the Red Line's too
    name: 'Yellow Line',
    ends: 'Balboa Park and West Oakland', // the stretch built so far
    lineColour: '#ffff33',
    directions: [
      // Balboa Park to West Oakland through the Transbay Tube (pipeline/build_centerline.py
      // --route west-oakland). Its first eight stations are the San Francisco subway.
      { id: 'north', toward: 'toward Antioch', centerlineUrl: '/sf/centerline_west_oakland.json', service: { line: 'Yellow', destination: 'Antioch' },
        beyond: ['K10', 'K20', 'K30', 'C10', 'C20', 'C30', 'C40', 'C50', 'C60', 'C70', 'C80', 'E20', 'E30'] },
      // West Oakland back to Balboa Park on the other track (pipeline/build_reverse_lines.py).
      { id: 'south', toward: 'toward SFO', centerlineUrl: '/sf/centerline_yellow_toward_balboa_park.json', service: { line: 'Yellow', destination: 'SFO Airport' },
        beyond: ['M90', 'W10', 'W20', 'W30', 'Y10'] },
    ],
  },
  {
    id: 'red',
    name: 'Red Line',
    ends: 'Millbrae and Richmond',
    lineColour: '#ff0000',
    directions: [
      // The whole Red Line northbound: Millbrae to SFO (pipeline/build_red_millbrae.py), where the
      // train reverses, then SFO to Richmond (pipeline/build_red_line.py), chained by track.js
      // loadChained. Its arclength is negative south of Balboa Park, so the San Francisco models
      // keep their places.
      { id: 'north', toward: 'toward Richmond', centerlineUrl: '/sf/centerline_red_millbrae.json', service: { line: 'Red', destination: 'Richmond' } },
      // Richmond to SFO, reversing there for Millbrae (pipeline/build_reverse_lines.py), chained the same way.
      { id: 'south', toward: 'toward Millbrae', centerlineUrl: '/sf/centerline_red_toward_millbrae.json', service: { line: 'Red', destination: 'Millbrae' } },
    ],
  },
];

// A line still being built shows in the development copy only, not in a built site.
export const LINES = ALL_LINES.filter((line) => !(line.building && import.meta.env?.PROD));
