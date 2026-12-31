import client from '../client';
import type { CatalogueDuplicateGroup, SharedCatalogue } from '../types';

/**
 * F-55 (#3393) — shared catalogue entries that carry one name. Platform admin only (in light mode the operator is
 * the admin). A garden's own entries are never part of it.
 */
const BASE = '/admin/catalogue-duplicates';

/** GET — the entries that share a name, per catalogue. */
export async function listCatalogueDuplicates(): Promise<CatalogueDuplicateGroup[]> {
  const { data } = await client.get<CatalogueDuplicateGroup[]>(BASE);
  return data;
}

/** PATCH — give a shared entry another name; 409 when it is taken. */
export async function renameCatalogueEntry(catalogue: SharedCatalogue, key: string, name: string): Promise<void> {
  await client.patch(`${BASE}/${catalogue}/${encodeURIComponent(key)}`, { name });
}

/** DELETE — remove a duplicate without a name of its own; 409 while gardens refer to it. */
export async function removeCatalogueDuplicate(catalogue: SharedCatalogue, key: string): Promise<void> {
  await client.delete(`${BASE}/${catalogue}/${encodeURIComponent(key)}`);
}
