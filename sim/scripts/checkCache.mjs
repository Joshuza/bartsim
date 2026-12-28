// Answers of slow checks, kept by content. A check of one model against the tracks gives the same answer as long as the
// model file, the tracks, the car and the check's own code are the same, so that answer is read back instead of worked out again.
// The key is a hash of all of them, never a date: change any one byte and the check runs again.
// The answers lie in data/check_cache/ and may be deleted at any time. CHECK_CACHE=off runs everything afresh.
import { createHash } from 'node:crypto';
import { mkdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import { deserialize, serialize } from 'node:v8';

const FOLDER = new URL('../../data/check_cache/', import.meta.url);

/** A hash of texts, bytes and plain values, in order. */
export function hashOf(...parts) {
  const hash = createHash('sha256');
  for (const part of parts) {
    const bytes = Buffer.isBuffer(part) ? part : Buffer.from(JSON.stringify(part) ?? 'undefined');
    hash.update(`${bytes.length}:`).update(bytes);
  }
  return hash.digest('hex');
}

/** A hash of a script and of every file of ours it imports, however far down. @param {URL | string} url */
export function codeHash(url, seen = new Map()) {
  const at = new URL(url);
  if (!seen.has(at.href)) {
    const text = readFileSync(at, 'utf8');
    seen.set(at.href, text);
    for (const [, path] of text.matchAll(/(?:from|import)\s*\(?\s*['"](\.[^'"]+)['"]/g)) codeHash(new URL(path, at), seen);
  }
  return hashOf([...seen].sort(([a], [b]) => (a < b ? -1 : 1)));
}

/** The kept answer for this key, or what `work` gives, which is then kept. The answer must be plain data. */
export function remember(key, work, folder = FOLDER) {
  if (process.env.CHECK_CACHE === 'off') return work();
  const file = new URL(key, folder);
  try {
    return deserialize(readFileSync(file)); // keeps Infinity, which JSON does not
  } catch (error) {
    if (error.code !== 'ENOENT') console.warn(`${file.pathname}: ${error.message}; worked out again`);
  }
  const answer = work();
  mkdirSync(folder, { recursive: true });
  const part = new URL(`${key}.${process.pid}.part`, folder);
  writeFileSync(part, serialize(answer));
  renameSync(part, file); // whole or not at all, with several checks running side by side
  return answer;
}
