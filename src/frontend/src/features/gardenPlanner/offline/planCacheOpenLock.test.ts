import 'fake-indexeddb/auto';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { PLAN_CACHE_DB_NAME } from '@/pwa/storageWipe';
import { createFakeLockManager, installFakeLocks, type FakeLockManager } from '@/test/webLocksFake';
import { planEntry, readCached, resetPlanCacheForTests, writeCached, type CacheScope } from './planCache';

/**
 * #3082, nightlies 46708309238 (2026-12-01) and 47251017031 (2026-12-04): the `/login` document issued its first open
 * of `kp-plan-cache` (an upgrade 0 -> 20, the login wiped the database) and entered the back/forward cache 18 ms and
 * 4 ms later — before `upgradeneeded` was delivered. A frozen document runs no event listener, so the abort that
 * `pagehide` arms for the coming upgrade never runs: the version change stays open in the frozen document and every
 * later open of the database, in every document of the origin, waits behind it until Chrome evicts the entry.
 *
 * IndexedDB cannot cancel an open, and nothing in the frozen document runs again. What ends it is the browser:
 * Chrome evicts a back/forward-cached document that holds a Web Lock as soon as another context requests that lock
 * (`RenderFrameHostImpl::OnLockContention`, `kWebLocksContention`), and the eviction aborts its upgrade. So every
 * open of the plan cache runs under the lock `kp-plan-cache-open`, held until the native open request has settled
 * — not only until Dexie gave up on it — and every document asks for that lock before it opens.
 *
 * The frozen document is modelled by an open request whose events are never delivered; the eviction itself is
 * browser behaviour and not reproduced here (see `webLocksFake.ts`).
 */

const OPEN_LOCK = 'kp-plan-cache-open';
const OPEN_CHANNEL = 'kp-plan-cache-open';
const ALICE: CacheScope = { userKey: 'alice', tenantKey: 'tenant_a' };
const PLAN = { site: { key: 'site_1', name: 'Garten' }, locations: [] };

let locks: FakeLockManager;
let restoreLocks: () => void;
/** Every native open of the plan cache, in order. */
let opens: IDBOpenDBRequest[] = [];
/** What the mocked `indexedDB.open` hands out for the plan cache; replaced per test. */
let openPlanCache: (name: string, version?: number) => IDBOpenDBRequest;

function settle(ms = 50): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function deleteDatabase(): Promise<string> {
  return new Promise((resolve) => {
    const request = indexedDB.deleteDatabase(PLAN_CACHE_DB_NAME);
    request.onsuccess = () => resolve('success');
    request.onerror = () => resolve('error');
    request.onblocked = () => resolve('blocked');
  });
}

function hidePage(): void {
  const event = new Event('pagehide') as Event & { persisted: boolean };
  Object.defineProperty(event, 'persisted', { value: true });
  window.dispatchEvent(event);
}

/** The page comes back from the back/forward cache (`persisted`: Dexie reopens its BroadcastChannel). */
function showPage(): void {
  const event = new Event('pageshow') as Event & { persisted: boolean };
  Object.defineProperty(event, 'persisted', { value: true });
  window.dispatchEvent(event);
}

/**
 * An open request of a document that froze before the browser answered it: `pending` for good, no event is ever
 * delivered — what the nightly's `/login` document left behind (`d2 #3 … open (version 20)`, no `upgradeneeded`, no
 * `success`, then `pagehide persisted`).
 */
function frozenOpenRequest(): IDBOpenDBRequest {
  return Object.assign(new EventTarget(), {
    readyState: 'pending',
    result: undefined,
    error: null,
    source: null,
    transaction: null,
    onsuccess: null,
    onerror: null,
    onblocked: null,
    onupgradeneeded: null,
  }) as unknown as IDBOpenDBRequest;
}

beforeEach(async () => {
  resetPlanCacheForTests();
  await deleteDatabase();
  locks = createFakeLockManager();
  restoreLocks = installFakeLocks(locks);
  opens = [];
  const nativeOpen = indexedDB.open.bind(indexedDB);
  openPlanCache = (name, version) => (version === undefined ? nativeOpen(name) : nativeOpen(name, version));
  vi.spyOn(indexedDB, 'open').mockImplementation((name: string, version?: number) => {
    if (name !== PLAN_CACHE_DB_NAME) return version === undefined ? nativeOpen(name) : nativeOpen(name, version);
    const request = openPlanCache(name, version);
    opens.push(request);
    return request;
  });
});

afterEach(async () => {
  vi.restoreAllMocks();
  showPage();
  resetPlanCacheForTests();
  restoreLocks();
  await deleteDatabase();
});

