// Lookups on the centerline JSON. No three.js in here, so node can test it.
import { ATC, CAR, DEFAULT_LIMIT, KMH, MPH, STOP, TRAIN } from './config.js';
import { unpackPoints } from './packedPoints.js';

/** The lowest BART speed code at or above a speed limit (m/s): the cab speed command. */
export function speedCode(limit) {
  const mph = limit / MPH;
  const code = ATC.codesMph.find((c) => c >= mph - 0.5) ?? ATC.codesMph.at(-1);
  return code * MPH;
}

/**
 * Speed limits from assets/sf/speed_profile.json, in the centerline's format.
 * The profile lists the plateaus the filmed train held. Between two plateaus
 * the train was accelerating or braking toward the next one, so the gap takes
 * the higher of its neighbours: the lower limit starts where its plateau does.
 * @param {{limits: {s0: number, s1: number, mph: number}[]}} profile
 */
function filmLimits(profile) {
  const plateaus = [...(profile?.limits ?? [])].sort((a, b) => a.s0 - b.s0);
  const range = (s0, s1, mph) => ({ s0, s1, kmh: (mph * MPH) / KMH, source: 'film' });
  return plateaus.flatMap((p, i) => {
    const next = plateaus[i + 1];
    const gap = next && next.s0 > p.s1 ? [range(p.s1, next.s0, Math.max(p.mph, next.mph))] : [];
    return [range(p.s0, p.s1, p.mph), ...gap];
  });
}

/**
 * A copy of the centerline data whose limits come from the film where the film
 * covers the line, and from the centerline's own limits elsewhere.
 */
export function withFilmLimits(data, profile) {
  const film = filmLimits(profile);
  if (!film.length) return data;
  const start = film[0].s0;
  const end = film[film.length - 1].s1;
  const outside = (data.speed_limits ?? []).flatMap((r) => [
    ...(r.s0 < start ? [{ ...r, s1: Math.min(r.s1, start) }] : []),
    ...(r.s1 > end ? [{ ...r, s0: Math.max(r.s0, end) }] : []),
  ]);
  return { ...data, speed_limits: [...outside, ...film].sort((a, b) => a.s0 - b.s0) };
}

/**
 * A copy of the centerline data with the speed code trains get over a platform (config.js ATC.platform): slower rows stay.
 * The rows fitted to the films change where a train's front stood, so a standing train read one code or the other by
 * centimetres, and up to 70 mph.
 */
export function withPlatformCodes(data) {
  const kmh = (ATC.platform.mph * MPH) / KMH;
  const slowed = (rows, st) => {
    const from = st.s_platform_start - ATC.platform.beforeM;
    const to = st.s_platform_end + ATC.platform.pastM;
    return rows.flatMap((r) => (r.kmh <= kmh || Math.min(r.s1, to) - Math.max(r.s0, from) < ATC.platform.leastM ? [r] : [
      ...(r.s0 < from ? [{ ...r, s1: from }] : []),
      { ...r, s0: Math.max(r.s0, from), s1: Math.min(r.s1, to), kmh, source: 'platform' },
      ...(r.s1 > to ? [{ ...r, s0: to }] : []),
    ]));
  };
  return { ...data, speed_limits: data.stations.reduce(slowed, data.speed_limits ?? []) };
}

/** Seconds the doors stay open at a station: the film's dwell where it stops there, else BART's 20 s. */
export function dwellSeconds(station) {
  // The timetable's turnaround, the driver changing ends, cut short for play (config.js STOP.turnaroundMaxS).
  if (station.reverse?.dwell_s != null) return Math.min(station.reverse.dwell_s, STOP.turnaroundMaxS);
  const stand = STOP.filmStandS[station.name];
  return stand == null ? STOP.dwellS : stand - STOP.doorCloseS;
}

/** Scheduled seconds between two stations, or null when the centerline data has none. */
export function scheduledSeconds(data, from, to) {
  const names = (st) => [st.name, st.gtfs_stop_id];
  const leg = (data.scheduled_run_times_s ?? []).find((r) => names(from).includes(r.from) && names(to).includes(r.to));
  return leg ? leg.seconds : null;
}

/**
 * One centerline from a leg that ends in a reversal and the line it carries on along:
 * Millbrae to SFO (centerline_red_millbrae.json), then SFO to Richmond (centerline_red.json).
 * first.continues names next and gives fold_s, where first ends and next starts: SFO's bumper.
 * Both lie in one arclength, so the joined line is first's points before fold_s, then next's.
 * The track folds back on itself there: a point at s on first's last stretch is the point at
 * 2 fold_s - s on next's. The reversal station is listed once, at its arrival platform on first,
 * with reverse: { fold_s }, and run.js turns the train round there (turnRound).
 * @param {object} first a centerline whose "continues" block names next
 * @param {object} next the centerline the run carries on along
 */
