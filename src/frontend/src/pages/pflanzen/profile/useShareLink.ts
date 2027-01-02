import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { getPlantShareLink, renewPlantIdentityLink } from '@/api/endpoints/plantIdentity';
import type { PlantIdentity } from '@/api/types';
import { useAbortableLoad } from '@/hooks/useAbortableLoad';
import { captureHandledError } from '@/observability/errorTracking';

export type ShareLink =
  | { state: 'loading' }
  | { state: 'failed' }
  /** `url` is `null` while others could open nothing. */
  | { state: 'ready'; url: string | null };

interface ShareLinkAccess {
  link: ShareLink;
  reload: () => void;
  /** Makes a new one. The old one is taken off the page before, whatever comes of it. */
  renew: () => Promise<void>;
}

const LOADING: ShareLink = { state: 'loading' };

/**
 * The link for those who may pass it on. It is the one of the profile as it is shown: with every other version it is
 * gone at once and read again, so that nobody copies one that leads nowhere.
 */
export function useShareLink(identity: PlantIdentity, allowed: boolean): ShareLinkAccess {
  const beginLoad = useAbortableLoad();
  const key = identity.plant_instance_key;
  const version = `${identity.updated_at} ${identity.visibility} ${identity.effective_visibility}`;
  const [known, setKnown] = useState<{ version: string; link: ShareLink } | null>(null);
  /** What the card shows by now: a renewal can outlast a change of the profile. */
  const shownVersion = useRef(version);
  useEffect(() => {
    shownVersion.current = version;
  }, [version]);

  const load = useCallback(async () => {
    if (!allowed) return;
    const ticket = beginLoad();
    setKnown(null);
    try {
      const { url } = await getPlantShareLink(key, ticket.signal);
      if (ticket.isCurrent()) setKnown({ version, link: { state: 'ready', url } });
    } catch (error) {
      if (!ticket.isCurrent()) return;
      captureHandledError(error, { source: 'useShareLink' });
      setKnown({ version, link: { state: 'failed' } });
    }
  }, [allowed, beginLoad, key, version]);

  /** Each round reads the link of the profile as it is shown then. */
  const [round, setRound] = useState(0);
  useEffect(() => {
    void load();
  }, [load, round]);

  /** Until it is over nobody knows which link works: also one that was read meanwhile stays off the page. */
  const [isRenewing, setIsRenewing] = useState(false);
  const renew = useCallback(async () => {
    beginLoad(); // a read that is still under way would bring the old one back
    setKnown(null);
    setIsRenewing(true);
    try {
      const { url } = await renewPlantIdentityLink(key);
      if (shownVersion.current === version) setKnown({ version, link: { state: 'ready', url } });
      else {
        setKnown(null);
        setRound((count) => count + 1);
      }
    } catch (error) {
      setRound((count) => count + 1);
      throw error;
    } finally {
      setIsRenewing(false);
    }
  }, [beginLoad, key, version]);

  const link = !isRenewing && known?.version === version ? known.link : LOADING;
  return useMemo(() => ({ link, reload: () => void load(), renew }), [link, load, renew]);
}
