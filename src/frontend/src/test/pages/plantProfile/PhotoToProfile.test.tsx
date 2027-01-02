import { act, cleanup, fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import type { UploadedPlantPhoto } from '@/api/endpoints/plantPhotos';
import type { PlantIdentity, PlantTimelineEvent } from '@/api/types';
import { renderWithProviders } from '@/test/helpers';
import { server } from '@/test/mocks/server';
import { identity, NO_ANSWER, refusal, serveProfile, storeAs } from './profileServer';

// jsdom has no canvas: what the camera gives is taken as it is.
const camera = vi.hoisted(() => ({ prepare: vi.fn() }));
const prepared = (file: File) => ({ file, previewUrl: `blob:${file.name}` });
vi.mock('@/utils/imageNormalization', async (original) => ({
  ...(await original<object>()),
  normalizeImage: camera.prepare,
}));
const buffered = vi.hoisted(() => ({ enqueue: vi.fn() }));
vi.mock('@/features/gardenPlanner/offline/queue', async (original) => ({
  ...(await original<object>()),
  writeQueueAvailable: () => true,
  preloadWriteQueue: () => Promise.resolve(true),
  enqueue: buffered.enqueue,
}));
vi.mock('@/features/gardenPlanner/offline/useCacheScope', () => ({
  useCacheScope: () => ({ userKey: 'u1', tenantKey: 't1' }),
}));

import PhotoToProfile from '@/pages/pflanzen/profile/PhotoToProfile';
import PlantPhotoGallery from '@/pages/pflanzen/photos/PlantPhotoGallery';

/** REQ-055 PS-UX-031 (F-45) — „Foto zum Profil“, and what any upload says about the profile. */

const PLANT = '/api/v1/t/test-tenant/plant-instances/plant-1';
const SHARED = identity({ visibility: 'unlisted', effective_visibility: 'unlisted' });
const SHOT = new File(['x'], 'IMG_1.jpg', { type: 'image/jpeg' });
type ProfileEvent = NonNullable<UploadedPlantPhoto['profile_event']>;

const SHOWN: ProfileEvent = {
  event_key: 'e9',
  visibility: 'public',
  effective_visibility: 'public',
  hidden_because: null,
};
const KEPT: ProfileEvent = { ...SHOWN, visibility: 'internal', effective_visibility: 'internal' };

/** What the event becomes, and what was asked of it. */
function serve(
  stored: PlantIdentity | null,
  profile_event: ProfileEvent | null,
  refusals: Response[] = [],
) {
  serveProfile({ stored });
  const sent: (string | null)[] = [];
  const names: string[] = [];
  const event = (visibility: 'public' | 'internal') =>
    HttpResponse.json({
      key: 'e9',
      event_type: 'photo_added',
      visibility,
      visibility_set_by_hand: true,
      effective_visibility: visibility,
      hidden_because: null,
      withheld_texts: [],
    } as Partial<PlantTimelineEvent>);
  server.use(
    http.post(`${PLANT}/photos`, async ({ request }) => {
      // Read as text: Node 26 refuses jsdom's `File` in `request.formData()`.
      names.push(/filename="([^"]*)"/.exec(await request.text())?.[1] ?? '');
      return HttpResponse.json({ attachment_id: 'new', profile_event }, { status: 201 });
    }),
    http.get(`${PLANT}/timeline/events/e9`, () => event('internal')),
    http.patch(`${PLANT}/timeline/events/e9`, async ({ request }) => {
      const { visibility } = (await request.json()) as { visibility: 'public' | 'internal' };
      sent.push(visibility);
      return refusals.shift() ?? event(visibility);
    }),
  );
  return { sent, names };
}

beforeEach(async () => {
  camera.prepare.mockReset().mockImplementation((file: File) => Promise.resolve(prepared(file)));
  buffered.enqueue.mockReset().mockResolvedValue({ id: 'q1' });
  await act(() => i18n.changeLanguage('de'));
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  act(() => void window.dispatchEvent(new Event('online')));
});

const onUploaded = vi.fn();
function render() {
  onUploaded.mockReset();
  renderWithProviders(<PhotoToProfile plantInstanceKey="plant-1" onUploaded={onUploaded} />, {
    store: storeAs('grower'),
  });
  return userEvent.setup();
}
const take = (file = SHOT) =>
  fireEvent.change(screen.getByTestId('photo-to-profile-camera'), { target: { files: [file] } });
