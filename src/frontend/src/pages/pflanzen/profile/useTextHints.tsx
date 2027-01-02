import { useCallback, useMemo, useState, type ReactNode } from 'react';
import type { ConfirmedTextHint } from '@/api/types';
import TextHintsDialog from './TextHintsDialog';
import { textHintsOf } from './profileErrors';

interface Asked {
  hints: ConfirmedTextHint[];
  answer: (keep: boolean) => void;
}

interface TextHints {
  /**
   * Runs `send`, and when the server asks about texts of the profile, asks the person and sends the answer along.
   * `null`: they would rather change the texts, and nothing was saved.
   */
  askingAboutTexts: <T>(send: (confirmed: ConfirmedTextHint[]) => Promise<T>) => Promise<T | null>;
  /** To be rendered by whoever uses this. */
  dialog: ReactNode;
}

/** REQ-055 PS-SOC-072 — texts other people will read are asked about, never refused. */
export function useTextHints(): TextHints {
  const [asked, setAsked] = useState<Asked | null>(null);

  const askingAboutTexts = useCallback(
    async <T,>(send: (confirmed: ConfirmedTextHint[]) => Promise<T>): Promise<T | null> => {
      let confirmed: ConfirmedTextHint[] = [];
      for (;;) {
        try {
          return await send(confirmed);
        } catch (error) {
          const hints = textHintsOf(error);
          // An answer that changes nothing would ask for ever.
          if (hints === null || hints.length === 0) throw error;
          const keep = await new Promise<boolean>((answer) => setAsked({ hints, answer }));
          setAsked(null);
          if (!keep) return null;
          confirmed = hints;
        }
      }
    },
    [],
  );

  return useMemo(
    () => ({
      askingAboutTexts,
      dialog: (
        <TextHintsDialog
          hints={asked?.hints ?? null}
          onKeep={() => asked?.answer(true)}
          onChange={() => asked?.answer(false)}
        />
      ),
    }),
    [askingAboutTexts, asked],
  );
}
