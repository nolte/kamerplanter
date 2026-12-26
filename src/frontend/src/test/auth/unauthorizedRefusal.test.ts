import { describe, expect, it } from 'vitest';
import { AxiosError, AxiosHeaders } from 'axios';
import { ApiError } from '@/api/errors';
import type { ApiErrorResponse } from '@/api/types';
import { isActRefusal } from '@/auth/unauthorizedRefusal';

/** #3140 — which 401 answers refuse an act (the page's to answer) rather than the session. */

function apiError(code: string): ApiError {
  return new ApiError(
    {
      error_id: 'e',
      error_code: code,
      message: 'x',
      details: [],
      timestamp: '',
      path: '/',
      method: 'POST',
    } as ApiErrorResponse,
    401,
  );
}

function axiosError(data: unknown): AxiosError {
  const config = { headers: new AxiosHeaders() };
  return new AxiosError('401', 'ERR_BAD_REQUEST', config, null, {
    status: 401,
    statusText: 'Unauthorized',
    headers: {},
    config,
    data,
  });
}

describe('isActRefusal', () => {
  it.each(['IMPORT_CONFIRMATION_REQUIRED', 'STEP_UP_CODE_REQUIRED', 'STEP_UP_LOCKED'])(
    'is an act refusal: %s (mapped or raw)',
    (code) => {
      expect(isActRefusal(apiError(code))).toBe(true);
      expect(isActRefusal(axiosError({ error_code: code }))).toBe(true);
    },
  );

  it('leaves UNAUTHORIZED, a body without envelope and non-HTTP errors to the session handling', () => {
    expect(isActRefusal(apiError('UNAUTHORIZED'))).toBe(false);
    expect(isActRefusal(axiosError({ error_code: 'UNAUTHORIZED' }))).toBe(false);
    expect(isActRefusal(axiosError('<html>401</html>'))).toBe(false);
    expect(isActRefusal(axiosError({ error_code: 7 }))).toBe(false);
    expect(isActRefusal(new Error('x'))).toBe(false);
  });
});
