import type { AppDispatch } from '@/store/store';
import { switchTenant } from '@/store/slices/tenantSlice';
import { clearOfflineData } from '@/pwa/offlineData';

/**
 * Select another garden and load the app anew, on *path* or on the page that is open.
 *
 * Explicit non-goal (#1091 A-4 AC 5): cache invalidation per slice. The switch changes what *every* tenant-aware
 * request means - the `/t/{slug}/` path of `tenantClient` and, since #1091, the `X-Active-Tenant` header the
 * global client attaches to the species / cultivar / botanical-family / companion-planting catalogues.
 * `switchTenant` has already moved both sources (Redux and `setActiveTenantSlug`), so a full reload re-issues
 * every request under the new tenant with no invalidation list to keep in sync - a list that would silently rot
 * each time a new tenant-aware slice is added.
 *
 * REQ-053 WP 9.1 (G-W9 b): the service worker's API cache and IndexedDB are emptied completely BEFORE the reload,
 * so the next tenant never reads the previous one's answers offline. Pinned by
 * test/guards/offlineDataClearedOnSessionChange.test.ts. The offline write buffer (WP 9.4) is the exception: the
 * previous garden's unsent entries stay bound to it and are sent when the user returns there (UI-NFR-012
 * R-050/R-051) - nothing is lost, nothing is shown in the new garden.
 */
export async function switchGarden(dispatch: AppDispatch, slug: string, path?: string): Promise<void> {
  dispatch(switchTenant(slug));
  await clearOfflineData();
  if (path !== undefined) {
    // `replace`: Back does not return to the address that asked for the switch.
    window.location.replace(path);
    return;
  }
  // REQ-045 §3.10: the other garden has no dashboard at the address of this one's.
  if (window.location.pathname.startsWith('/dashboard/')) window.history.replaceState(null, '', '/dashboard');
  window.location.reload();
}