const notice = () => screen.findByTestId('photo-on-profile');
async function takeAndShow() {
  const user = render();
  await screen.findByTestId('photo-to-profile');
  take();
  await screen.findByTestId('plant-photo-upload-preview');
  await user.click(screen.getByRole('button', { name: 'Zeigen' }));
  return user;
}

describe('the button on the page of the plant', () => {
  it('is not there for a plant without a profile', async () => {
    serve(null, null);
    let asked = 0;
    server.events.on('response:mocked', () => void (asked += 1));
    render();
    await waitFor(() => expect(asked).toBe(1));
    await act(async () => undefined);
    expect(screen.queryByTestId('photo-to-profile')).toBeNull();
    server.events.removeAllListeners();
  });

  it('opens the camera, and the photo is shown before anything is sent', async () => {
    const { names } = serve(SHARED, SHOWN);
    const user = render();
    const opened = vi
      .spyOn(HTMLInputElement.prototype, 'click')
      .mockImplementation(() => undefined);
    await user.click(await screen.findByRole('button', { name: 'Foto zum Profil' }));
    expect(opened).toHaveBeenCalledTimes(1);
    expect(screen.getByTestId('photo-to-profile-camera')).toHaveAttribute('capture', 'environment');
    take();
    const dialog = await screen.findByTestId('plant-photo-upload-dialog');
    await within(dialog).findByTestId('plant-photo-upload-preview');
    expect(dialog).toHaveTextContent('Wer das Profil sehen darf, sieht dann auch dieses Foto.');
    expect(await within(dialog).findByTestId('photo-alt-text')).toHaveTextContent(
      '„Foto von Mona“',
    );
    expect(names).toEqual([]);
  });

  it.each([
    [{ ...SHARED, effective_visibility: 'public' as const }, 'jeder im Internet sehen', true],
    [SHARED, 'Wer das Profil sehen darf, sieht dann auch dieses Foto.', true],
    [identity(), 'Das Profil sieht zurzeit nur dein Garten, also auch dieses Foto.', true],
    [
      { ...SHARED, status: 'paused' as const, effective_visibility: 'public' as const },
      'Auf dem Profil erscheint es jetzt nicht',
      false,
    ],
  ])('says who will see the photo, before it is sent', async (stored, text, isToBeChecked) => {
    serve(stored, SHOWN);
    render();
    await screen.findByTestId('photo-to-profile');
    take();
    const said = await screen.findByTestId('photo-seen-by');
    expect(said).toHaveTextContent(text);
    if (isToBeChecked) expect(said).toHaveTextContent('Schau vorher nach');
    else expect(said).not.toHaveTextContent('Schau vorher nach');
  });

  it('forgets a photo that is ready only after "Abbrechen", and shows the next one', async () => {
    const { names } = serve(SHARED, SHOWN);
    const first = new File(['a'], 'a.jpg', { type: 'image/jpeg' });
    const second = new File(['b'], 'b.jpg', { type: 'image/jpeg' });
    let finishFirst = () => undefined as void;
    camera.prepare.mockImplementationOnce(
      (file: File) => new Promise((done) => (finishFirst = () => done(prepared(file)))),
    );
    const revoked = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => undefined);
    const user = render();
    await screen.findByTestId('photo-to-profile');
    take(first);
    await user.click(await screen.findByTestId('plant-photo-upload-cancel'));
    await act(async () => finishFirst());
    expect(revoked).toHaveBeenCalledWith('blob:a.jpg');
    take(second);
    expect(await screen.findByTestId('plant-photo-upload-preview')).toHaveAttribute(
      'src',
      'blob:b.jpg',
    );
    expect(camera.prepare).toHaveBeenLastCalledWith(second, expect.anything());
    expect(names).toEqual([]);
  });

  it('shows the second photo although the first is ready only after it was taken', async () => {
    serve(SHARED, SHOWN);
    const second = new File(['b'], 'b.jpg', { type: 'image/jpeg' });
    let finishFirst = () => undefined as void;
    camera.prepare.mockImplementationOnce(
      (file: File) => new Promise((done) => (finishFirst = () => done(prepared(file)))),
    );
    const user = render();
    await screen.findByTestId('photo-to-profile');
    take();
    await user.click(await screen.findByTestId('plant-photo-upload-cancel'));
    take(second);
    await screen.findByTestId('plant-photo-upload-preview');
    await act(async () => finishFirst());
    expect(screen.getByTestId('plant-photo-upload-preview')).toHaveAttribute('src', 'blob:b.jpg');
  });

  it('lets somebody choose another photo instead of the first', async () => {
    serve(SHARED, SHOWN);
    const user = render();
    await screen.findByTestId('photo-to-profile');
    take();
    await screen.findByTestId('plant-photo-upload-preview');
    await user.click(screen.getByTestId('plant-photo-upload-retake'));
    await screen.findByTestId('image-capture-panel');
    await act(async () => void (await new Promise((done) => setTimeout(done, 20))));
    expect(screen.queryByTestId('plant-photo-upload-preview')).toBeNull();
  });
});

