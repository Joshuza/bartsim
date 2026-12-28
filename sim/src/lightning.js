// Lightning in a storm: now and then a strike lifts the light of the sky and the scene for a moment, and its
// thunder follows as late as sound takes to come that far (343 m/s at 20 °C). Most strikes are far off and give only a
// faint glow and a low roll; a near one lights everything up and its clap comes within seconds.
//
// A real flash is 3 to 5 strokes about 60 ms apart (Rakov and Uman, "Lightning: Physics and Effects", Cambridge 2003,
// ch. 4), which on a screen would be a strobe. So each strike is drawn as a single brief lift that fades in under a
// second, and strikes are at least LIGHTNING.gapS[0] apart: far below three flashes in any second, the limit for a
// flash over a large part of the screen (WCAG 2.2, 2.3.1 Three Flashes or Below Threshold,
// https://www.w3.org/WAI/WCAG22/Understanding/three-flashes-or-below-threshold.html). The lift is white light, never
// the saturated red that guideline also warns of.
// How often, how near and how bright are GUESSES chosen by eye.
const SOUND_MPS = 343;
export const LIGHTNING = {
  gapS: [20, 60], // from one strike to the next, at random between these
  nearShare: 0.2, // the share of strikes that are near
  nearM: [300, 1200], // how far a near strike is, at random between these
  farM: [3000, 8000],
  lift: { near: 1.5, far: 0.12 }, // the light at its brightest, as a share more than the storm's own
  riseS: 0.05, // up to the brightest this fast
  fadeS: 0.18, // then down to a third over this long, and so on
  endS: 1, // and gone after this long
};
const JUMP_S = 1; // a longer step of the clock than this is a new place or a skip, not time passing

/**
 * @param {() => number} [random]
 */
export function createLightning(random = Math.random) {
  const between = ([low, high]) => low + random() * (high - low);
  let lastS = null;
  let nextS = Infinity;
  let strike = null; // { atS, lift } of the strike still lit

  return {
    /** On the frame of a strike, { near, delayS }: its thunder comes delayS later. Else null. */
    thunder: null,

    /**
     * Once a frame.
     * @param {number} clockS the trip's clock
     * @param {boolean} storm whether there is a storm here
     * @returns {number} how much more light there is from the lightning now, as a share: 0 for none
     */
    update(clockS, storm) {
      this.thunder = null;
      const step = lastS === null ? Infinity : clockS - lastS;
      lastS = clockS;
      if (!storm) {
        nextS = Infinity;
        strike = null;
        return 0;
      }
      if (!(step >= 0 && step < JUMP_S) || nextS === Infinity) {
        nextS = clockS + between(LIGHTNING.gapS);
        strike = null;
        return 0;
      }
      if (clockS >= nextS) {
        const near = random() < LIGHTNING.nearShare;
        strike = { atS: clockS, lift: near ? LIGHTNING.lift.near : LIGHTNING.lift.far };
        this.thunder = { near, delayS: between(near ? LIGHTNING.nearM : LIGHTNING.farM) / SOUND_MPS };
        nextS = clockS + between(LIGHTNING.gapS);
      }
      if (!strike) return 0;
      const sinceS = clockS - strike.atS;
      if (sinceS >= LIGHTNING.endS) {
        strike = null;
        return 0;
      }
      const { riseS, fadeS } = LIGHTNING;
      return strike.lift * (sinceS < riseS ? sinceS / riseS : Math.exp(-(sinceS - riseS) / fadeS));
    },
  };
}
