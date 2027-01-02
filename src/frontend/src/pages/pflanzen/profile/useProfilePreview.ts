import { useCallback, useEffect, useMemo, useState } from 'react';
import { previewPlantIdentity } from '@/api/endpoints/plantIdentity';
import type { IdentityVisibility, PlantIdentityPreview } from '@/api/types';
import { useAbortableLoad } from '@/hooks/useAbortableLoad';
import { captureHandledError } from '@/observability/errorTracking';

export interface ProfilePreview {
  data: PlantIdentityPreview | null;
  failed: boolean;
  retry: () => void;
}

/**
 * What others would see at `visibility`. With `displayName` of a profile that does not exist yet (PS-UX-004).
 * `version` loads it again after a change.
 */
export function useProfilePreview(
  plantInstanceKey: string,
  visibility: IdentityVisibility,
  {
    displayName,
    version,
    enabled = true,
  }: {
    displayName?: string;
    version?: string;
    /** Not yet needed: nothing is read. */ enabled?: boolean;
  } = {},
): ProfilePreview {
  const beginLoad = useAbortableLoad();
  const [data, setData] = useState<PlantIdentityPreview | null>(null);
  const [failed, setFailed] = useState(false);

  const load = useCallback(async () => {
    if (!enabled) return;
    const ticket = beginLoad();
    setFailed(false);
    // Another name is another preview: what was seen before is not what would be saved.
    if (displayName !== undefined) setData(null);
    try {
      const found = await previewPlantIdentity(
        plantInstanceKey,
        visibility,
        displayName,
        ticket.signal,
      );
      if (ticket.isCurrent()) setData(found);
    } catch (error) {
      if (!ticket.isCurrent()) return;
      captureHandledError(error, { source: 'useProfilePreview' });
      setFailed(true);
    }
  }, [beginLoad, plantInstanceKey, visibility, displayName, enabled]);

  useEffect(() => {
    void load();
  }, [load, version]);

  return useMemo(() => ({ data, failed, retry: () => void load() }), [data, failed, load]);
}
