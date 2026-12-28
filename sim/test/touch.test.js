// Tests for the touch controls that need no browser: the master controller lever's
// notches and its emergency pull (src/ui/lever.js), and the phone performance
// defaults (src/ui/settings.js). Run with: npm test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { HANDLE_NOTCHES } from '../src/config.js';
import { EMERGENCY_SLOT, FULL_BRAKE_SLOT, knobSlot, leverReading, slotOfHandle } from '../src/ui/lever.js';
import { defaultSettings, deviceDefaults, loadSettings, STORAGE_KEY } from '../src/ui/settings.js';

test('each notch centre on the lever reads as that notch, Power 5 at the top and Brake 5 at the bottom', () => {
  for (let handle = HANDLE_NOTCHES; handle >= -HANDLE_NOTCHES; handle--) {
    assert.deepEqual(leverReading(slotOfHandle(handle), 0), { handle, emergency: false }, `notch ${handle}`);
  }
  assert.equal(slotOfHandle(HANDLE_NOTCHES), 0);
  assert.equal(slotOfHandle(0), HANDLE_NOTCHES);
  assert.equal(slotOfHandle(-HANDLE_NOTCHES), FULL_BRAKE_SLOT);
});

test('a finger resting near the line between two notches does not flicker between them', () => {
  const coast = slotOfHandle(0);
  // Just past halfway toward Brake 1: still Coast.
  assert.equal(leverReading(coast + 0.55, 0).handle, 0);
  // Well into Brake 1: Brake 1, and it stays there when the finger drifts back a little.
  assert.equal(leverReading(coast + 0.7, 0).handle, -1);
  assert.equal(leverReading(coast + 0.45, -1).handle, -1);
  assert.equal(leverReading(coast + 0.3, -1).handle, 0);
});

test('a drag past either end holds the end notch', () => {
  assert.equal(leverReading(-4, HANDLE_NOTCHES).handle, HANDLE_NOTCHES);
  assert.deepEqual(leverReading(FULL_BRAKE_SLOT + 0.5, -HANDLE_NOTCHES), { handle: -HANDLE_NOTCHES, emergency: false });
});

test('emergency takes a deliberate extra pull past Brake 5, through the gate', () => {
  // Pulled most of the way through the gate: still full service braking.
  assert.deepEqual(leverReading(EMERGENCY_SLOT - 0.1, -HANDLE_NOTCHES), { handle: -HANDLE_NOTCHES, emergency: false });
  // All the way to the end: emergency.
  assert.deepEqual(leverReading(EMERGENCY_SLOT, -HANDLE_NOTCHES), { handle: -HANDLE_NOTCHES, emergency: true });
  assert.equal(leverReading(EMERGENCY_SLOT + 3, 0).emergency, true);
  // The gate is at least one and a half notches long, so overshooting Brake 5 is not enough.
  assert.ok(EMERGENCY_SLOT - FULL_BRAKE_SLOT >= 1.5);
});

test('the knob is drawn on the lever even when the finger goes past its ends', () => {
  assert.equal(knobSlot(-2), 0);
  assert.equal(knobSlot(4.4), 4.4);
  assert.equal(knobSlot(EMERGENCY_SLOT + 5), EMERGENCY_SLOT);
});

test('phones start with a lower render scale and model distance; tablets and desktops keep the defaults', () => {
  const phone = deviceDefaults({ coarsePointer: true, width: 390, height: 844 });
  assert.ok(phone.renderScale < defaultSettings().renderScale);
  assert.ok(phone.drawDistanceM < defaultSettings().drawDistanceM);
  assert.deepEqual(deviceDefaults({ coarsePointer: true, width: 844, height: 390 }), phone);
  assert.deepEqual(deviceDefaults({ coarsePointer: true, width: 820, height: 1180 }), {});
  assert.deepEqual(deviceDefaults({ coarsePointer: false, width: 390, height: 844 }), {});
});

test('phone defaults fill in only what the player has not saved', () => {
  const phone = deviceDefaults({ coarsePointer: true, width: 390, height: 844 });
  assert.equal(loadSettings(null, phone).renderScale, phone.renderScale);
  const saved = { getItem: (key) => (key === STORAGE_KEY ? JSON.stringify({ renderScale: 1 }) : null) };
  const loaded = loadSettings(saved, phone);
  assert.equal(loaded.renderScale, 1); // the saved choice wins
  assert.equal(loaded.drawDistanceM, phone.drawDistanceM); // the unsaved one takes the phone default
});

test('a player who asks for less motion starts with a cab that does not shake, until they set it', () => {
  const calm = deviceDefaults({ coarsePointer: false, width: 1440, height: 900, lessMotion: true });
  assert.deepEqual(calm, { cabMotion: 0 });
  assert.equal(loadSettings(null, calm).cabMotion, 0);
  assert.equal(loadSettings({ getItem: () => JSON.stringify({ cabMotion: 0.5 }) }, calm).cabMotion, 0.5);
});
