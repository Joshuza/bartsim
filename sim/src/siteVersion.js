// Whether a new version has been put online since this page was opened. Its models may have other names, so what this
// page still asks for may be gone. The publishing script writes version.txt; the development server has none.
import { assetUrl } from './assetUrl.js';

const read = async () => {
  if (!import.meta.env?.PROD) return null;
  const response = await fetch(assetUrl('/version.txt'), { cache: 'no-cache' }).catch(() => null);
  return response?.ok ? response.text().catch(() => null) : null;
};
let opened = Promise.resolve(null);

/** Remember the version online now. */
export const noteVersion = () => void (opened = read());

export async function newVersionOut() {
  const [then, now] = [await opened, await read()];
  return Boolean(then && now && then !== now);
}
