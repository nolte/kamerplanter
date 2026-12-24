/**
 * The IndexedDB database of the plan cache (REQ-053 WP 9.2, GP-UX-024 part 1; UI-NFR-012 R-012/R-020).
 *
 * Dexie is the only module that imports `dexie`; `planCache.ts` loads this module with a dynamic
 * `import()`, so the library is its own chunk and never part of the garden-planner route budget.
 *
 * One record per cached answer. Every record carries `user_key` AND `tenant_key` (guardrail G-W9 a),
 * and its primary key starts with both: `{user_key}:{tenant_key}:{site_key}` for a plan and a bed
 * list, `{user_key}:{tenant_key}:{location_key}` for a bed summary and a field-mode bed sheet,
 * `{user_key}:{tenant_key}` for the site list. Logout, tenant switch and the kill switch delete
 * this database with every other one (`pwa/offlineData.ts`, `pwa/storageWipe.ts`); there is no
 * second clearing mechanism here.
 */
import Dexie, { type DexieOptions, type EntityTable } from 'dexie';
import { PLAN_CACHE_DB_NAME } from '@/pwa/storageWipe';

/** One cached API answer. `data` is the JSON body exactly as the server sent it. */
export interface CachedRecord {
  key: string;
  userKey: string;
  tenantKey: string;
  /** Epoch milliseconds of the successful online read that wrote the record. */
  cachedAt: number;
  data: unknown;
}

export type PlanCacheTable = 'plans' | 'bedLists' | 'siteLists' | 'bedSummaries' | 'bedSheets';

export class PlanCacheDatabase extends Dexie {
  plans!: EntityTable<CachedRecord, 'key'>;
  bedLists!: EntityTable<CachedRecord, 'key'>;
  siteLists!: EntityTable<CachedRecord, 'key'>;
  bedSummaries!: EntityTable<CachedRecord, 'key'>;
  bedSheets!: EntityTable<CachedRecord, 'key'>;

  constructor(options?: DexieOptions) {
    super(PLAN_CACHE_DB_NAME, options);
    this.version(1).stores({
      plans: 'key, cachedAt',
      bedLists: 'key, cachedAt',
      siteLists: 'key, cachedAt',
    });
    // The bed view and the field-mode bed sheet (WP 9.2 follow-up): same database, same clearing.
    this.version(2).stores({
      bedSummaries: 'key, cachedAt',
      bedSheets: 'key, cachedAt',
    });
  }
}

/**
 * The Web Lock every open of the plan cache runs under, in every document of the origin (#3082). Held from before the
 * native open until that request has settled; see {@link openPlanCacheDatabase}.
 */
export const PLAN_CACHE_OPEN_LOCK = 'kp-plan-cache-open';

/**
 * The BroadcastChannel that stands in for {@link PLAN_CACHE_OPEN_LOCK} where the document has no Web Locks API — an
 * insecure context, i.e. a deployment served over plain HTTP (#3082). See {@link openBehindChannel}.
 */
export const PLAN_CACHE_OPEN_CHANNEL = 'kp-plan-cache-open';

/** A native open request and the promise that resolves once it settled (`success` or `error`). */
type OpenRequests = Map<IDBOpenDBRequest, Promise<void>>;

let instance: PlanCacheDatabase | null = null;
/** The native open requests of {@link instance} — what a close must not leave behind (#3082). */
let openRequests: OpenRequests = new Map();
/** The native open requests of every instance, also after a close moved {@link openRequests} on. */
const requestsOf = new WeakMap<PlanCacheDatabase, OpenRequests>();

/**
 * The browser's `indexedDB`, with every `open` recorded in `requests`. Dexie keeps its open request to itself, and
 * `close()` cannot reach one still in flight: an upgrade that is running goes on, a queued open still connects
 * later (#3082). With the request at hand, {@link forgetPlanCacheConnection} can end both.
 */
