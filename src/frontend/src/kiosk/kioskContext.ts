import { createContext } from 'react';

/**
 * UI-NFR-019 — global kiosk-mode state (R-001). Owns the ``isKiosk`` and
 * ``highContrast`` flags, persists them (localStorage always; server in Full
 * mode, R-002) and drives the touch/high-contrast theme selection in
 * `ThemeContext` — all without a page reload (R-004).
 */
export interface KioskContextValue {
  isKiosk: boolean;
  highContrast: boolean;
  enableKiosk: () => void;
  disableKiosk: () => void;
  toggleKiosk: () => void;
  setHighContrast: (enabled: boolean) => void;
}

/**
 * Optional context: `ThemeContext` reads it defensively so components
 * (and tests) rendered without a `KioskProvider` simply fall back to the
 * standard light/dark theme.
 */
export const KioskContext = createContext<KioskContextValue | undefined>(undefined);
