import { http, HttpResponse } from 'msw';
import { setActiveTenantSlug } from '@/api/client';
import type {
  EventMode,
  EventPolicy,
  PhotoPair,
  PlantEventType,
  PlantIdentity,
  PlantIdentityEventPreview,
  PlantIdentityPreview,
  PlantIdentityStart,
  PlantShareLink,
  PlantYearReview,
  PublicPlantEvent,
  TenantRole,
} from '@/api/types';
import { createTestStore } from '@/test/helpers';
import { server } from '@/test/mocks/server';

/** F-43 — the profile of one plant on a fake server that keeps what it is sent. */

const BASE = '/api/v1/t/test-tenant/plant-instances/plant-1/identity';
export const LINK = 'https://garden.example/p/mona-monstera~s3cr3t';
export const OWN_PHOTO = '/api/v1/t/test-tenant/attachments/own-photo/thumbnails/512';

/** The year the fake server is in. */
export const RUNNING_YEAR = 2027;

export const START: PlantIdentityStart = {
  display_name: 'Mona',
  since: '2024-03-14',
  photo_count: 3,
  watering_count: 12,
  visibility_restriction: null,
};

export function identity(overrides: Partial<PlantIdentity> = {}): PlantIdentity {
  return {
    key: 'pid-1',
    plant_instance_key: 'plant-1',
    public_slug: 'mona-monstera',
    display_name: 'Mona',
    bio: null,
    ambience_text: null,
    origin_text: null,
    since_date: '2024-03-14',
    since_precision: 'month',
    show_cultivar: true,
    age_display: true,
    show_lifespan: true,
    location_disclosure: 'none',
    location_label: null,
    avatar_attachment_id: 'own-photo',
    header_attachment_id: null,
    links: [],
    language: 'de',
    personality_preset: 'friendly',
    og_preview_enabled: false,
    show_year_review: false,
    show_before_after: false,
    visibility: 'internal',
    effective_visibility: 'internal',
    visibility_restriction: null,
    allow_indexing: false,
    status: 'active',
    status_reason: null,
    created_at: '2026-12-01T10:00:00Z',
    updated_at: '2026-12-01T10:00:00Z',
    published_at: null,
    ...overrides,
  };
}

const ASKED_ABOUT: PlantEventType[] = [
  'planted',
  'phase_changed',
  'repotted',
  'pruned',
  'new_leaf',
  'flower',
  'fruit',
  'recovered',
  'milestone',
  'photo_added',
  'harvested',
  'propagated',
  'removed',
];
const UNTOLD: PlantEventType[] = [
  'watered',
  'fertilized',
  'care_done',
  'moved',
  'measurement',
  'journal_entry',
  'problem_noted',
  'pest_detected',
  'disease_detected',
  'treatment_applied',
];

/** The rules of a new profile, as the server has them. */
export function policy(
  modes: Partial<Record<PlantEventType, EventMode>> = {},
  overrides: Partial<EventPolicy> = {},
): EventPolicy {
  const types = [...ASKED_ABOUT, ...UNTOLD];
  const defaults = Object.fromEntries(
    types.map((type) => [type, ASKED_ABOUT.includes(type) ? 'review' : 'none']),
  ) as EventPolicy['defaults'];
  return {
    rules: Object.fromEntries(
      types.map((type) => [type, { mode: modes[type] ?? defaults[type], disclose: [] }]),
    ) as unknown as EventPolicy['rules'],
    show_own_actions_immediately: true,
    revision: 3,
    is_default: Object.keys(modes).length === 0,
    defaults,
    disclosable: {
      ...Object.fromEntries(types.map((type) => [type, []])),
      new_leaf: ['caption', 'leaf_length_cm', 'title'],
      pest_detected: ['pest_name'],
    } as unknown as EventPolicy['disclosable'],
    ...overrides,
  };
}

export function publicEvent(
  id: string,
  overrides: Partial<PublicPlantEvent> = {},
): PublicPlantEvent {
  return {
    id,
    event_type: 'new_leaf',
    occurred_on: '2026-12-24',
    is_automatic: false,
    text: '🍃 Ein neues Blatt.',
    title: null,
    caption: null,
    details: null,
    photos: [],
    ...overrides,
  };
}

export interface Call {
  method: string;
  part: string;
  body: Record<string, unknown>;
}

