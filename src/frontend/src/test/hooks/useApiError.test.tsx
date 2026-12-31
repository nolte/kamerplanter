import { renderHook } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { SnackbarProvider } from 'notistack';
import { AxiosError, AxiosHeaders } from 'axios';
import { type ReactNode } from 'react';
import { useApiError } from '@/hooks/useApiError';
import { ApiError } from '@/api/errors';
import '@/i18n';

/** Build an AxiosError with an optional HTTP response, exercising the axios branch. */
function makeAxiosError(
  status?: number,
  data?: unknown,
  code?: string,
): AxiosError {
  const error = new AxiosError('request failed', code);
  if (status !== undefined) {
    error.response = {
      status,
      statusText: '',
      data,
      headers: {},
      config: { headers: new AxiosHeaders() },
    };
  }
  return error;
}

const mockEnqueue = vi.fn();
vi.mock('notistack', async () => {
  const actual = await vi.importActual('notistack');
  return {
    ...actual,
    useSnackbar: () => ({ enqueueSnackbar: mockEnqueue, closeSnackbar: vi.fn() }),
  };
});

function wrapper({ children }: { children: ReactNode }) {
  return <SnackbarProvider>{children}</SnackbarProvider>;
}

function makeApiError(code: string, message: string, details: Array<{ field: string; reason: string; code: string }> = [], status = 400) {
  return new ApiError(
    { error_id: 'err_1', error_code: code, message, details, timestamp: '', path: '/', method: 'GET' },
    status,
  );
}

