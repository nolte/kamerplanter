import { useEffect } from 'react';

/**
 * Title of a public page, and whether search engines may list it. Until that is known (`null`) the document keeps what
 * it came with (`listedDocument.ts`). Then this corrects it, e.g. for an address somebody put together.
 */
export function usePublicPageHead(title: string, indexable: boolean | null): void {
  useEffect(() => {
    document.title = title;
  }, [title]);
  useEffect(() => {
    if (indexable === null) return;
    document
      .querySelector('meta[name="robots"]')
      ?.setAttribute('content', indexable ? 'all' : 'noindex');
  }, [indexable]);
}
