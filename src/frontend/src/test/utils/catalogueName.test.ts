import { describe, expect, it } from 'vitest';
import { CATALOGUE_NAME_MAX, comparedName, copyName } from '@/utils/catalogueName';

describe('copyName — F-55', () => {
  it('counts on from the copies there are, whatever their letter case', () => {
    const named = (...names: string[]) => names.map((name) => ({ name }));

    expect(copyName('Basis', 'Kopie', named('Basis'))).toBe('Basis (Kopie)');
    expect(copyName('Basis', 'Kopie', named(' BASIS (KOPIE) ', 'basis (kopie 2)'))).toBe('Basis (Kopie 3)');
  });

  it('stays within the length a name may have, number included', () => {
    const long = 'x'.repeat(CATALOGUE_NAME_MAX);
    const first = copyName(long, 'Kopie', []);
    const second = copyName(long, 'Kopie', [{ name: first }]);

    expect(first).toMatch(/^x+ \(Kopie\)$/);
    expect(second).toMatch(/^x+ \(Kopie 2\)$/);
    expect([first.length, second.length]).toEqual([CATALOGUE_NAME_MAX, CATALOGUE_NAME_MAX]);
  });

  it('never cuts a character in half', () => {
    for (let letters = CATALOGUE_NAME_MAX - 14; letters <= CATALOGUE_NAME_MAX; letters += 1) {
      const copy = copyName('x'.repeat(letters) + '🌱🌱', 'Kopie', []);
      // encodeURIComponent throws on half a character.
      expect(() => encodeURIComponent(copy), String(letters)).not.toThrow();
      expect(copy.length).toBeLessThanOrEqual(CATALOGUE_NAME_MAX);
    }
  });

  it('compares names as the backend does', () => {
    expect(comparedName(' Ka\u0308fer ')).toBe(comparedName('K\u00c4FER'));
  });
});
