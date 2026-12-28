// The heavy files' copy for the second host, Cloudflare Pages (src/fileHost.js), from the built site.
//   cd sim && node scripts/file-host.mjs [site folder] [host folder]      ../data/site into ../data/site_files unless named
// It holds what src/fileHost.js asks the host for, the models gzipped, and
// version.txt, by which the game knows that the two copies belong together. It has no page of its own.
import { constants, copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { promisify } from 'node:util';
import { gzip } from 'node:zlib';
import { HEAVY, ZIPPED } from '../src/fileHost.js';

// https://developers.cloudflare.com/pages/platform/limits/ (read 25 December 2026)
const MOST_FILES = 20_000;
const LARGEST_FILE = 25 * 1024 ** 2;
const AT_ONCE = 8;

/** Cloudflare's header file (https://developers.cloudflare.com/pages/configuration/headers/). */
export const HEADERS = `/*
  Access-Control-Allow-Origin: *
  X-Robots-Tag: noindex
  ! Cache-Control
  Cache-Control: public, max-age=600

/version.txt
  ! Cache-Control
  Cache-Control: no-store
`;

/** Without a page for missing files Cloudflare may answer with another page and call it found. */
const MISSING = '<!doctype html><title>Not found</title><p>There is no such file here.</p>\n';

/** Make the host's folder afresh. */
export async function makeHostFolder(site, out) {
  if (!existsSync(join(site, 'version.txt'))) throw new Error(`${site} is not a built site: it has no version.txt`);
  rmSync(out, { recursive: true, force: true });
  const target = (name) => {
    mkdirSync(dirname(join(out, name)), { recursive: true });
    return join(out, name);
  };
  const names = readdirSync(site, { recursive: true }).filter((name) => HEAVY.test(name));
  const queue = [...names];
  const work = async () => {
    for (let name = queue.pop(); name; name = queue.pop()) {
      if (ZIPPED.test(name)) writeFileSync(target(`${name}.gz`), await promisify(gzip)(readFileSync(join(site, name)), { level: 9 }));
      else copyFileSync(join(site, name), target(name), constants.COPYFILE_FICLONE);
    }
  };
  await Promise.all(Array.from({ length: AT_ONCE }, work));
  // For data/file_host_worker.js, which Cloudflare does not tell how long a film is.
  const films = names.filter((name) => name.endsWith('.mp4')).map((name) => [`/${name}`, statSync(join(site, name)).size]);
  writeFileSync(target('ui/sizes.json'), JSON.stringify(Object.fromEntries(films)));
  copyFileSync(join(site, 'version.txt'), target('version.txt'));
  writeFileSync(target('_headers'), HEADERS);
  writeFileSync(target('404.html'), MISSING);

  const sizes = readdirSync(out, { recursive: true }).map((name) => [name, statSync(join(out, name))]).filter(([, stat]) => stat.isFile());
  const tooLarge = sizes.filter(([, { size }]) => size > LARGEST_FILE).map(([name]) => name);
  if (tooLarge.length) throw new Error(`over Cloudflare Pages' 25 MiB a file: ${tooLarge.join(', ')}`);
  if (sizes.length > MOST_FILES) throw new Error(`${sizes.length} files, over Cloudflare Pages' ${MOST_FILES}`);
  return { files: sizes.length, bytes: sizes.reduce((sum, [, { size }]) => sum + size, 0) };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const data = resolve(dirname(fileURLToPath(import.meta.url)), '../../data');
  const [site = join(data, 'site'), out = join(data, 'site_files')] = process.argv.slice(2);
  const { files, bytes } = await makeHostFolder(resolve(site), resolve(out));
  console.log(`${files} files, ${(bytes / 1e6).toFixed(0)} MB, in ${out}`);
}