export function chainCenterlines(first, next) {
  const { fold_s: fold, at_station: at, scheduled_dwell_s: dwellS, shared_from_s: sharedFrom } = first.continues ?? {};
  if (!Number.isFinite(fold)) throw new Error('the first centerline has no continues.fold_s to chain at');
  const before = (list) => list.filter((r) => r.s0 < fold).map((r) => ({ ...r, s1: Math.min(r.s1, fold) }));
  // Spans of the next line are clipped at the fold too: a reversed line's first span can start at
  // 0 (pipeline/build_reverse_lines.py maps the forward line's spans), and unclipped it covered the
  // whole first line, so Red toward Millbrae read as open air in every tunnel.
  const after = (list) => list.filter((r) => r.s1 > fold).map((r) => ({ ...r, s0: Math.max(r.s0, fold) }));
  return {
    ...next,
    points: [...first.points.filter((p) => p[0] < next.points[0][0]), ...next.points],
    stations: [
      ...first.stations.map((st) => (st.name === at ? { ...st, reverse: { fold_s: fold, dwell_s: dwellS, shared_m: fold - (sharedFrom ?? fold) } } : st)),
      ...next.stations.filter((st) => st.name !== at),
    ],
    segments: [...before(first.segments ?? []), ...after(next.segments ?? [])],
    speed_limits: [...before(first.speed_limits ?? []), ...after(next.speed_limits ?? [])],
    scheduled_run_times_s: [...(first.scheduled_run_times_s ?? []), ...(next.scheduled_run_times_s ?? [])],
    continues: next.continues,
  };
}

/**
 * A centerline with every line it continues along chained on (chainCenterlines), fetched through
 * fetchJson. A "continues" block names a file in the same folder as the one before it.
 * @param {string} url the first centerline
 * @param {(url: string) => Promise<object>} fetchJson
 */
export async function loadChained(url, fetchJson) {
  let data = unpackPoints(await fetchJson(url));
  for (let hops = 0; data.continues?.centerline && Number.isFinite(data.continues.fold_s); hops += 1) {
    if (hops > 3) throw new Error(`${url} continues in a loop`);
    data = chainCenterlines(data, unpackPoints(await fetchJson(url.replace(/[^/]*$/, data.continues.centerline))));
  }
  return data;
}

/**
 * From the front nose of a train to its back one, which is where s is measured. A train's length is to its coupler faces,
 * and the noses of the new cars end short of those: with the couplers counted in, it jumped 0.8 m as it changed ends.
 */
const noseToNose = (trainLength, car = CAR) => trainLength - 2 * car.noseOverhangM;

/** Where a train's new front stands once it has turned round at a reversal: its old back, mirrored at the fold. */
export const reversedFront = (s, foldS, trainLength = TRAIN.lengthM) => 2 * foldS - (s - noseToNose(trainLength));

/** Where a station's platform ends. At a reversal it lies alongside twice, the second time past the fold, where the turned train stands. */
export const platformEnd = (station) => (station.reverse ? 2 * station.reverse.fold_s - station.s_platform_start : station.s_platform_end);

/**
 * A line driven the other way carries the forward line's arclength as its fifth column, which runs
 * one way along it. This turns that round: the line's own arclength beside forward s m, carried on
 * past the line's ends.
 * @param {number[][]} points the centerline's points
 * @returns {(m: number) => number}
 */
export function ownArclength(points) {
  const falls = points[1][4] < points[0][4];
  return (m) => {
    let a = 0;
    let b = points.length - 1;
    while (b - a > 1) {
      const mid = (a + b) >> 1;
      if ((points[mid][4] > m) === falls) a = mid;
      else b = mid;
    }
    const t = (m - points[a][4]) / (points[b][4] - points[a][4] || 1);
    return points[a][0] + (points[b][0] - points[a][0]) * t;
  };
}

/**
 * sections.json (the film's tunnel, station and open-air stretches and its landmarks) is on the
 * forward line's arclength. A line driven the other way (data.model_s) gets the same
 * stretches on its own arclength, in its own order, so the outside camera, the daylight, the ride
 * and the sound see the place the train is in (otherwise they see the stretch at the same number
 * on the forward line, and near MacArthur the outside view went into the Transbay Tube's fog).
 * Each stretch keeps its type and sides: both tracks have the other on their left.
 * @param {object | null} sections sections.json
 * @param {{points: number[][], model_s?: string}} data the line's centerline
 */
