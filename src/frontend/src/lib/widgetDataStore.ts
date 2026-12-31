/**
 * What the self-loading dashboard widgets share (REQ-009 §1.8): instances that ask the same question share one
 * request, and after an action every instance on the page loads again.
 *
 * An answer lives as long as a widget shows it; coming back to the dashboard asks anew.
 */

export interface WidgetData<T> {
  data: T | null;
  error: unknown;
  loading: boolean;
}

interface Entry {
  state: WidgetData<unknown>;
  load: () => Promise<unknown>;
  listeners: Set<() => void>;
  /** Tells the newest request from one it has overtaken. */
  request: number;
}

const LOADING: WidgetData<unknown> = { data: null, error: null, loading: true };

const entries = new Map<string, Entry>();
let busyActions: ReadonlySet<string> = new Set();
const actionListeners = new Set<() => void>();

function publish(entry: Entry, state: WidgetData<unknown>) {
  entry.state = state;
  entry.listeners.forEach((listener) => listener());
}

async function request(entry: Entry): Promise<void> {
  entry.request += 1;
  const own = entry.request;
  try {
    const data = await entry.load();
    if (own === entry.request) publish(entry, { data, error: null, loading: false });
  } catch (error) {
    if (own === entry.request) publish(entry, { data: null, error, loading: false });
  }
}

/** Show `key`: the first widget loads it, the last one to leave drops it. */
export function subscribeWidgetData(key: string, load: () => Promise<unknown>, listener: () => void): () => void {
  let entry = entries.get(key);
  if (!entry) {
    entry = { state: LOADING, load, listeners: new Set(), request: 0 };
    entries.set(key, entry);
    void request(entry);
  }
  const shown = entry;
  shown.listeners.add(listener);
  return () => {
    shown.listeners.delete(listener);
    // Not at once: React may subscribe again in the same pass (Strict Mode, a changed grid).
    queueMicrotask(() => {
      if (shown.listeners.size === 0 && entries.get(key) === shown) entries.delete(key);
    });
  };
}

export function widgetDataSnapshot(key: string): WidgetData<unknown> {
  return entries.get(key)?.state ?? LOADING;
}

/** Load `key` again after a failure, showing that it loads. */
export function retryWidgetData(key: string): void {
  const entry = entries.get(key);
  if (!entry) return;
  publish(entry, LOADING);
  void request(entry);
}

/** Load everything that is shown again; what is there stays visible until the answer arrives. */
export async function refreshWidgetData(): Promise<void> {
  await Promise.all([...entries.values()].map(request));
}

export function subscribeWidgetActions(listener: () => void): () => void {
  actionListeners.add(listener);
  return () => actionListeners.delete(listener);
}

/** The ids of the running actions; a new set on every change. */
export function busyWidgetActions(): ReadonlySet<string> {
  return busyActions;
}

function setBusyActions(ids: Iterable<string>) {
  busyActions = new Set(ids);
  actionListeners.forEach((listener) => listener());
}

/** Run an action once at a time for the whole page, whichever instance asked. */
export async function runWidgetAction(id: string, action: () => Promise<void>): Promise<void> {
  if (busyActions.has(id)) return;
  setBusyActions([...busyActions, id]);
  try {
    await action();
  } finally {
    setBusyActions([...busyActions].filter((busy) => busy !== id));
  }
}