describe('useApiError', () => {
  beforeEach(() => {
    mockEnqueue.mockClear();
  });

  it('handles ENTITY_NOT_FOUND error', () => {
    const { result } = renderHook(() => useApiError(), { wrapper });
    result.current.handleError(makeApiError('ENTITY_NOT_FOUND', 'Not found', [], 404));
    expect(mockEnqueue).toHaveBeenCalledWith(
      expect.any(String),
      expect.objectContaining({ variant: 'error' }),
    );
  });

  it('handles DUPLICATE_ENTRY error', () => {
    const { result } = renderHook(() => useApiError(), { wrapper });
    result.current.handleError(makeApiError('DUPLICATE_ENTRY', 'Duplicate', [], 409));
    expect(mockEnqueue).toHaveBeenCalled();
  });

  it('names a stale soil profile instead of the generic conflict (REQ-053 #2706)', () => {
    const { result } = renderHook(() => useApiError(), { wrapper });
    result.current.handleError(makeApiError('soil_profile.stale', 'stale', [], 409));
    expect(mockEnqueue).toHaveBeenCalledWith(
      expect.stringMatching(/soil analysis|Bodenanalyse/),
      expect.objectContaining({ variant: 'error' }),
    );
  });

  it.each([
    ['task.already_closed', 409, /already done|schon erledigt/],
    ['task.missing', 404, /no longer exists|gibt es nicht mehr/],
    ['client_event.payload_mismatch', 409, /different details|anderen Angaben/],
    ['client_event.deleted', 404, /deleted in the meantime|inzwischen gelöscht/],
  ])('names the completion conflict %s instead of the generic message (REQ-053 WP 9.3)', (code, status, text) => {
    const { result } = renderHook(() => useApiError(), { wrapper });
    result.current.handleError(makeApiError(code, 'conflict', [], status));
    expect(mockEnqueue).toHaveBeenCalledWith(
      expect.stringMatching(text),
      expect.objectContaining({ variant: 'error' }),
    );
  });

  it.each([
    ['slot.occupied', /stands on this planting spot already|steht schon eine Pflanze/],
    ['slot.already_planned', /reserved for a planned planting|für eine geplante Pflanzung reserviert/],
  ])('names the taken planting position %s instead of the generic conflict (REQ-053 V-25)', (code, text) => {
    const { result } = renderHook(() => useApiError(), { wrapper });
    result.current.handleError(makeApiError(code, 'refused', [], 409));
    expect(mockEnqueue).toHaveBeenCalledWith(
      expect.stringMatching(text),
      expect.objectContaining({ variant: 'error' }),
    );
  });

  it('handles VALIDATION_ERROR', () => {
    const { result } = renderHook(() => useApiError(), { wrapper });
    result.current.handleError(makeApiError('VALIDATION_ERROR', 'Invalid', [], 422));
    expect(mockEnqueue).toHaveBeenCalled();
  });

  it('handles network error', () => {
    const { result } = renderHook(() => useApiError(), { wrapper });
    const error = new Error('Network Error');
    result.current.handleError(error);
    expect(mockEnqueue).toHaveBeenCalled();
  });

  it('handles unknown error', () => {
    const { result } = renderHook(() => useApiError(), { wrapper });
    result.current.handleError('something unexpected');
    expect(mockEnqueue).toHaveBeenCalled();
  });

  it('forwards each field violation with its code, not the English reason (#1015)', () => {
    const { result } = renderHook(() => useApiError(), { wrapper });
    const error = makeApiError('VALIDATION_ERROR', 'Invalid', [
      { field: 'body.winter_action', reason: "Path B requires …; got 'fleece'.", code: 'WINTER_PATH_VIOLATION' },
    ], 422);
    const applyFieldViolation = vi.fn();
    result.current.handleError(error, applyFieldViolation);
    // The whole violation is forwarded — `code` above all — so the caller can
    // translate. The hook never renders the English `reason` itself.
    expect(applyFieldViolation).toHaveBeenCalledWith({
      field: 'winter_action',
      reason: "Path B requires …; got 'fleece'.",
      code: 'WINTER_PATH_VIOLATION',
    });
  });

  it('notifies once whether or not the caller rendered the violation', () => {
    const { result } = renderHook(() => useApiError(), { wrapper });
    const error = makeApiError('VALIDATION_ERROR', 'Invalid', [
      { field: 'body.name', reason: 'Required', code: 'value_error' },
    ], 422);
    // Caller renders the field (returns true): still exactly one toast.
    result.current.handleError(error, () => true);
    expect(mockEnqueue).toHaveBeenCalledTimes(1);
  });

  it('degrades an unrenderable violation to the toast, not to English (#1015)', () => {
    const { result } = renderHook(() => useApiError(), { wrapper });
    const error = makeApiError('VALIDATION_ERROR', 'Invalid', [
      { field: 'body.name', reason: 'Required', code: 'value_error' },
    ], 422);
    // Caller cannot translate the code and returns falsy: the hook must still
    // raise a toast, and the English reason must never be surfaced.
    const applyFieldViolation = vi.fn(() => false);
    result.current.handleError(error, applyFieldViolation);
    expect(applyFieldViolation).toHaveBeenCalledTimes(1);
    expect(mockEnqueue).toHaveBeenCalledTimes(1);
    expect(mockEnqueue).not.toHaveBeenCalledWith(
      'Required',
      expect.anything(),
    );
  });

  it('handles INTERNAL_ERROR', () => {
    const { result } = renderHook(() => useApiError(), { wrapper });
    result.current.handleError(makeApiError('INTERNAL_ERROR', 'boom', [], 500));
    expect(mockEnqueue).toHaveBeenCalled();
  });

  it.each([
    ['FORBIDDEN', 403],
    ['CONFLICT', 409],
    ['PAYLOAD', 413],
    ['UNMAPPED', 418],
  ])('falls back to the status code for unmapped error code %s', (_label, status) => {
    const { result } = renderHook(() => useApiError(), { wrapper });
    result.current.handleError(makeApiError('SOMETHING_NEW', 'msg', [], status));
    expect(mockEnqueue).toHaveBeenCalled();
  });

  it('shows the detail for VALIDATION_ERROR with a non-English message', () => {
    const { result } = renderHook(() => useApiError(), { wrapper });
    result.current.handleError(makeApiError('VALIDATION_ERROR', 'Wert zu klein', [], 422));
    expect(mockEnqueue).toHaveBeenCalled();
  });

  it('handles an axios timeout (ECONNABORTED)', () => {
    const { result } = renderHook(() => useApiError(), { wrapper });
    result.current.handleError(makeAxiosError(undefined, undefined, 'ECONNABORTED'));
    expect(mockEnqueue).toHaveBeenCalled();
  });

  it.each([403, 404, 409, 413, 500, 502])(
    'maps axios response status %i without an error envelope',
    (status) => {
      const { result } = renderHook(() => useApiError(), { wrapper });
      result.current.handleError(makeAxiosError(status));
      expect(mockEnqueue).toHaveBeenCalled();
    },
  );

  it('extracts a 422 detail string from the axios response body', () => {
    const { result } = renderHook(() => useApiError(), { wrapper });
    result.current.handleError(makeAxiosError(422, { detail: 'Feld fehlt' }));
    expect(mockEnqueue).toHaveBeenCalled();
  });

  it('falls back to a generic 422 message when no detail is present', () => {
    const { result } = renderHook(() => useApiError(), { wrapper });
    result.current.handleError(makeAxiosError(422, {}));
    expect(mockEnqueue).toHaveBeenCalled();
  });

  it('treats a 4xx without a specific mapping as unknown', () => {
    const { result } = renderHook(() => useApiError(), { wrapper });
    result.current.handleError(makeAxiosError(400));
    expect(mockEnqueue).toHaveBeenCalled();
  });

  it('reports a network error when axios has no response', () => {
    const { result } = renderHook(() => useApiError(), { wrapper });
    result.current.handleError(makeAxiosError());
    expect(mockEnqueue).toHaveBeenCalled();
  });

  it('returns a referentially stable object across rerenders', () => {
    const { result, rerender } = renderHook(() => useApiError(), { wrapper });
    const first = result.current;
    rerender();
    // FRONTEND.md §6.1: the returned object MUST be useMemo-stabilised so that
    // consumers placing it in dependency arrays do not re-run effects on every render.
    expect(result.current).toBe(first);
    expect(result.current.handleError).toBe(first.handleError);
  });
});

