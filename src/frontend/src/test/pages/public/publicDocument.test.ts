import { afterEach, describe, expect, it, vi } from 'vitest';
import html from '../../../../public.html?raw';
import { listedDocument } from '@/pages/public/listedDocument';

/** F-42 — `public.html` itself: what is there when no script runs or arrives, and what it leaves in the browser. */

const page = () => new DOMParser().parseFromString(html, 'text/html');

describe('without the scripts of the page', () => {
  it.each([
    ['de', 'JavaScript'],
    ['en', 'JavaScript'],
  ])('tells what to do (%s), in the place the app takes over', (language, word) => {
    const text = page().querySelector(`#root [lang="${language}"]`)?.textContent ?? '';
    expect(text).toContain(word);
    expect(text).toMatch(/\bneu\b|reload/i);
    expect(text).not.toMatch(/Profil gibt|does not exist|exist|öffentlich|public/i);
  });

  it('shows the text at once without JavaScript, and after a while when the scripts do not come', () => {
    const text = page().querySelector('#root > *');
    expect(text?.className).toBe('without-scripts');
    const [styles, atOnce] = [
      page().querySelector('head > style')?.textContent,
      page().querySelector('head > noscript')?.textContent,
    ];
    expect(styles).toMatch(
      /\.without-scripts \{[^}]*visibility: hidden;[^}]*animation: [^;]*\b\d+s\b[^;]*forwards;/,
    );
    expect(atOnce).toMatch(/\.without-scripts \{[^}]*visibility: visible;[^}]*animation: none;/);
  });
});

describe('search engines that run no script', () => {
  const robots = (text: string) =>
    [...new DOMParser().parseFromString(text, 'text/html').querySelectorAll('meta[name="robots"]')].map(
      (meta) => meta.getAttribute('content'),
    );

  it('are kept away by the page itself, and let in by the copy for opened profiles', () => {
    expect(robots(html)).toEqual(['noindex']);
    expect(robots(listedDocument(html))).toEqual(['all']);
  });

  it('finds the line as the build writes it, and stops the build without it', () => {
    expect(robots(listedDocument('<meta name="robots" content="noindex">'))).toEqual(['all']);
    expect(() => listedDocument('<head></head>')).toThrow(/expected one/);
  });
});

describe('the language', () => {
  afterEach(() => {
    window.history.replaceState(null, '', '/');
    localStorage.clear();
    vi.resetModules();
  });

  it.each([
    ['/p/mona', null],
    ['/dashboard', 'en'],
  ])('found for %s is kept in the browser as %s', async (path, kept) => {
    localStorage.clear();
    window.history.replaceState(null, '', path);
    vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['en-GB']);
    vi.resetModules();
    const { default: fresh } = await import('@/i18n');
    expect(fresh.language).toMatch(/^en/);
    expect(localStorage.getItem('kamerplanter-lang')?.slice(0, 2) ?? null).toBe(kept);
  });
});
