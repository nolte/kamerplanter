import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useAppSelector } from '@/store/hooks';
import type { DashboardLayout } from '@/api/types';

interface SessionInput {
  /** The stored layout of the shown view: what a session starts from. */
  layout: DashboardLayout;
  /** Which view is shown, `null` while there is none. */
  viewKey: string | null;
  /** The address the page is open at. */
  place: string;
  isPhone: boolean;
  /** A dialog that stages into the working copy is open. */
  staging: boolean;
  save: (layout: DashboardLayout) => Promise<void>;
}

/**
 * REQ-045 §3.8 — an edit session on the dashboard page: the working copy, its unsaved state and how it ends.
 *
 * It belongs to the view it started on. Its working copy is never saved into another one: "Save" would name that
 * view's current revision, so no conflict would stop it.
 */
export function useDashboardEditSession({ layout, viewKey, place, isPhone, staging, save: store }: SessionInput) {
  const [editing, setEditing] = useState(false);
  const [working, setWorking] = useState<DashboardLayout | null>(null);
  // Whether the working copy differs from what `enter` cloned.
  const [dirty, setDirty] = useState(false);
  // #3371 — the write of "Save" is in flight / the last one failed.
  const [saving, setSaving] = useState(false);
  const [saveFailed, setSaveFailed] = useState<'failed' | 'conflict' | null>(null);
  // The state above arrives a render late; the ref stops a second "Save" at once.
  const savingRef = useRef(false);
  // Unsaved changes were dropped, unasked, because of this.
  const [ended, setEnded] = useState<'garden' | 'view' | null>(null);

  const slug = useAppSelector((s) => s.tenants.activeTenant?.slug);
  const [shown, setShown] = useState({ viewKey, place, garden: slug });
  // No garden is active for a moment while a refused one is re-picked.
  const garden = slug ?? shown.garden;
  const now = useRef({ viewKey, garden });
  useEffect(() => {
    now.current = { viewKey, garden };
  }, [viewKey, garden]);

  const end = useCallback(() => {
    setEditing(false);
    setWorking(null);
    setDirty(false);
    setSaveFailed(null);
  }, []);

  // #3360 — an edit session that is open when the viewport drops below 600px
  // (a rotated phone, a narrowed window). Without unsaved changes it simply
  // ends, here during render, so no frame shows an edit surface on a phone.
  // With unsaved changes it is *paused* instead: the working copy stays, the
  // grid falls back to the read-only preview of it, and Save / Cancel remain —
  // the user decides, nothing is written or dropped on their behalf. An open
  // dialog keeps the session too: its Save stages into the working copy, and
  // must not turn into an immediate write because the window shrank.
  if (editing && isPhone && !dirty && !staging) end();

  // REQ-045 §3.8 — the session ends, here during render, when the user went to another address (they were asked) or
  // when another view is shown at the same one: the garden changed, or the view was deleted elsewhere. After a garden
  // change that waits for the next view, whose loading it survives with "Save" switched off. A write already on its
  // way is reported by `save`.
  const gardenChanged = shown.garden !== undefined && garden !== shown.garden;
  const left = place !== shown.place && !gardenChanged;
  if (left || (viewKey !== null && viewKey !== shown.viewKey)) {
    setShown({ viewKey, place, garden });
    if (editing) {
      end();
      if (dirty && !saving && !left) setEnded(gardenChanged ? 'garden' : 'view');
    }
  } else if (shown.garden === undefined && garden !== undefined) {
    setShown({ ...shown, garden });
  }

  const enter = useCallback(() => {
    setWorking(structuredClone(layout));
    setDirty(false);
    setSaveFailed(null);
    setEnded(null);
    setEditing(true);
  }, [layout]);

  // UI-NFR-008 R-009 (#3371) — the session ends, and the unsaved-changes guard
  // lets go, only once the layout is stored. A failed write keeps the working
  // copy and the dirty state and says so; the store has rolled its optimistic
  // value back by then. After a conflict it holds the version saved elsewhere:
  // saving again replaces that one, and the button says so (REQ-045 §3.2).
  const save = useCallback(async () => {
    if (savingRef.current) return;
    if (!working) {
      end();
      return;
    }
    const started = now.current;
    savingRef.current = true;
    setSaving(true);
    setSaveFailed(null);
    try {
      await store(working);
      end();
    } catch (error) {
      if (now.current.viewKey === null && (error === 'gone' || error === 'otherDashboard')) return; // The page says that the view is gone.
      if (now.current.viewKey !== started.viewKey && now.current.viewKey !== null) {
        setEnded(now.current.garden !== started.garden ? 'garden' : 'view');
      } else setSaveFailed(error === 'conflict' ? 'conflict' : 'failed');
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
  }, [working, store, end]);

  /** Whether the change was taken: the copy being written is the one the session ends with. */
  const change = useCallback(
    (next: DashboardLayout): boolean => {
      // A change made while "Save" is in flight would be dropped with the session, unasked.
      if (savingRef.current) return false;
      // "Larger" at the maximum size, "Smaller" at the minimum and a config dialog
      // saved unchanged produce the layout the session already holds: no change,
      // nothing to announce, nothing to ask about when leaving (#3371).
      if (JSON.stringify(next) === JSON.stringify(working ?? layout)) return false;
      setWorking(next);
      setDirty(true);
      return true;
    },
    [working, layout],
  );

  return useMemo(
    () => ({
      editing,
      working,
      dirty,
      saving,
      saveFailed,
      ended,
      /** The garden the page shows, also while none is active for a moment. */
      garden,
      enter,
      cancel: end,
      save,
      change,
      dismissEnded: () => setEnded(null),
      isSaving: () => savingRef.current,
    }),
    [editing, working, dirty, saving, saveFailed, ended, garden, enter, end, save, change],
  );
}