describe('„Zeigen“', () => {
  it('is the only step when own photos appear at once', async () => {
    const { sent, names } = serve(SHARED, SHOWN);
    await takeAndShow();
    expect(await notice()).toHaveTextContent('Das Foto steht jetzt auch auf dem Profil');
    expect(sent).toEqual([]);
    expect(names).toEqual(['photo.jpg']);
    expect(onUploaded).toHaveBeenCalledTimes(1);
  });

  it('releases just this photo when they do not (TC-055-051)', async () => {
    const { sent } = serve(SHARED, KEPT);
    await takeAndShow();
    await waitFor(async () => expect(await notice()).toHaveAttribute('data-place', 'shown'));
    expect(sent).toEqual(['public']);
  });

  it.each([
    [
      { ...SHARED, status: 'paused' as const },
      { ...KEPT, hidden_because: 'waiting' as const },
      'gerade nicht zu sehen',
    ],
    [{ ...SHARED, status: 'paused' as const }, KEPT, 'gerade nicht zu sehen'],
    [
      identity(),
      { ...KEPT, visibility: 'public' as const, hidden_because: 'profile' as const },
      'zurzeit nur dein Garten',
    ],
    [
      SHARED,
      { ...KEPT, visibility: 'public' as const, hidden_because: 'date' as const },
      'weil sein Tag verraten würde',
    ],
    [SHARED, null, 'siehst du gleich im Verlauf'],
  ])('says where the photo is when it cannot be shown', async (stored, event, text) => {
    const { sent } = serve(stored, event);
    await takeAndShow();
    expect(await notice()).toHaveTextContent(text);
    expect(screen.queryByTestId('photo-on-profile-change')).toBeNull();
    expect(sent).toEqual([]);
  });

  it.each([
    ['with the event', KEPT, ['public'], 'shown'],
    ['before there is one', null, [], 'unknown'],
  ])(
    'says so when the profile cannot be read, and goes on from there (%s)',
    async (_, event, asked, place) => {
      const { sent } = serve(SHARED, event);
      const user = render();
      await screen.findByTestId('photo-to-profile');
      server.use(http.get(`${PLANT}/identity`, NO_ANSWER, { once: true }));
      take();
      await screen.findByTestId('plant-photo-upload-preview');
      await user.click(screen.getByRole('button', { name: 'Zeigen' }));
      expect(await notice()).toHaveTextContent('Wir konnten gerade nicht nachsehen');
      expect(sent).toEqual([]);
      await user.click(screen.getByTestId('photo-on-profile-retry'));
      await waitFor(async () => expect(await notice()).toHaveAttribute('data-place', place));
      expect(sent).toEqual(asked);
    },
  );

  it('says that the plant has no profile any more', async () => {
    const { sent } = serve(SHARED, KEPT);
    const user = render();
    await screen.findByTestId('photo-to-profile');
    server.use(http.get(`${PLANT}/identity`, () => refusal(404, 'identity.not_found')));
    take();
    await screen.findByTestId('plant-photo-upload-preview');
    await user.click(screen.getByRole('button', { name: 'Zeigen' }));
    expect(await notice()).toHaveTextContent('diese Pflanze hat kein Profil mehr');
    expect(screen.queryByTestId('photo-on-profile-more')).toBeNull();
    expect(sent).toEqual([]);
  });

  it('asks about texts first, as the history does', async () => {
    const hint = { field: 'caption', hint: 'address', digest: 'd' };
    const { sent } = serve(SHARED, KEPT, [refusal(409, 'identity.text_hints', [hint])]);
    const user = await takeAndShow();
    await user.click(await screen.findByTestId('identity-hints-keep'));
    await waitFor(async () => expect(await notice()).toHaveAttribute('data-place', 'shown'));
    expect(sent).toEqual(['public', 'public']);
  });

  it.each([
    [
      () => refusal(409, 'WRITE_CONFLICT'),
      'Es ist nichts gespeichert, weil sich gerade etwas geändert hat',
    ],
    [NO_ANSWER, 'So ist es jetzt gespeichert'],
  ])('says what went wrong and can be tried again', async (answer, text) => {
    const { sent } = serve(SHARED, KEPT, [answer()]);
    const user = await takeAndShow();
    expect(await screen.findByTestId('photo-on-profile-problem')).toHaveTextContent(text);
    await user.click(screen.getByTestId('photo-on-profile-change'));
    await waitFor(async () => expect(await notice()).toHaveAttribute('data-place', 'shown'));
    expect(screen.queryByTestId('photo-on-profile-problem')).toBeNull();
    expect(sent).toEqual(['public', 'public']);
  });

  it('keeps the photo on the device without a connection, and says so', async () => {
    const { names } = serve(SHARED, SHOWN);
    const user = render();
    await screen.findByTestId('photo-to-profile');
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    act(() => void window.dispatchEvent(new Event('offline')));
    take();
    await screen.findByTestId('plant-photo-upload-preview');
    await user.click(screen.getByRole('button', { name: 'Zeigen' }));
    expect(
      await screen.findByText(
        /^Foto auf dem Gerät gespeichert\. Es wird übertragen, sobald du online bist/,
      ),
    ).toBeInTheDocument();
    expect(names).toEqual([]);
    expect(buffered.enqueue).toHaveBeenCalledWith(
      expect.objectContaining({
        bedName: 'Mona',
        write: expect.objectContaining({ kind: 'plantPhoto', plantKey: 'plant-1' }) as unknown,
      }),
    );
    expect(screen.queryByTestId('photo-on-profile')).toBeNull();
    expect(onUploaded).not.toHaveBeenCalled();
  });
});

