import { afterEach, describe, expect, it, vi } from 'vitest';
import { copyText } from '@/utils/copyText';

/** F-43 — a garden on plain http has no `navigator.clipboard`; its link is copied all the same. */

const clipboard = (value: unknown) =>
  Object.defineProperty(navigator, 'clipboard', { configurable: true, value });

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
    document.execCommand = vi.fn(() => {
      const field = document.activeElement as HTMLTextAreaElement;
      selected = field.value.slice(field.selectionStart, field.selectionEnd);
      inside = field.closest('[role="dialog"]') !== null;
      return true;
    });
    expect(await copyText('https://x')).toBe(true);
    expect([selected, inside]).toEqual(['https://x', true]);
    expect(document.querySelector('textarea')).toBeNull();
    expect(button).toHaveFocus();
  });

  it('says when nothing was copied', async () => {
    clipboard(undefined);
    document.execCommand = vi.fn(() => false);
    expect(await copyText('https://x')).toBe(false);
  });
});