describe('useApiError — quota refusals (REQ-056 §6.2/§7.2, AK-45)', () => {
  beforeEach(async () => {
    mockEnqueue.mockClear();
    const i18n = (await import('i18next')).default;
    await i18n.changeLanguage('de');
  });

  it.each([
    ['ORGANIZATION_LIMIT_REACHED', 422, 'keine weitere Organisation'],
    ['MEMBER_LIMIT_REACHED', 422, 'Höchstzahl an Mitgliedern'],
    ['SERVICE_ACCOUNT_LIMIT_REACHED', 422, 'Höchstzahl an Dienstkonten'],
    ['STORAGE_QUOTA_EXCEEDED', 409, 'Speicherplatz des Gartens'],
    ['PHOTO_QUOTA_EXCEEDED', 409, 'Höchstzahl an Fotos'],
  ])('explains %s in German instead of the English message or a generic conflict', (code, status, text) => {
    const { result } = renderHook(() => useApiError(), { wrapper });
    result.current.handleError(makeApiError(code, 'English backend message', [], status));
    expect(mockEnqueue).toHaveBeenCalledTimes(1);
    const [message] = mockEnqueue.mock.calls[0];
    expect(message).toContain(text);
    expect(message).not.toContain('English backend message');
  });
});

describe('useApiError — a second shared catalogue entry (F-55)', () => {
  const part = (code: string, display_name = '', display_name_de = '') => ({ code, display_name, display_name_de });
  const cultivar = [part('Solanum lycopersicum'), part('Roma')];
  const phase = [part('Ocimum basilicum'), part('flowering', 'Flowering')];

  it.each([
    ['de', cultivar, 'Im gemeinsamen Katalog gibt es schon „Solanum lycopersicum / Roma“.'],
    ['en', cultivar, 'The shared catalogue already has “Solanum lycopersicum / Roma”.'],
    ['de', phase, 'Im gemeinsamen Katalog gibt es schon „Ocimum basilicum / Blüte“.'],
    ['en', phase, 'The shared catalogue already has “Ocimum basilicum / Flowering”.'],
  ])('names the entry there is in %s', async (language, existing_parts, text) => {
    mockEnqueue.mockClear();
    await (await import('i18next')).default.changeLanguage(language);
    const existing = existing_parts.map(({ code }) => code).join(' / ');
    const detail = { field: 'name', reason: 'taken', code: 'DUPLICATE_ENTRY', existing, existing_parts };
    const { result } = renderHook(() => useApiError(), { wrapper });

    result.current.handleError(makeApiError('DUPLICATE_ENTRY', 'English backend message', [detail], 409));

    expect(mockEnqueue.mock.calls.map(([message]) => message)).toEqual([text]);
  });
});
