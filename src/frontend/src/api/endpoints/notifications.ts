import { tenantClient as client } from '../client';
import { fetchAllPages } from '../paginate';
import type {
  NotificationListResponse,
  NotificationPreferencesRequest,
  NotificationPreferencesResponse,
  NotificationResponse,
  UnreadCountResponse,
  ChannelStatusResponse,
  TestNotificationResponse,
  PwaVapidPublicKeyResponse,
  PwaSubscribeResponse,
} from '../types';

const BASE = '/notifications';

export interface NotificationListParams {
  limit?: number;
  offset?: number;
  unread_only?: boolean;
}

export async function getNotifications(
  params: NotificationListParams = {},
): Promise<NotificationListResponse> {
  const queryParams: Record<string, string | number | boolean> = {};
  if (params.limit != null) queryParams.limit = params.limit;
  if (params.offset != null) queryParams.offset = params.offset;
  if (params.unread_only != null) queryParams.unread_only = params.unread_only;
  const { data } = await client.get<NotificationListResponse>(BASE, {
    params: queryParams,
  });
  return data;
}

export async function getUnreadCount(): Promise<UnreadCountResponse> {
  const { data } = await client.get<UnreadCountResponse>(`${BASE}/count`);
  return data;
}

export async function markRead(
  notificationKey: string,
): Promise<NotificationResponse> {
  const { data } = await client.post<NotificationResponse>(
    `${BASE}/${notificationKey}/read`,
  );
  return data;
}

export async function markActed(
  notificationKey: string,
  actionId: string,
  /** The `data.task_key` of the notification shown: a repeated request then never acts on the next reminder. */
  taskKey?: string,
): Promise<NotificationResponse> {
  const { data } = await client.post<NotificationResponse>(
    `${BASE}/${notificationKey}/act`,
    null,
    { params: { action_id: actionId, task_key: taskKey } },
  );
  return data;
}

export async function getPreferences(): Promise<NotificationPreferencesResponse> {
  const { data } = await client.get<NotificationPreferencesResponse>(
    `${BASE}/preferences`,
  );
  return data;
}

export async function updatePreferences(
  prefs: NotificationPreferencesRequest,
): Promise<NotificationPreferencesResponse> {
  const { data } = await client.put<NotificationPreferencesResponse>(
    `${BASE}/preferences`,
    prefs,
  );
  return data;
}

export async function getChannelStatus(): Promise<ChannelStatusResponse[]> {
  const { data } = await client.get<ChannelStatusResponse[]>(
    `${BASE}/channels/status`,
  );
  return data;
}

export async function sendTest(
  channelKey: string,
): Promise<TestNotificationResponse> {
  const { data } = await client.post<TestNotificationResponse>(
    `${BASE}/test`,
    { channel_key: channelKey },
  );
  return data;
}

// ── Web Push (PWA) subscription management ──────────────────────────────

export async function getPwaVapidPublicKey(): Promise<PwaVapidPublicKeyResponse> {
  const { data } = await client.get<PwaVapidPublicKeyResponse>(
    `${BASE}/pwa/vapid-public-key`,
  );
  return data;
}

/**
 * Register a browser push subscription with the backend. Accepts the plain
 * object produced by `PushSubscription.toJSON()` and forwards the endpoint plus
 * the p256dh/auth keys together with the current user agent.
 */
export async function subscribePwa(
  subscription: PushSubscriptionJSON,
): Promise<PwaSubscribeResponse> {
  const { data } = await client.post<PwaSubscribeResponse>(`${BASE}/pwa/subscribe`, {
    endpoint: subscription.endpoint ?? '',
    p256dh: subscription.keys?.p256dh ?? '',
    auth: subscription.keys?.auth ?? '',
    user_agent:
      typeof navigator !== 'undefined' ? navigator.userAgent : '',
  });
  return data;
}

export async function unsubscribePwa(endpoint: string): Promise<void> {
  await client.post(`${BASE}/pwa/unsubscribe`, { endpoint });
}

export async function markAllRead(): Promise<void> {
  // Mark all unread notifications as read by fetching and marking each one.
  // If a bulk endpoint exists in the future, replace this implementation.
  // Every unread page is read before the first one is marked: marking while
  // paging would shift the `unread_only` offsets and skip rows (#3015).
  const items = await fetchAllPages(
    async (offset, limit) => (await getNotifications({ offset, limit, unread_only: true })).items,
  );
  // A few at a time: with the 200-row cap gone, one Promise.all would open a request per unread notification at
  // once and starve the browser's connection pool (the fan-out of #3032).
  const unread = items.filter((n) => !n.read_at);
  for (let i = 0; i < unread.length; i += MARK_ALL_READ_CONCURRENCY) {
    await Promise.all(unread.slice(i, i + MARK_ALL_READ_CONCURRENCY).map((n) => markRead(n.key)));
  }
}

/** How many `markRead` requests {@link markAllRead} keeps in flight. */
const MARK_ALL_READ_CONCURRENCY = 6;
