import { tenantClient as client } from '../client';
import type {
  DashboardAggregatedResponse,
  DashboardDueTasks,
  DashboardPlantsOverview,
  DashboardWidgetCatalogResponse,
  DueTasksFilter,
  PlantGrouping,
} from '../types';

/**
 * REQ-045 — dashboard personalization read endpoints (tenant-scoped).
 * The layout itself is persisted via the user-preferences PATCH.
 */

const BASE = '/dashboard';

export async function getWidgetCatalog(): Promise<DashboardWidgetCatalogResponse> {
  const { data } = await client.get<DashboardWidgetCatalogResponse>(`${BASE}/widgets/catalog`);
  return data;
}

export async function getAggregated(widgetKeys: string[]): Promise<DashboardAggregatedResponse> {
  const { data } = await client.get<DashboardAggregatedResponse>(`${BASE}/aggregated`, {
    params: { widgets: widgetKeys.join(',') },
  });
  return data;
}

/** What the `tasks_today` widget lists (REQ-009 §1.8); 404 when the location of the filter is gone. */
export async function getDueTasks(filter: DueTasksFilter): Promise<DashboardDueTasks> {
  const { data } = await client.get<DashboardDueTasks>(`${BASE}/tasks-due`, { params: filter });
  return data;
}

/** What the `active_plants_summary` widget shows (REQ-009 §1.8). */
export async function getPlantsOverview(filter: { group_by: PlantGrouping }): Promise<DashboardPlantsOverview> {
  const { data } = await client.get<DashboardPlantsOverview>(`${BASE}/plants-overview`, { params: filter });
  return data;
}
