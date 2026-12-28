// Underground the Outside camera always has room round it: the view itself is taken along the whole Red Line
// both ways and measured against every model (scripts/camera-room.mjs). One place in ten is measured here, which takes about a minute; the script measures all. Run with: npm test
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { test } from 'node:test';
import { ROOM_M } from '../src/views/underground.js';

// The free places are measured each half metre. Between them a corner may be this much nearer than ROOM_M.
const CORNER_M = 0.2;

const haveAssets = existsSync(new URL('../../assets/sf/models.json', import.meta.url));

test('Outside has a metre free to every wall, ceiling, column and car wherever it stands underground', { skip: !haveAssets && 'no models' }, async () => {
  const { cameraRoom } = await import('../scripts/camera-room.mjs');
  const places = await cameraRoom(ROOM_M, 10);
  // the camera looks round from its stands, so there are fewer places than if it moved
  assert.ok(places.length > 2500, `${places.length} places`);
  for (const { room, train, what, way, at } of places) {
    assert.ok(room >= ROOM_M - CORNER_M, `${room.toFixed(2)} m to ${what}: ${way}, s ${at}`);
    assert.ok(train >= ROOM_M, `${train.toFixed(2)} m to the train: ${way}, s ${at}`);
  }
});
