/**
 * A minimal Web Locks API (`navigator.locks`) for tests — jsdom has none. Exclusive locks only, granted in request
 * order, with `ifAvailable` and `query()`; enough to assert who holds a lock and when it is released. What it does
 * NOT model is the browser's side: Chrome evicts a back/forward-cached document that holds a lock as soon as
 * another context requests it (`kWebLocksContention`).
 */

interface Waiter {
  name: string;
  grant: () => void;
}

export interface FakeLockManager {
  request: LockManager['request'];
  query: () => Promise<LockManagerSnapshot>;
  /** Names of the locks held right now (synchronous, for assertions). */
  heldNames: () => string[];
}

export function createFakeLockManager(): FakeLockManager {
  const held = new Set<string>();
  const waiting: Waiter[] = [];

  const grantNext = (name: string) => {
    const index = waiting.findIndex((waiter) => waiter.name === name);
    if (index < 0) return;
    const [next] = waiting.splice(index, 1);
    next.grant();
  };

  function request<T>(
    name: string,
    optionsOrCallback: LockOptions | ((lock: Lock | null) => T),
    maybeCallback?: (lock: Lock | null) => T,
  ): Promise<Awaited<T>> {
    const options: LockOptions = typeof optionsOrCallback === 'function' ? {} : optionsOrCallback;
    const callback = (typeof optionsOrCallback === 'function' ? optionsOrCallback : maybeCallback) as (
      lock: Lock | null,
    ) => T;
    if (held.has(name) && options.ifAvailable) {
      return Promise.resolve(callback(null)) as Promise<Awaited<T>>;
    }
    return new Promise<Awaited<T>>((resolve, reject) => {
      const run = () => {
        held.add(name);
        const lock = { name, mode: 'exclusive' } as Lock;
        Promise.resolve()
          .then(() => callback(lock))
          .then(
            (value) => {
              held.delete(name);
              grantNext(name);
              resolve(value as Awaited<T>);
            },
            (error: unknown) => {
              held.delete(name);
              grantNext(name);
              reject(error);
            },
          );
      };
      if (held.has(name) || waiting.some((waiter) => waiter.name === name)) waiting.push({ name, grant: run });
      else run();
    });
  }

  return {
    request: request as LockManager['request'],
    query: async () => ({
      held: [...held].map((name) => ({ name, mode: 'exclusive' as LockMode, clientId: 'test' })),
      pending: waiting.map((waiter) => ({ name: waiter.name, mode: 'exclusive' as LockMode, clientId: 'test' })),
    }),
    heldNames: () => [...held],
  };
}

/** Install `manager` as `navigator.locks`; returns the function that restores what was there before. */
export function installFakeLocks(manager: FakeLockManager): () => void {
  const descriptor = Object.getOwnPropertyDescriptor(navigator, 'locks');
  Object.defineProperty(navigator, 'locks', { configurable: true, value: manager });
  return () => {
    if (descriptor) Object.defineProperty(navigator, 'locks', descriptor);
    else delete (navigator as { locks?: unknown }).locks;
  };
}