interface World {
  stored: PlantIdentity | null;
  start: PlantIdentityStart;
  preview: Partial<PlantIdentityPreview>;
  policy: EventPolicy;
  /** Pages of `preview/events`. */
  eventPages: PlantIdentityEventPreview['items'][];
  /** `null`: nothing happened that year. */
  reviews: Record<number, PlantYearReview | null>;
  pair: PhotoPair | null;
  views: number;
  /** Kinds the timeline of the plant has, of those a beginner is not shown at first. */
  rareTypes: PlantEventType[];
  /** Answers the next calls of `PUT /visibility` and of the rules instead of saving. */
  refusals: Response[];
  calls: Call[];
  previewed: URLSearchParams[];
}

export const refusal = (
  status: number,
  error_code: string,
  details: object[] = [],
  headers: Record<string, string> = {},
) =>
  HttpResponse.json(
    { error_id: 'e', error_code, message: 'English text', details, path: '', method: '' },
    { status, headers },
  );

/** The gateway gave up; whether the change was made is not known. */
export const NO_ANSWER = () => new HttpResponse('<html>504</html>', { status: 504 });

export const MISSING = () => refusal(404, 'identity.not_found');

/** Serves the profile and returns what happened to it. */
export function serveProfile(initial: Partial<World> = {}): World {
  const world: World = {
    stored: null,
    start: START,
    preview: {},
    policy: policy(),
    eventPages: [[]],
    reviews: {},
    pair: null,
    views: 0,
    rareTypes: [],
    refusals: [],
    calls: [],
    previewed: [],
    ...initial,
  };
  let version = 0;
  const store = (changes: Partial<PlantIdentity>) => {
    version += 1;
    world.stored = {
      ...(world.stored ?? identity()),
      ...changes,
      updated_at: `2026-12-02T10:00:${String(version).padStart(2, '0')}Z`,
    };
    return HttpResponse.json(world.stored);
  };
  const body = async (request: Request, part: string) => {
    const text = await request.text();
    const sent = (text ? JSON.parse(text) : {}) as Record<string, unknown>;
    world.calls.push({ method: request.method, part, body: sent });
    return sent;
  };
  const link = (): PlantShareLink => ({
    url: world.stored?.effective_visibility === 'internal' ? null : LINK,
    og_preview_enabled: world.stored?.og_preview_enabled ?? false,
  });

  server.use(
    http.get(BASE, () => (world.stored ? HttpResponse.json(world.stored) : MISSING())),
    http.get(`${BASE}/start`, () => HttpResponse.json(world.start)),
    http.get(`${BASE}/share-link`, () => HttpResponse.json(link())),
    http.get(`${BASE}/preview`, ({ request }) => {
      const asked = new URL(request.url).searchParams;
      world.previewed.push(asked);
      const name = asked.get('display_name') ?? world.stored?.display_name;
      if (!name) return MISSING();
      return HttpResponse.json({
        is_preview: true,
        visibility: asked.get('visibility'),
        hidden_because: null,
        profile: {
          display_name: name,
          scientific_name: 'Monstera deliciosa',
          common_name: 'Fensterblatt',
          cultivar: null,
          bio: world.stored?.bio ?? null,
          ambience_text: null,
          origin_text: null,
          since: '2024-03',
          location_label: null,
          links: [],
          avatar_url: '/api/v1/public/media/not-yet',
          header_url: null,
          lifespan: null,
        },
        member_avatar_url: OWN_PHOTO,
        member_header_url: null,
        withheld_names: [],
        photo_alt_text: 'Foto von Mona',
        ...world.preview,
      });
    }),
    http.get(`${BASE}/preview/events`, ({ request }) => {
      if (!world.stored) return MISSING();
      const index = Number(new URL(request.url).searchParams.get('cursor') ?? 0);
      return HttpResponse.json({
        is_preview: true,
        visibility: new URL(request.url).searchParams.get('visibility'),
        items: world.eventPages[index] ?? [],
        next_cursor: index + 1 < world.eventPages.length ? String(index + 1) : null,
      });
    }),
    http.get(`${BASE}/views`, () => HttpResponse.json({ total: world.views, days: [] })),
    http.get(`${BASE}/year-review`, ({ request }) => {
      const year = Number(new URL(request.url).searchParams.get('year') ?? RUNNING_YEAR);
      return HttpResponse.json({
        year,
        is_running: year === RUNNING_YEAR,
        public_year: RUNNING_YEAR - 1,
        review: world.reviews[year] ?? null,
      });
    }),
    http.get(`${BASE}/before-after`, () =>
      world.stored ? HttpResponse.json({ pair: world.pair }) : MISSING(),
    ),
    http.get(`${BASE}/policy`, () => (world.stored ? HttpResponse.json(world.policy) : MISSING())),
    http.put(`${BASE}/policy`, async ({ request }) => {
      const { base_revision, ...rules } = await body(request, 'policy');
      const refused = world.refusals.shift();
      if (refused) return refused;
      const { revision } = world.policy;
      if (base_revision !== revision) return refusal(409, 'WRITE_CONFLICT');
      world.policy = { ...world.policy, ...rules, is_default: false, revision: revision + 1 };
      return HttpResponse.json(world.policy);
    }),
    http.post(`${BASE}/policy/reset`, async ({ request }) => {
      const { base_revision } = await body(request, 'policy/reset');
      const { revision } = world.policy;
      if (base_revision !== revision) return refusal(409, 'WRITE_CONFLICT');
      world.policy = policy({}, { revision: revision + 1 });
      return HttpResponse.json(world.policy);
    }),
    http.get('/api/v1/t/test-tenant/plant-instances/plant-1/timeline', ({ request }) => {
      const wanted = [...new URL(request.url).searchParams.values()].flatMap((value) =>
        value.split(','),
      );
      return HttpResponse.json({
        items: world.rareTypes
          .filter((event_type) => wanted.includes(event_type))
          .slice(0, 50)
          .map((event_type, number) => ({ key: `rare-${number}`, event_type })),
        next_cursor: null,
      });
    }),
    http.post(BASE, async ({ request }) => {
      const sent = await body(request, 'create');
      return store({ ...sent, visibility: 'internal', effective_visibility: 'internal' });
    }),
    http.patch(BASE, async ({ request }) => {
      const fields = { ...(await body(request, 'fields')) };
      delete fields.confirm_hints;
      return store(fields);
    }),
    http.put(`${BASE}/visibility`, async ({ request }) => {
      const sent = await body(request, 'visibility');
      const refused = world.refusals.shift();
      if (refused) return refused;
      const visibility = sent.visibility as PlantIdentity['visibility'];
      return store({
        visibility,
        effective_visibility: visibility,
        visibility_restriction: null,
        allow_indexing: sent.allow_indexing as boolean,
      });
    }),
    http.put(`${BASE}/slug`, async ({ request }) => {
      const sent = await body(request, 'slug');
      return world.refusals.shift() ?? store({ public_slug: sent.public_slug as string });
    }),
    http.post(`${BASE}/status`, async ({ request }) => {
      const sent = await body(request, 'status');
      return store({ status: sent.status as PlantIdentity['status'] });
    }),
    http.post(`${BASE}/link/rotate`, async ({ request }) => {
      await body(request, 'rotate');
      return HttpResponse.json({ url: `${LINK}-new`, og_preview_enabled: false });
    }),
    http.delete(BASE, async ({ request }) => {
      await body(request, 'delete');
      world.stored = null;
      return new HttpResponse(null, { status: 204 });
    }),
    http.get('/api/v1/t/test-tenant/attachments/*', () =>
      HttpResponse.arrayBuffer(new ArrayBuffer(8), { headers: { 'Content-Type': 'image/png' } }),
    ),
    http.get('/api/v1/t/test-tenant/plant-instances/plant-1/photos', () =>
      HttpResponse.json({
        photos: [{ attachment_id: 'own-photo' }, { attachment_id: 'second-photo' }],
        cover_photo_ref: 'own-photo',
      }),
    ),
  );
  return world;
}

export function storeAs(role: TenantRole) {
  setActiveTenantSlug('test-tenant');
  return createTestStore({
    tenants: {
      activeTenant: {
        key: 't1',
        name: 'Test',
        slug: 'test-tenant',
        tenant_type: 'personal',
        description: null,
        avatar_url: null,
        owner_key: 'u1',
        max_members: 5,
        created_at: null,
        updated_at: null,
        role,
      },
      myTenants: [],
      isLoading: false,
      error: null,
    },
  });
}