describe('every open of the plan cache runs under the open lock (#3082)', () => {
  it('a page hidden before its open was answered keeps holding the lock, so the next document evicts it', async () => {
    const issued = new Promise<void>((resolve) => {
      openPlanCache = () => {
        resolve();
        return frozenOpenRequest();
      };
    });

    const write = writeCached(planEntry(ALICE, 'site_1'), PLAN, Date.now());
    await issued;
    // The navigation to the plan: the page is hidden while its open waits for the browser.
    hidePage();
    await write;
    await settle();

    expect(opens).toHaveLength(1);
    // Still held: the next document's request for the lock is the contention that makes Chrome evict this one.
    expect(locks.heldNames()).toContain(OPEN_LOCK);
    expect(await locks.request(OPEN_LOCK, { ifAvailable: true }, (lock) => lock)).toBeNull();
  });

  it('the next document asks for the lock before it opens, and opens once the lock is free', async () => {
    // A frozen document of the origin holds the lock (and the open queue behind it).
    let releaseFrozen: () => void = () => undefined;
    const frozenHolds = new Promise<void>((resolve) => {
      void locks.request(OPEN_LOCK, () => {
        resolve();
        return new Promise<void>((release) => {
          releaseFrozen = release;
        });
      });
    });
    await frozenHolds;

    const read = readCached(planEntry(ALICE, 'site_1'));
    await settle();
    // Nothing is queued behind the frozen document's open: this document waits for the lock instead.
    expect(opens).toHaveLength(0);
    expect((await locks.query()).pending?.map((lock) => lock.name)).toContain(OPEN_LOCK);

    // Chrome evicts the frozen holder; its lock is released.
    releaseFrozen();
    expect(await read).toBeNull();
    expect(opens).toHaveLength(1);
    await writeCached(planEntry(ALICE, 'site_1'), PLAN, Date.now());
    expect(await readCached(planEntry(ALICE, 'site_1'))).toMatchObject({ data: PLAN });
  });

  it('holds the lock while the native open runs and releases it once the connection is open', async () => {
    const heldWhileOpening: string[][] = [];
    const nativeOpen = openPlanCache;
    openPlanCache = (name, version) => {
      heldWhileOpening.push(locks.heldNames());
      return nativeOpen(name, version);
    };

    await writeCached(planEntry(ALICE, 'site_1'), PLAN, Date.now());

    expect(heldWhileOpening).toEqual([[OPEN_LOCK]]);
    await settle();
    expect(locks.heldNames()).toEqual([]);
    // One connection for the page: the next access does not open again.
    expect(await readCached(planEntry(ALICE, 'site_1'))).toMatchObject({ data: PLAN });
    expect(opens).toHaveLength(1);
  });

  it('a live page releases the lock once the open it abandoned comes through', async () => {
    // Another document holds an old connection; a deletion waits for it, this page's open waits behind the deletion.
    const other = await new Promise<IDBDatabase>((resolve) => {
      const request = indexedDB.open(PLAN_CACHE_DB_NAME, 20);
      request.onupgradeneeded = () => request.result.createObjectStore('plans');
      request.onsuccess = () => resolve(request.result);
    });
    opens = [];
    expect(await deleteDatabase()).toBe('blocked');

    try {
      const write = writeCached(planEntry(ALICE, 'site_1'), PLAN, Date.now());
      await settle();
      expect(opens).toHaveLength(1);
      hidePage();
      await write;
      expect(locks.heldNames()).toContain(OPEN_LOCK);
    } finally {
      // The other document lets go: the deletion runs, the queued open comes through and is undone at once.
      other.close();
    }
    await settle(100);
    expect(opens[0].readyState).toBe('done');
    expect(locks.heldNames()).toEqual([]);
  });

  it('opens without a lock where the browser has no Web Locks API', async () => {
    restoreLocks();
    restoreLocks = () => undefined;
    expect('locks' in navigator).toBe(false);

    await writeCached(planEntry(ALICE, 'site_1'), PLAN, Date.now());
    expect(await readCached(planEntry(ALICE, 'site_1'))).toMatchObject({ data: PLAN });
  });
});

/**
 * A BroadcastChannel for tests: same-name channels of the "origin" deliver to each other synchronously, never to the
 * sender. What it does NOT model is the browser's side: Chrome evicts a back/forward-cached document as soon as a
 * channel it holds receives a message.
 */
class FakeBroadcastChannel {
  static all: FakeBroadcastChannel[] = [];
  static posts: string[] = [];
  closed = false;
  onmessage: ((event: MessageEvent) => void) | null = null;
  received: unknown[] = [];

  constructor(readonly name: string) {
    FakeBroadcastChannel.all.push(this);
  }

  postMessage(data: unknown): void {
    FakeBroadcastChannel.posts.push(this.name);
    FakeBroadcastChannel.all
      .filter((other) => other !== this && !other.closed && other.name === this.name)
      .forEach((other) => {
        // A channel nobody listens on receives nothing.
        if (other.onmessage === null) return;
        other.received.push(data);
        other.onmessage({ data } as MessageEvent);
      });
  }

