import axios from 'axios';
import type { ProfileReportCreate, PublicPlant, PublicPlantEventPage } from '../types';

/**
 * F-42 (REQ-055 §23.6) — plant profiles for visitors without an account.
 *
 * A client of its own: the app's one sends the access token and the garden, signs the person in again on a 401, and
 * keeps state. Nothing of that belongs here. `withCredentials: false` with the `fetch` adapter sends no cookie either;
 * left out, axios sends those of this site.
 */
const publicClient = axios.create({
  baseURL: `${window.location.origin}/api/v1`,
  timeout: 15_000,
  adapter: 'fetch',
  withCredentials: false,
});

const BASE = '/public/plants';

/** GET — the profile at an address, `slug` or `slug~secret`. 404 for every reason not to show one. */
export async function getPublicPlant(address: string, signal?: AbortSignal): Promise<PublicPlant> {
  const { data } = await publicClient.get<PublicPlant>(`${BASE}/${encodeURIComponent(address)}`, {
    signal,
  });
  return data;
}

/** GET — one page of what the garden shows of the plant's history, newest first. */
export async function getPublicPlantEvents(
  address: string,
  cursor?: string,
  signal?: AbortSignal,
): Promise<PublicPlantEventPage> {
  const { data } = await publicClient.get<PublicPlantEventPage>(
    `${BASE}/${encodeURIComponent(address)}/events`,
    { params: { cursor }, signal },
  );
  return data;
}

/** POST — tell the operator about a profile. The answer is the same whether there is one or not. */
export async function reportPublicPlant(
  address: string,
  report: ProfileReportCreate,
): Promise<void> {
  await publicClient.post(`${BASE}/${encodeURIComponent(address)}/report`, report);
}
