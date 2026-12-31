import client, { tenantClient } from '../client';
import type {
  CareProfile,
  CareProfileUpdate,
  CareConfirmation,
  CareDashboardEntry,
  CareDashboardFilter,
  ReminderType,
} from '../types';

const BASE = '/care-reminders';

export interface ConfirmFeedingDetail {
  fertilizer_key: string;
  ml_applied: number;
}

export interface ConfirmReminderOptions {
  notes?: string;
  volume_liters?: number;
  fertilizers_used?: ConfirmFeedingDetail[];
  measured_ec?: number;
  measured_ph?: number;
  /** The dashboard entry's `occurrence`: a reminder answered since is a 409 instead of a second entry. */
  occurrence?: string;
}

export async function getDashboard(filter?: CareDashboardFilter): Promise<CareDashboardEntry[]> {
  // Tenant-scoped: tenantClient prepends /t/{slug} so only the active tenant's
  // plants are aggregated (cross-tenant isolation enforced server-side).
  // No hemisphere parameter: the server reads it per plant from the plant's site (#3201).
  const { data } = filter
    ? await tenantClient.get<CareDashboardEntry[]>(`${BASE}/dashboard`, {
        params: filter,
        // `reminder_type=a&reminder_type=b`, as the server reads a repeated parameter.
        paramsSerializer: { indexes: null },
      })
    : await tenantClient.get<CareDashboardEntry[]>(`${BASE}/dashboard`);
  return data;
}

/**
 * Read the plant's care profile, generating (but not storing) presets if it has none.
 *
 * The two preset inputs this used to send are gone (#1489). `botanical_family` was
 * never sent by any caller, and `species_name` decided nothing — so the family, the
 * one input that did decide, came from nobody and every generated profile was
 * `TROPICAL`. The server resolves the plant's species and family itself.
 */
export async function getOrCreateProfile(plantKey: string): Promise<CareProfile> {
  const { data } = await client.get<CareProfile>(`${BASE}/plants/${plantKey}/profile`);
  return data;
}

export async function updateProfile(
  plantKey: string,
  updates: CareProfileUpdate,
): Promise<CareProfile> {
  const { data } = await client.patch<CareProfile>(
    `${BASE}/plants/${plantKey}/profile`,
    updates,
  );
  return data;
}

export async function confirmReminder(
  plantKey: string,
  reminderType: ReminderType,
  options?: ConfirmReminderOptions,
): Promise<CareConfirmation> {
  const { data } = await client.post<CareConfirmation>(
    `${BASE}/plants/${plantKey}/confirm`,
    {
      reminder_type: reminderType,
      notes: options?.notes,
      volume_liters: options?.volume_liters,
      fertilizers_used: options?.fertilizers_used,
      measured_ec: options?.measured_ec,
      measured_ph: options?.measured_ph,
      occurrence: options?.occurrence,
    },
  );
  return data;
}

export async function snoozeReminder(
  plantKey: string,
  reminderType: ReminderType,
  snoozeDays = 1,
  occurrence?: string,
): Promise<CareConfirmation> {
  const { data } = await client.post<CareConfirmation>(
    `${BASE}/plants/${plantKey}/snooze`,
    { reminder_type: reminderType, snooze_days: snoozeDays, occurrence },
  );
  return data;
}

export async function getHistory(
  plantKey: string,
  reminderType?: ReminderType,
): Promise<CareConfirmation[]> {
  const params: Record<string, string> = {};
  if (reminderType) params.reminder_type = reminderType;
  const { data } = await client.get<CareConfirmation[]>(
    `${BASE}/plants/${plantKey}/history`,
    { params },
  );
  return data;
}

export async function resetProfile(plantKey: string): Promise<CareProfile> {
  const { data } = await client.post<CareProfile>(
    `${BASE}/plants/${plantKey}/reset-profile`,
  );
  return data;
}
