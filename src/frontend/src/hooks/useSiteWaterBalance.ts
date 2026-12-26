import { useCallback, useEffect, useMemo, useState } from 'react';
import { getSiteWaterBalance } from '@/api/endpoints/waterBalance';
import type { SiteWaterBalanceResponse } from '@/api/types';
import { useAbortableLoad } from './useAbortableLoad';

interface FetchState {
  loading: boolean;
  /** True when the request itself failed; a site without a balance is no error. */
  error: boolean;
  balance: SiteWaterBalanceResponse | null;
}

interface State extends FetchState {
  /** Re-runs the fetch, for the retry of the error state. */
  refetch: () => void;
}

const INITIAL: FetchState = { loading: true, error: false, balance: null };

/** REQ-037 §4 — loads the water balance of a site for the widget on its detail page. */
export function useSiteWaterBalance(siteKey: string): State {
  const [state, setState] = useState<FetchState>(INITIAL);
  const beginLoad = useAbortableLoad();

  const refetch = useCallback(() => {
    const ticket = beginLoad();
    const load = async () => {
      setState(INITIAL);
      try {
        const balance = await getSiteWaterBalance(siteKey);
        if (ticket.isCurrent()) setState({ loading: false, error: false, balance });
      } catch {
        // The section shows the failure with a retry.
        if (ticket.isCurrent()) setState({ loading: false, error: true, balance: null });
      }
    };
    void load();
  }, [beginLoad, siteKey]);

  useEffect(() => {
    refetch();
  }, [refetch]);

  return useMemo(() => ({ ...state, refetch }), [state, refetch]);
}
