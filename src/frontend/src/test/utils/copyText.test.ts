import { afterEach, describe, expect, it, vi } from 'vitest';
import { copyText } from '@/utils/copyText';

/** F-43 — a garden on plain http has no `navigator.clipboard`; its link is copied all the same. */

const clipboard = (value: unknown) =>
  Object.defineProperty(navigator, 'clipboard', { configurable: true, value });

/** What a browser does: it asks the page for the data. Returns what ends up on the clipboard. */
const browserCopies = (look: () => void = () => {}) => {
  const copied: string[] = [];
  document.execCommand = vi.fn(() => {
    look();
    const event = new Event('copy', { bubbles: true, cancelable: true });
    Object.defineProperty(event, 'clipboardData', {
      value: { setData: (_type: string, data: string) => copied.push(data) },
    });
    (document.activeElement ?? document.body).dispatchEvent(event);
    return true;
  });
  return copied;
};

afterEach(() => {
  document.body.innerHTML = '';
  vi.restoreAllMocks();
});

describe('copyText', () => {
  it('uses the clipboard of the browser', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    clipboard({ writeText });
    document.execCommand = vi.fn();
    expect(await copyText('https://x')).toBe(true);
    expect(writeText).toHaveBeenCalledWith('https://x');
    expect(document.execCommand).not.toHaveBeenCalled();
  });

  it.each([
    ['there is none', undefined],
    ['it refuses', { writeText: () => Promise.reject(new DOMException('', 'NotAllowedError')) }],
  ])('selects the text instead when %s', async (_, value) => {
    clipboard(value);
    document.body.innerHTML = '<div role="dialog"><button>Kopieren</button></div>';
    const button = document.querySelector('button')!;
    button.focus();
    let selected = '';
    let inside = false;
    const copied = browserCopies(() => {
      const field = document.activeElement as HTMLTextAreaElement;
      selected = field.value.slice(field.selectionStart, field.selectionEnd);
      inside = field.closest('[role="dialog"]') !== null;
    });
    expect(await copyText('https://x')).toBe(true);
    expect(copied).toEqual(['https://x']);
    expect([selected, inside]).toEqual(['https://x', true]);
    expect(document.querySelector('textarea')).toBeNull();
    expect(button).toHaveFocus();
  });

  it('copies out of a dialog that lost the focus while it saved', async () => {
    clipboard(undefined);
    document.body.innerHTML = '<div role="dialog"><button disabled>Ja, ok</button></div>';
    expect(document.activeElement).toBe(document.body);
    let inside = false;
    const copied = browserCopies(() => {
      inside = document.activeElement?.closest('[role="dialog"]') !== null;
    });
    expect(await copyText('https://x')).toBe(true);
    expect([copied, inside]).toEqual([['https://x'], true]);
  });

  it.each([
    ['the browser refuses', false],
    ['it says so, but asked for no text', true],
  ])('says when nothing was copied: %s', async (_, answer) => {
    clipboard(undefined);
    document.execCommand = vi.fn(() => answer);
    expect(await copyText('https://x')).toBe(false);
  });
});
