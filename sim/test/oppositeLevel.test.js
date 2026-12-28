// A train on the other track, coming in and leaving, set against the platform's announcements as real platform
// recordings have them. Both go to the platform bus levelled the same way (layers.js clipGainDb), so their
// places in the mix (config.js AUDIO.mixDb) decide how they stand against each other.
// Run with: npm test
import assert from 'node:assert/strict';
import test from 'node:test';
import { AUDIO } from '../src/config.js';

// How far each recording's loudest 5 s stand over the level the game sets it by.
const ARRIVAL_LOUDEST_DB = 2.4; // fotf_arriving_powell_platform_2021
const DEPARTURE_LOUDEST_DB = 1.3; // fotf_departing_powell_platform_2021, with its gain_db
// An arriving train's loudest 5 s over the announcements' speech heard from the same place, the gaps between words left
// out: the median of four platform recordings and the loudest of them (Freesound 82316 MacArthur, 12055 Glen Park,
// 264774 12th St, 17489).
const REAL_ARRIVAL_OVER_VOICE_DB = 6.3;
const REAL_ARRIVAL_OVER_VOICE_MOST_DB = 8.7;
// In the running game the arrival stands this much further over the calls' speech than the mix levels alone say: a
// recording at Downtown Berkeley gave
// +4.5 and +4.3 over the two calls with the levels at +3.9.
const HEARD_OVER_MIX_DB = 0.5;
// The departing train's loudest 5 s under the arriving one's at Glen Park, one microphone (Freesound 12055; depgap.py).
const REAL_DEPARTURE_UNDER_ARRIVAL_DB = 4.6;
const SLACK_DB = 3;

const arrival = AUDIO.mixDb.opposite_arrival + ARRIVAL_LOUDEST_DB;
const departure = AUDIO.mixDb.opposite_departure + DEPARTURE_LOUDEST_DB;

test('an other-track train coming in stands over the announcements as it does on a real platform', () => {
  const over = arrival - AUDIO.mixDb.platform_voice + HEARD_OVER_MIX_DB;
  assert.ok(Math.abs(over - REAL_ARRIVAL_OVER_VOICE_DB) <= SLACK_DB, `${over.toFixed(1)} dB over the announcements`);
  assert.ok(over <= REAL_ARRIVAL_OVER_VOICE_MOST_DB, `${over.toFixed(1)} dB over the announcements, past the loudest real platform`);
});

test('the train leaving is a little under the train coming in', () => {
  const under = arrival - departure;
  assert.ok(Math.abs(under - REAL_DEPARTURE_UNDER_ARRIVAL_DB) <= SLACK_DB, `${under.toFixed(1)} dB under the arrival`);
});