function recordingFactory(native: IDBFactory, requests: OpenRequests): IDBFactory {
  const factory: Pick<IDBFactory, 'open' | 'deleteDatabase' | 'cmp'> & Partial<Pick<IDBFactory, 'databases'>> = {
    open: (name, version) => {
      const request = version === undefined ? native.open(name) : native.open(name, version);
      requests.set(
        request,
        new Promise<void>((resolve) => {
          const settled = () => {
            requests.delete(request);
            resolve();
          };
          request.addEventListener('success', settled);
          request.addEventListener('error', settled);
        }),
      );
      return request;
    },
    deleteDatabase: (name) => native.deleteDatabase(name),
    cmp: (first, second) => native.cmp(first, second),
  };
  // Only where the browser has it: without `databases`, Dexie would keep a names database of its own.
  if (typeof native.databases === 'function') factory.databases = () => native.databases();
  return factory as IDBFactory;
}

/**
 * End an open that has not settled (#3082). An upgrade still running is aborted now — a document entering the
 * back/forward cache with its version change transaction would hold every later open of the database, in every
 * document of the origin, until it is evicted. An open still queued cannot be cancelled (IndexedDB has no way),
 * so whatever it brings later is undone at once: an upgrade aborted, a connection closed.
 */
function abandon(request: IDBOpenDBRequest): void {
  const abortUpgrade = () => {
    try {
      request.transaction?.abort();
    } catch (error) {
      // Already committing or finished (InvalidStateError): nothing to abort; the connection is closed below or by
      // Dexie. An expected race, so a debug line and not an error report.
      console.debug('plan cache: upgrade no longer abortable', error);
    }
  };
  if (request.readyState === 'pending') abortUpgrade();
  request.addEventListener('upgradeneeded', abortUpgrade);
  // `close()` never throws; a connection that arrives after the close is let go at once.
  request.addEventListener('success', () => request.result.close());
}

/**
 * The one connection of this tab, or `null` once it was retired.
 *
 * Another connection deleting the database (a logout or tenant switch in this or another tab, the kill
 * switch) fires `versionchange`. Dexie's default closes and REOPENS on the next access, which would let
 * this tab — possibly still holding the previous account's token — write that account's rows into a
 * fresh database (#2789 review S2). So the handler closes for good (`disableAutoOpen: true`), returns
 * `false` to stop the default, and `onDeletedElsewhere` lets the plan cache decide whether to retire.
 */
export function planCacheDatabase(onDeletedElsewhere: () => void): PlanCacheDatabase {
  if (instance === null) {
    const requests: OpenRequests = new Map();
    const db = new PlanCacheDatabase(
      typeof indexedDB === 'undefined' ? undefined : { indexedDB: recordingFactory(indexedDB, requests) },
    );
    db.on('versionchange', () => {
      db.close({ disableAutoOpen: true });
      if (instance === db) instance = null;
      onDeletedElsewhere();
      return false;
    });
    instance = db;
    openRequests = requests;
    requestsOf.set(db, requests);
  }
  return instance;
}

/** Resolves once every native open `db` has issued so far has settled — never, in a frozen document. */
function nativeOpensSettled(db: PlanCacheDatabase): Promise<void> {
  return Promise.all([...(requestsOf.get(db)?.values() ?? [])]).then(() => undefined);
}

/**
 * The open of a document without the Web Locks API (#3082, nightlies 51003705324 and 51538541219). `navigator.locks`
 * exists only in a secure context, so over plain HTTP the lock of {@link openPlanCacheDatabase} never was there and a
 * document frozen with its upgrade pending held every later open as before.
 *
 * A BroadcastChannel does there what the lock does: Chrome evicts a back/forward-cached document as soon as a channel
 * it holds receives a message, and the eviction ends its upgrade (measured in Chrome 161 on an insecure origin: the
 * next document's open stays pending without the message and settles within milliseconds with it; holding the channel
 * alone changes nothing). So every document posts on {@link PLAN_CACHE_OPEN_CHANNEL} before it opens, and holds a
 * channel of that name — with a listener, a channel nobody listens on receives nothing — from before the native open
 * until that request settled. A document whose open settled holds no channel and is left alone; a live one ignores
 * the message.
 *
 * One limit remains: the message is posted once, before the open. A document of another tab that is still live at
 * that moment and freezes afterwards, with its upgrade pending, is not evicted by it; the waiting open stays queued
 * until the next document of the origin opens the cache and posts (not measured in a browser).
 *
 * Without BroadcastChannel as well, the database is opened as it is.
 */
