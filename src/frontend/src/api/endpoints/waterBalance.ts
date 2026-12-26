import { tenantClient } from '../client';
import type { SiteWaterBalanceResponse } from '../types';

/**
 * REQ-037 §4 — the site's water balance per planting run (today and the following days) and the
 * measured beside the forecast rain of its last completed local day. A site without a demand record
 * of today answers with empty `runs`, not with an error.
 */
export async function getSiteWaterBalance(siteKey: string): Promise<SiteWaterBalanceResponse> {
  const { data } = await tenantClient.get<SiteWaterBalanceResponse>(
    `/sites/${siteKey}/water-balance`,
  );
  return data;
}
