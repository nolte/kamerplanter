import { useEffect } from 'react';

/** Title of a public page, and whether search engines may list it: `public.html` says no until its garden says yes. */
export function usePublicPageHead(title: string, indexable: boolean): void {
  useEffect(() => {
    document.title = title;
  }, [title]);
  useEffect(() => {
    document
      .querySelector('meta[name="robots"]')
      ?.setAttribute('content', indexable ? 'all' : 'noindex');
  }, [indexable]);
}
