import { describe, expect, it } from 'vitest';
import type { TFunction } from 'i18next';
import { ApiError } from '@/api/errors';
import { bedPhotoUploadError } from './bedPhotoMessages';

const t = ((key: string) => key) as unknown as TFunction;
const refused = (code: string) =>
  new ApiError({ error_id: 'e', error_code: code, message: 'x', details: [], timestamp: '', path: '', method: 'POST' }, 409);

describe('bedPhotoUploadError', () => {
  it.each([
    ['location.photo_limit_reached', 'pages.bed.photos.limitReached'],
    ['PHOTO_QUOTA_EXCEEDED', 'pages.bed.photos.quotaExceeded'],
    ['STORAGE_QUOTA_EXCEEDED', 'pages.bed.photos.quotaExceeded'],
    ['STORED_DOCUMENT_INVALID', null],
    ['WRITE_CONFLICT', null],
  ])('words the 409 %s by its code (#3496)', (code, key) => {
    expect(bedPhotoUploadError(t, refused(code))).toBe(key);
  });
});
