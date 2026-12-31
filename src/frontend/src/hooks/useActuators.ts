import { useCallback, useEffect, useMemo, useState } from 'react';
import { captureHandledError } from '@/observability/errorTracking';
import * as api from '@/api/endpoints/environment';
import { useApiError } from './useApiError';
import type { Actuator, EmergencyStopStatus } from '@/api/types';

interface UseActuatorsResult {
  actuators: Actuator[];
  loading: boolean;
  /** `true` once a list read succeeded: only then is an empty list known to be empty. */
  loaded: boolean;
  /** The active emergency stops; `null` before the first read, `'unknown'` when it failed. */
  stopStatus: EmergencyStopStatus | 'unknown' | null;
  /** Re-fetches the actuator list and the emergency stops, e.g. after a command or creation. */
  reload: () => void;
}

/**
 * Loads the tenant's actuators and its active emergency stops on mount.
 *
 * The async loader lives inside the effect body so `setState` is never called
 * synchronously at the top level of the effect callback (mirrors
 * `useAquaponicSystems`), keeping `react-hooks/set-state-in-effect` clean.
 */
export function useActuators(): UseActuatorsResult {
  const { handleError } = useApiError();
  const [actuators, setActuators] = useState<Actuator[]>([]);
  const [loading, setLoading] = useState(true);
  const [loaded, setLoaded] = useState(false);
  const [stopStatus, setStopStatus] = useState<EmergencyStopStatus | 'unknown' | null>(null);
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      setLoading(true);
      try {
        const data = await api.listActuators();
        if (!cancelled) {
          setActuators(data);
          setLoaded(true);
        }
      } catch (error) {
        if (!cancelled) handleError(error);
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    // Apart from the list: a failing read of one must not hide the other.
    const loadStops = async () => {
      let status: EmergencyStopStatus | 'unknown' = 'unknown';
      try {
        status = await api.getEmergencyStopStatus();
      } catch (error) {
        // The page shows that it does not know, instead of showing no lock.
        captureHandledError(error, { source: 'useActuators.emergencyStopStatus' });
      }
      if (!cancelled) setStopStatus(status);
    };
    void load();
    void loadStops();
    return () => {
      cancelled = true;
    };
  }, [handleError, reloadToken]);

  const reload = useCallback(() => setReloadToken((t) => t + 1), []);

  return useMemo(
    () => ({ actuators, loading, loaded, stopStatus, reload }),
    [actuators, loading, loaded, stopStatus, reload],
  );
}
