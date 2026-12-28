// Whose work the game is and what its license allows. build-site.mjs puts it at the top of every page and script it
// publishes, and in licences.txt.
import { SITE } from './site-address.mjs';

export const OWNERSHIP = `© 2026 eddyzow. The game's own code is free software under the GNU Affero General Public License, version 3.
This does not cover the works listed in licences.txt or the open source libraries, which belong to their authors
and keep their own licenses, nor the map data, nor BART's names and train designs.`;

export const COPY_NOTICE = `BART Simulator (bartsim), ${SITE}

${OWNERSHIP}`;

/** A published file with the notice at its top, in a page after its character set, which has to come in the first 1024 bytes. @param {string} text @param {'.html' | '.js'} kind */
export const withNotice = (text, kind) =>
  kind === '.html' ? text.replace(/<meta charset="utf-8"\s*\/?>\n/i, (first) => `${first}<!--\n${COPY_NOTICE}\n-->\n`) : `/*!\n${COPY_NOTICE}\n*/\n${text}`;