describe('an upload in the gallery', () => {
  async function upload() {
    renderWithProviders(<PlantPhotoGallery plantInstanceKey="plant-1" />, {
      store: storeAs('grower'),
    });
    const user = userEvent.setup();
    await user.click(await screen.findByTestId('plant-photo-add-button'));
    const input = document.querySelector<HTMLInputElement>('input[type="file"]');
    fireEvent.change(input as HTMLInputElement, { target: { files: [SHOT] } });
    await screen.findByTestId('plant-photo-upload-preview');
    await user.click(screen.getByTestId('plant-photo-upload-confirm'));
    await waitFor(() => expect(screen.queryByTestId('plant-photo-upload-dialog')).toBeNull());
    return user;
  }

  it('says that the photo is on the profile, and takes it off again', async () => {
    const { sent } = serve(SHARED, SHOWN);
    const user = await upload();
    expect(await notice()).toHaveAttribute('data-place', 'shown');
    await user.click(screen.getByRole('button', { name: 'Nicht auf dem Profil zeigen' }));
    await waitFor(async () => expect(await notice()).toHaveAttribute('data-place', 'hidden'));
    expect(sent).toEqual(['internal']);
  });

  it('says that it is not, and shows it only when asked to', async () => {
    const { sent } = serve(SHARED, KEPT);
    const user = await upload();
    expect(await notice()).toHaveTextContent('nur in deinem Garten zu sehen');
    expect(sent).toEqual([]);
    await user.click(screen.getByRole('button', { name: 'Zeigen' }));
    await waitFor(async () => expect(await notice()).toHaveAttribute('data-place', 'shown'));
    expect(sent).toEqual(['public']);
  });

  it('says so when the profile cannot be read, and releases nothing on its own', async () => {
    const { sent } = serve(SHARED, KEPT);
    server.use(http.get(`${PLANT}/identity`, NO_ANSWER, { once: true }));
    const user = await upload();
    expect(await notice()).toHaveAttribute('data-place', 'unchecked');
    await user.click(screen.getByTestId('photo-on-profile-retry'));
    await waitFor(async () => expect(await notice()).toHaveAttribute('data-place', 'hidden'));
    expect(sent).toEqual([]);
  });

  it('says nothing new for a plant without a profile', async () => {
    serve(null, KEPT);
    let asked = 0;
    server.events.on('request:match', ({ request }) => {
      if (request.url.endsWith('/identity')) asked += 1;
    });
    await upload();
    await waitFor(() => expect(asked).toBe(1));
    await act(async () => void (await new Promise((done) => setTimeout(done, 30))));
    expect(screen.queryByTestId('photo-on-profile')).toBeNull();
    server.events.removeAllListeners();
  });
});
