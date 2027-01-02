/**
 * `public.html` for a profile its garden opened to search engines (F-43, REQ-055 §9.2 `allow_indexing`).
 *
 * The document is a file: it knows no profile, so it says `noindex`, and what a script changes later is not read by
 * every search engine. The build therefore writes it a second time without that line. The backend leads to it
 * (`?app=listed`) for such a profile only; every other way ends at the document that keeps search engines away.
 */
export const LISTED_DOCUMENT = 'public-listed.html';

const KEEPS_AWAY = /<meta name="robots" content="noindex"\s*\/?>/g;

/** The document without the line. Throws when it is not there exactly once: the copy would then say anything. */
export function listedDocument(html: string): string {
  const found = html.match(KEEPS_AWAY)?.length ?? 0;
  if (found !== 1)
    throw new Error(`public.html has ${found} lines for search engines, expected one`);
  return html.replace(KEEPS_AWAY, '<meta name="robots" content="all" />');
}