  close(): void {
    this.closed = true;
  }

  static held(name: string): FakeBroadcastChannel[] {
    return FakeBroadcastChannel.all.filter((channel) => channel.name === name && !channel.closed);
  }
}

/**
 * Nightlies 51003705324 (2026-12-22, TC-053-088) and 51538541219 (2026-12-24, TC-053-089): the same frozen `/login`
 * open as above, after the lock had been merged — the E2E origin is plain HTTP, an insecure context, and
 * `navigator.locks` does not exist there. So the lock never was requested and the plan document's open queued behind
 * the frozen upgrade as before. Where there are no Web Locks, a BroadcastChannel takes the lock's place: Chrome
 * evicts a back/forward-cached document when a channel it holds receives a message.
 */
describe('without Web Locks, every open of the plan cache runs behind the open channel (#3082)', () => {
  beforeEach(() => {
    restoreLocks();
    restoreLocks = () => undefined;
    expect('locks' in navigator).toBe(false);
    FakeBroadcastChannel.all = [];
    FakeBroadcastChannel.posts = [];
    vi.stubGlobal('BroadcastChannel', FakeBroadcastChannel);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('a page hidden before its open was answered keeps holding the channel, so the next document evicts it', async () => {
    const issued = new Promise<void>((resolve) => {
      openPlanCache = () => {
        resolve();
        return frozenOpenRequest();
      };
    });

    const write = writeCached(planEntry(ALICE, 'site_1'), PLAN, Date.now());
    await issued;
    hidePage();
    await write;
    await settle();

    expect(opens).toHaveLength(1);
    const held = FakeBroadcastChannel.held(OPEN_CHANNEL);
    expect(held).toHaveLength(1);

    // The next document announces its open: the frozen one's channel receives it — what makes Chrome evict it.
    const next = new FakeBroadcastChannel(OPEN_CHANNEL);
    next.postMessage('open');
    expect(held[0].received).toEqual(['open']);
  });

  it('a document posts on the channel before it opens, where a frozen document of the origin receives it', async () => {
    const frozen = new FakeBroadcastChannel(OPEN_CHANNEL);
    frozen.onmessage = () => undefined;
    const postsBeforeOpen: number[] = [];
    const nativeOpen = openPlanCache;
    openPlanCache = (name, version) => {
      postsBeforeOpen.push(FakeBroadcastChannel.posts.filter((posted) => posted === OPEN_CHANNEL).length);
      return nativeOpen(name, version);
    };

    await writeCached(planEntry(ALICE, 'site_1'), PLAN, Date.now());

    expect(postsBeforeOpen).toEqual([1]);
    expect(frozen.received).toHaveLength(1);
    expect(await readCached(planEntry(ALICE, 'site_1'))).toMatchObject({ data: PLAN });
  });

  it('holds the channel while the native open runs and closes it once the connection is open', async () => {
    const heldWhileOpening: number[] = [];
    const nativeOpen = openPlanCache;
    openPlanCache = (name, version) => {
      heldWhileOpening.push(FakeBroadcastChannel.held(OPEN_CHANNEL).length);
      return nativeOpen(name, version);
    };

    await writeCached(planEntry(ALICE, 'site_1'), PLAN, Date.now());

    expect(heldWhileOpening).toEqual([1]);
    await settle();
    // A document whose open settled holds nothing: the next document's message does not evict it.
    expect(FakeBroadcastChannel.held(OPEN_CHANNEL)).toEqual([]);
    expect(await readCached(planEntry(ALICE, 'site_1'))).toMatchObject({ data: PLAN });
    expect(opens).toHaveLength(1);
  });

  it('a live page closes the channel once the open it abandoned comes through', async () => {
    // Another document holds an old connection; a deletion waits for it, this page's open waits behind the deletion.
    const other = await new Promise<IDBDatabase>((resolve) => {
      const request = indexedDB.open(PLAN_CACHE_DB_NAME, 20);
      request.onupgradeneeded = () => request.result.createObjectStore('plans');
      request.onsuccess = () => resolve(request.result);
    });
    opens = [];
    expect(await deleteDatabase()).toBe('blocked');

    try {
      const write = writeCached(planEntry(ALICE, 'site_1'), PLAN, Date.now());
      await settle();
      expect(opens).toHaveLength(1);
      hidePage();
      await write;
      expect(FakeBroadcastChannel.held(OPEN_CHANNEL)).toHaveLength(1);
    } finally {
      // The other document lets go: the deletion runs, the queued open comes through and is undone at once.
      other.close();
    }
    await settle(100);
    expect(opens[0].readyState).toBe('done');
    expect(FakeBroadcastChannel.held(OPEN_CHANNEL)).toEqual([]);
  });
});
