// fetch() for the sim's own files, by their path from the site root.
import { assetUrl } from './assetUrl.js';

const LISTS = /\/(models|landmarks)\.json$/;

/** @param {string} url such as '/sf/models.json' @returns {Promise<Response>} once the whole file is in */
export async function fetchAsset(url) {
  // The lists of files are asked after each time: one kept from before a push names files that are gone.
  const response = await fetch(assetUrl(url), { cache: LISTS.test(url) ? 'no-cache' : 'default' });
  if (!response.ok) return response;
  return new Response(await response.arrayBuffer(), { status: response.status, headers: response.headers });
}
