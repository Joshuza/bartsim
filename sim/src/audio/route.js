// What the sound needs to know about the line at any point: what kind of space
// the train is in (tunnel, box, station, open cut, open air), which decides the
// reverb; how tight the curve is, which decides wheel squeal; and whether the other
// track shares the space, which decides how a passing train sounds.
//
// Section types come from assets/sf/sections.json (mapped from the film frame by
// frame). Curve radius is measured from the centerline points themselves.
// No three.js or Web Audio here, so node can test it.
import { signedCurvature } from '../ride.js';
import { platformEnd } from '../track.js';

/** The reverb space for each section type in sections.json. */
const SPACE_BY_SECTION = {
  bored_ring: 'tunnel', // ring-lined bore
  bored_smooth: 'tunnel', // smooth cast lining, same reverb family
  box: 'box', // rectangular cut-and-cover tunnel
  crossover: 'box',
  portal_transition: 'box',
  station_platform: 'station',
  open_cut: 'cut',
  at_grade: 'open',
  transbay_tube: 'tunnel', // the Transbay Tube's train bore, a smooth concrete-lined tube
  ventilation_structure: 'box', // the rooms at each end of the tube
  aerial: 'open',
};
// The centerline's open-air kinds, which also tell an open-air station from one underground.
const OPEN_SEGMENT_SPACE = { cut: 'cut', at_grade: 'open', bridge: 'open' };
const OPEN_SPACES = new Set(Object.values(OPEN_SEGMENT_SPACE));
// Where sections.json says nothing: the centerline's own coarse segment kinds.
const SPACE_BY_SEGMENT = { tunnel: 'tunnel', ...OPEN_SEGMENT_SPACE };

/** Estimated reflection strengths for the profiles identified in the Tunnel Vision section survey. */
export function tunnelReflectionScale(space, section) {
  if (space === 'tunnel' && section === 'bored_smooth') return 0.8;
  if (space === 'box' && section === 'crossover') return 1.15;
  return 1;
}

// The radius is the arc length over the change in heading across this span.
// Shorter spans pick up survey noise in the OSM-derived points; 20 m matches a car length.
const CURVE_SPAN_M = 20;

/**
 * @param {object} track from createTrack
 * @param {{points: number[][]}} centerline the raw centerline.json (points are [s, east, north, up])
 * @param {{sections?: {type: string, s0: number, s1: number}[]} | null} sections sections.json, or null
 */
export function createRoute(track, centerline, sections) {
  const list = [...(sections?.sections ?? [])].sort((a, b) => a.s0 - b.s0);
  const radius = curveRadii(centerline.points);
  const step = centerline.points[1][0] - centerline.points[0][0];
  const first = centerline.points[0][0];

  return {
    /** The section type at s (bored_ring, station_platform, ...), or null outside the mapped sections. */
    sectionAt(s) {
      return list.find((r) => s >= r.s0 && s < r.s1)?.type ?? null;
    },

    /** 'tunnel' | 'box' | 'station' | 'cut' | 'open': the reverb to use at s. */
    spaceAt(s) {
      const section = this.sectionAt(s);
      const space = section ? SPACE_BY_SECTION[section] ?? 'tunnel' : SPACE_BY_SEGMENT[track.kindAt(s)] ?? 'tunnel';
      // The stations list finds the platforms that sections.json leaves out or maps inside a longer box (Ashby, North Berkeley).
      const platform = section === 'station_platform' || track.stations.some((st) => s >= st.s_platform_start && s <= platformEnd(st));
      if (!platform || OPEN_SPACES.has(space)) return space;
      // A platform in the open air (Millbrae, West Oakland, MacArthur, the aerials) has no hall around it to ring.
      return OPEN_SEGMENT_SPACE[track.kindAt(s)] ?? 'station';
    },

    /**
     * Where the other track is at s, from the station there or sections.json other_track: shared means in the
     * same space as this train (beside it in a box, station, cut or in the open), so a
     * passing train is heard directly; otherwise it is in its own bore or behind a wall.
     * @returns {{shared: boolean, side: 'left' | 'right'}}
     */
    otherTrackAt(s) {
      const section = list.find((r) => s >= r.s0 && s < r.s1);
      const where = section?.other_track;
      if (where === 'left' || where === 'right') return { shared: true, side: where };
      // Both tracks run through a station's hall, though sections.json has one separate bore right through Ashby and North
      // Berkeley. At 12th and 19th Street the other track is a floor below, and otherTrains.js lists no train down there.
      if (this.spaceAt(s) === 'station') return { shared: true, side: 'left' };
      if (where) return { shared: false, side: 'left' };
      return { shared: this.spaceAt(s) !== 'tunnel', side: 'left' }; // no sections: assume twin bores in tunnels
    },

    /** Curve radius in metres at s (Infinity on straight track). */
    radiusAt(s) {
      const i = Math.round((s - first) / step);
      return radius[Math.min(Math.max(i, 0), radius.length - 1)];
    },
  };
}

/** Radius at every centerline point, from the heading change over CURVE_SPAN_M. */
export const curveRadii = (points) => signedCurvature(points, CURVE_SPAN_M).map((curvature) => 1 / Math.abs(curvature));
