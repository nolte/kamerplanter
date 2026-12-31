/**
 * Which text reads on a painted surface. Its own module, not part of `domainColors.ts`: the theme imports that one, so
 * it is in the initial bundle, while only the calendar and the gantt charts need this.
 */
import { getContrastRatio } from '@mui/material/styles';

function rgb(color: string): [number, number, number] {
  const hex = color.trim().match(/^#([0-9a-f]{3}|[0-9a-f]{6})$/i);
  if (hex) {
    const digits = hex[1].length === 3 ? [...hex[1]].map((d) => d + d).join('') : hex[1];
    const n = parseInt(digits, 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  const fn = color.trim().match(/^rgba?\(([^)]+)\)$/i);
  if (fn) {
    const [r, g, b] = fn[1].split(/[,\s/]+/).filter(Boolean).map(Number);
    if ([r, g, b].every(Number.isFinite)) return [r, g, b];
  }
  throw new Error(`unsupported colour ${color}`);
}

/**
 * The surface a colour paints when drawn at `opacity` over `surface` (alpha compositing, the way the browser
 * does it — MUI's `getContrastRatio` ignores alpha).
 */
export function paintedOver(color: string, opacity: number, surface: string): string {
  const [cr, cg, cb] = rgb(color);
  const [sr, sg, sb] = rgb(surface);
  const mix = (c: number, s: number) => Math.round(c * opacity + s * (1 - opacity));
  return `rgb(${mix(cr, sr)}, ${mix(cg, sg)}, ${mix(cb, sb)})`;
}

/**
 * Black or white — whichever reads better on `background` (WCAG contrast, the higher of the two). With
 * `opacity` < 1 the background is first composited over `surface` (default: the theme-independent white).
 * An unparseable colour falls back to black.
 */
export function readableTextOn(background: string, opacity = 1, surface = '#ffffff'): '#000000' | '#ffffff' {
  let painted: string;
  try {
    painted = opacity >= 1 ? background : paintedOver(background, opacity, surface);
    rgb(painted);
  } catch {
    return '#000000';
  }
  return getContrastRatio('#000000', painted) >= getContrastRatio('#ffffff', painted) ? '#000000' : '#ffffff';
}