export function sectionsAlong(sections, data) {
  if (!sections || data.model_s !== 's_main' || !(data.points[0]?.length > 4)) return sections;
  const pts = data.points;
  const lo = Math.min(pts[0][4], pts.at(-1)[4]);
  const hi = Math.max(pts[0][4], pts.at(-1)[4]);
  const own = ownArclength(pts);
  const span = (r) => {
    const [x, y] = [own(Math.max(r.s0, lo)), own(Math.min(r.s1, hi))];
    return { ...r, s0: Math.min(x, y), s1: Math.max(x, y) };
  };
  return {
    ...sections,
    sections: sections.sections.filter((r) => r.s1 > lo && r.s0 < hi).map(span).sort((a, b) => a.s0 - b.s0),
    landmarks: (sections.landmarks ?? []).filter((l) => Number.isFinite(l.s) && l.s >= lo && l.s <= hi)
      .map((l) => ({ ...l, s: own(l.s) })).sort((a, b) => a.s - b.s),
  };
}

/**
 * @param {object} data centerline.json (see the contract in sim/README.md)
 */
export function createTrack(data) {
  const pts = data.points;
  if (!Array.isArray(pts) || pts.length < 2) throw new Error('centerline has no points');
  const stations = [...(data.stations ?? [])].sort((a, b) => a.s_center - b.s_center);
  if (stations.length < 2) throw new Error('centerline needs at least two stations');
  const start = pts[0][0];
  const length = pts[pts.length - 1][0];
  const limits = data.speed_limits ?? [];
  const segments = data.segments ?? [];
  // A chained line's reversal (chainCenterlines): the fold, and how far either side of it the two
  // arclengths are the same track (SFO's stub). The train cannot run on past the fold before it.
  const reversal = stations.find((st) => st.reverse)?.reverse;
  const fold = reversal?.fold_s;
  // The buffers a station's platform runs up to: at a reversal or at the end of the line, the
  // platform's end, or the bumper or the end of the track if that comes first. Null at a through station.
  const buffersAhead = (st) => {
    if (st.reverse) return Math.min(st.reverse.fold_s, st.s_platform_end);
    return Math.abs(length - st.s_platform_end) <= STOP.stubWithinM ? Math.min(length, st.s_platform_end) : null;
  };
  const horizon = (s) => (fold != null && s < fold ? fold : Infinity);
  // A line driven the other way (pipeline/build_reverse_lines.py) keeps the forward arclength beside
  // each point as a fifth column: the models are placed by it, and it falls as the train goes on.
  const modelColumn = data.model_s === 's_main' && pts[0].length > 4;

  // Largest i with pts[i].s <= s, kept inside [0, n - 2].
  function indexAt(s) {
    let lo = 0;
    let hi = pts.length - 2;
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1;
      if (pts[mid][0] <= s) lo = mid;
      else hi = mid - 1;
    }
    return lo;
  }

  function lerpAt(s, column) {
    const c = Math.min(Math.max(s, start), length);
    const i = indexAt(c);
    const a = pts[i];
    const b = pts[i + 1];
    const t = (c - a[0]) / (b[0] - a[0] || 1);
    return a[column] + (b[column] - a[column]) * t;
  }

  const inRange = (list, s) => list.find((r) => s >= r.s0 && s < r.s1);

  return {
    start,
    length,
    stations,
    gaugeM: data.gauge_m,

    /** Point on the top-of-rail centerline in the three.js frame: x east, y up, z -north. */
    at(s, out = [0, 0, 0]) {
      out[0] = lerpAt(s, 1);
      out[1] = lerpAt(s, 3);
      out[2] = -lerpAt(s, 2);
      return out;
    },

    /** The arclength the models are placed by (models.json s0 and s1) at s, and which way it runs as s grows. */
    modelS(s) {
      return modelColumn ? lerpAt(s, 4) : s;
    },
    modelDir: modelColumn && pts[1][4] < pts[0][4] ? -1 : 1,

    /**
     * Where the track ahead of s ends: before a reversal, its stub (the platform's end, or the
     * bumper if that comes first); past it, or on a line with none, the end of the line.
     */
    endAhead(s) {
      return fold != null && s < fold ? buffersAhead(stations.find((st) => st.reverse)) : length;
    },

    /** Where a train stands before that end: at the stop mark of the station there, which is closer for a long train, or STOP.stubStopM short. */
    lastMarkAhead(s) {
      const terminal = fold != null && s < fold ? stations.find((st) => st.reverse) : stations.at(-1);
      return terminal && buffersAhead(terminal) != null ? this.stopPoint(terminal) : length - STOP.stubStopM;
    },

    /**
     * On a line that folds back on itself at a reversal, the other arclength of the place at s; else
     * null. With beyondM it goes on that far past the junction, where the two legs part: there it
     * gives the point equally far along the other leg, which is still in sight.
     */
    mirror(s, beyondM = 0) {
      return fold != null && Math.abs(s - fold) <= reversal.shared_m + beyondM ? 2 * fold - s : null;
    },

    /** Mean grade (rise over run) under a train whose front is at s. */
    grade(s, trainLength) {
      const rear = Math.max(start, s - trainLength);
      return s - rear < 1 ? 0 : (lerpAt(s, 3) - lerpAt(rear, 3)) / (s - rear);
    },

    /** Speed limit in m/s. */
    limitAt(s) {
      const r = inRange(limits, s);
      return r ? r.kmh * KMH : DEFAULT_LIMIT;
    },

    /** The stretch that has the limit at s: { s0, s1, kmh }, or null where the centerline gives none. */
    limitSpan(s) {
      return inRange(limits, s) ?? null;
    },

    /** The cab speed command at s (m/s): the limit there, as a BART speed code. */
    speedCommandAt(s) {
      return speedCode(this.limitAt(s));
    },

    /** Every change of speed command that starts within `ahead` metres of s: [{ s0, command }]. */
    commandsAhead(s, ahead) {
      return limits.filter((r) => r.s0 > s && r.s0 <= s + ahead && r.s0 < horizon(s)).map((r) => ({ s0: r.s0, command: speedCode(r.kmh * KMH) }));
    },

    /** The next lower limit ahead: { s0, limit } or null. */
    nextLowerLimit(s) {
      const now = this.limitAt(s);
      const next = limits
        .filter((r) => r.s0 > s && r.s0 < horizon(s) && r.kmh * KMH < now - 0.01)
        .sort((a, b) => a.s0 - b.s0)[0];
      return next ? { s0: next.s0, limit: next.kmh * KMH } : null;
    },

    kindAt(s) {
      return inRange(segments, s)?.kind ?? 'unknown';
    },

    /**
     * Where the front of the train stops at a station: BART's stopping point for its length,
     * as near the middle of a 10-car platform as whole cars allow, so an 8-car train one car short of the head end (config.js STOP).
     * At a stub end (a reversal, or the line's end at the buffers) it runs up to STOP.stubStopM
     * short of the buffers, and a train leaving from the buffers stands that far off them.
     * @param {object} station
     * @param {number} [trainLength] metres; the sim's own train when not given
     */
    stopPoint(station, trainLength = TRAIN.lengthM, car = CAR) {
      const ahead = buffersAhead(station);
      // At a stub, close up to the buffers (STOP.stubStopM), but never with the back further off the platform than its doors allow (trains.js car.backOffM).
      if (ahead != null) return Math.max(ahead - STOP.stubStopM, station.s_platform_start + trainLength - car.backOffM);
      if (Math.abs(station.s_platform_start - start) <= STOP.stubWithinM) {
        // Leaving from the buffers behind: the back stands where an arriving train's front stopped.
        return Math.min(station.s_platform_end, Math.max(start, station.s_platform_start) + STOP.stubStopM + noseToNose(trainLength, car));
      }
      // Whole cars back, as near the middle as that allows: the platform's door marks follow a 10-car train from the
      // head end, and BART lines up each car's first and third doors with them (blender/station_details.door_marks), so a
      // train of an odd number of cars stops half a car toward the head end of the middle, not on it.
      // Ten legacy cars are longer than the platform and reach past both its ends (trains.js car.pastEndM).
      const spare = Math.max(0, STOP.fullTrainM + 2 * car.pastEndM - trainLength);
      return station.s_platform_end + car.pastEndM - Math.floor(spare / 2 / car.pitchM + 1e-6) * car.pitchM;
    },

    /** Where the front of the train leaves a station from: its stop point, or past a reversal the turned train's front. */
    departurePoint(station, trainLength = TRAIN.lengthM) {
      const stop = this.stopPoint(station, trainLength);
      return station.reverse ? reversedFront(stop, station.reverse.fold_s, trainLength) : stop;
    },

    dwellSeconds,

    scheduledSeconds: (from, to) => scheduledSeconds(data, from, to),
  };
}