function openBehindChannel(db: PlanCacheDatabase, open: () => Promise<boolean>): Promise<boolean> {
  if (typeof BroadcastChannel === 'undefined') return open();
  let channel: BroadcastChannel | undefined;
  try {
    channel = new BroadcastChannel(PLAN_CACHE_OPEN_CHANNEL);
    channel.onmessage = () => undefined;
    // Node's channel (unit tests) would keep the process alive while an open never settles; a browser has no `unref`.
    (channel as BroadcastChannel & { unref?: () => void }).unref?.();
    channel.postMessage('open');
  } catch (error) {
    // An opaque origin has no channels: no eviction, the cache itself still works.
    console.debug('plan cache: open channel not available', error);
    channel?.close();
    return open();
  }
  const held = channel;
  const opened = open();
  // Held until the browser answered every open of this connection — in a frozen document, until evicted.
  void opened.then(() => nativeOpensSettled(db)).then(() => held.close());
  return opened;
}

/**
 * Open `db` — the connection {@link planCacheDatabase} returned — under {@link PLAN_CACHE_OPEN_LOCK}; `true` once it
 * is open, `false` when it was not opened (`mayOpen()` refused when the lock came, `db` is no longer this tab's
 * connection, or the open failed or was cancelled by a close).
 *
 * Why the lock (#3082, nightlies 46708309238 and 47251017031): a document that enters the back/forward cache before
 * the browser delivered `upgradeneeded` to its open is frozen with the version change pending; no listener of it runs
 * again, so the abort {@link abandon} arms never comes, and every later open of the database in every document waits
 * behind it. IndexedDB has no way to cancel an open. Chrome evicts a back/forward-cached document that holds a Web
 * Lock as soon as another context requests that lock, and the eviction ends its upgrade. So the lock is held from
 * before the native open until that request settled — not until Dexie gave up on it: a close cancels Dexie's open at
 * once while the native request goes on — and every document asks for the lock before it opens. A live document holds
 * it only for the open itself.
 *
 * Where the document has no Web Locks API, {@link openBehindChannel} takes the lock's place.
 */
export function openPlanCacheDatabase(db: PlanCacheDatabase, mayOpen: () => boolean): Promise<boolean> {
  if (db.isOpen()) return Promise.resolve(instance === db);
  // Whether the connection is open decides, not how `open()` settled: Dexie rejects it also when the connection stands
  // and only a step after it failed (announcing a created database on its BroadcastChannel) — as its own auto-open
  // ignores that, so does this.
  const open = (): Promise<boolean> =>
    instance === db && mayOpen() ? db.open().then(() => db.isOpen(), () => db.isOpen()) : Promise.resolve(false);
  const locks = typeof navigator === 'undefined' ? undefined : navigator.locks;
  if (!locks || typeof locks.request !== 'function') return openBehindChannel(db, open);
  return new Promise<boolean>((resolve) => {
    try {
      locks
        .request(PLAN_CACHE_OPEN_LOCK, async () => {
          resolve(await open());
          // Held until the browser answered every open of this connection — in a frozen document, until evicted.
          await nativeOpensSettled(db);
        })
        .catch((error: unknown) => {
          // The lock was refused (an opaque origin) or the request was dropped: no cache, as without IndexedDB.
          console.debug('plan cache: open lock not granted', error);
          resolve(false);
        });
    } catch (error) {
      console.debug('plan cache: open lock not available', error);
      resolve(false);
    }
  });
}

/**
 * Close this tab's connection for good, including an open still in flight; the next {@link planCacheDatabase}
 * call opens a new one.
 */
export function forgetPlanCacheConnection(): void {
  openRequests.forEach((_, request) => abandon(request));
  openRequests = new Map();
  instance?.close({ disableAutoOpen: true });
  instance = null;
}
