/**
 * Addresses that name a garden: `/t/{slug}/{path}` (#3518, REQ-032 §2.7, REQ-033 §2.6).
 *
 * The app itself keeps the garden out of its addresses and takes it from the garden switcher. A link from
 * outside - a printed label, an answer of an MCP tool - cannot do that, so it puts the garden in front of the
 * path. `GardenLinkPage` selects the garden and passes on to the path computed here.
 */

import { toSameOriginAppPath } from '@/utils/sameOriginPath';

/**
 * Printed addresses whose path is not the path of the page. Labels hang in gardens for years: an entry is never
 * removed. `tests/unit/guards/test_printed_addresses_reach_a_page.py` (backend) reads this table.
 */
const PRINTED_PATHS: Readonly<Record<string, string>> = {
  '/plants/': '/pflanzen/plant-instances/',
};

/** Whether *path* names a garden again, also percent-encoded (the router matches the decoded path). */
function namesAGarden(path: string): boolean {
  try {
    return decodeURIComponent(path).split('/')[1]?.toLowerCase() === 't';
  } catch {
    return true; // not decodable: no address of this app
  }
}

/**
 * The app path behind a garden address, with its query and fragment, or `null` when there is none to follow: another
 * host (`/t/a//evil.example`), a backslash, or a second garden (`/t/a/t/b`, which would ask twice).
 */
export function gardenLinkTarget(location: { pathname: string; search: string; hash: string }): string | null {
  const rest = location.pathname.replace(/^\/t\/[^/]*/i, '');
  const path = toSameOriginAppPath(rest === '' || rest === '/' ? '/dashboard' : rest);
  if (path === null || namesAGarden(path)) return null;

  const printed = Object.keys(PRINTED_PATHS).find((prefix) => path.startsWith(prefix));
  const page = printed ? `${PRINTED_PATHS[printed]}${path.slice(printed.length)}` : path;
  return `${page}${location.search}${location.hash}`;
}
