import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link as RouterLink } from 'react-router-dom';
import Alert from '@mui/material/Alert';
import AlertTitle from '@mui/material/AlertTitle';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Chip from '@mui/material/Chip';
import LinearProgress from '@mui/material/LinearProgress';
import Skeleton from '@mui/material/Skeleton';
import Typography from '@mui/material/Typography';
import AssignmentTurnedInIcon from '@mui/icons-material/AssignmentTurnedIn';
import VerifiedIcon from '@mui/icons-material/Verified';
import GppMaybeIcon from '@mui/icons-material/GppMaybe';
import HourglassEmptyIcon from '@mui/icons-material/HourglassEmpty';
import RemoveModeratorOutlinedIcon from '@mui/icons-material/RemoveModeratorOutlined';
import { getTenantImport } from '@/api/endpoints/adminTenantImports';
import { isApiError } from '@/api/errors';
import type { TenantImport, TenantImportStatus } from '@/api/types';
import { formatDateTime, formatNumber } from '@/utils/formatting';
import { catalogueEntryText, reasonsOf } from '@/utils/catalogueRefusal';
import { compareCodes } from '@/utils/compareCodes';
import { failureCodeKey, isActiveImport, isWrittenReportEntry } from '@/utils/tenantImport';

/** How often the card asks again while the import is on its way. */
export const TENANT_IMPORT_POLL_MS = 3000;

const STATUS_COLORS: Readonly<
  Record<TenantImportStatus, 'default' | 'info' | 'success' | 'error' | 'warning'>
> = {
  pending: 'info',
  validating: 'info',
  awaiting_start: 'warning',
  queued: 'info',
  running: 'info',
  completed: 'success',
  failed: 'error',
  cleanup_pending: 'warning',
  expired: 'default',
};

/** States before a start: no plan is chosen yet, so the card names none. */
const BEFORE_START: ReadonlySet<TenantImportStatus> = new Set([
  'pending',
  'validating',
  'awaiting_start',
]);

/** What the card hands to its `children`: the record it shows and how to change it. */
interface TenantImportCardContext {
  record: TenantImport;
  /** Show a record a write answered with (confirm, start) at once; polling resumes if it is active. */
  replace: (record: TenantImport) => void;
  /** Read the record again (e.g. after a refusal that says the state changed). */
  reload: () => Promise<void>;
  /**
   * Move the focus to the card's heading — after a start the admin asked for, whose form then
   * leaves the page. Never called for a poll: an update the admin did not cause keeps the focus.
   */
  focusStatus: () => void;
}

type LoadState =
  | { status: 'loading' }
  | { status: 'notFound' }
  | { status: 'error' }
  | { status: 'data'; record: TenantImport };

interface TenantImportStatusCardProps {
  /** Key of the import request (`TenantImportResponse.key`). */
  importKey: string;
  /** The record the upload answered with, shown at once instead of a skeleton. */
  initial?: TenantImport | null;
  /** Hides the card and forgets the import (it stays on the server). */
  onDismiss: () => void;
  /** Called when the record's state changes (a start, the end of a run) — the page's list reads again. */
  onStatusChange?: (status: TenantImportStatus) => void;
  /**
   * Rendered below the status once the record is loaded — the pre-check preview with its
   * confirmation, mapping and start (F-17). Outside the card's live region, so a form inside is
   * not read out on every keystroke.
   */
  children?: (context: TenantImportCardContext) => ReactNode;
}

/**
 * Progress and report of one tenant import (REQ-056 §8.4, §15 "Fortschritt, Bericht").
 *
 * Polls `GET /admin/platform/tenant-imports/{key}` every {@link TENANT_IMPORT_POLL_MS} ms while the
 * import is `pending`, `validating` or `running`; a failed read keeps the last state and the
 * polling. Once completed it shows the rows written per collection (counts only — the server keeps
 * no contents) and links the new garden; a failure is explained by its code and the entries it
 * names (at most 200 identifiers from the archive, never a content — REQ-056 §8.4 v1.9). Since the
 * upload answer no longer opens the archive, an import whose archive turns out to be damaged ends
 * here, not at the upload. Whether the archive carried this installation's signature is shown once
 * the background run has read it: an unsigned archive is imported, but its contents were not
 * proven to come from here. An import that ended before its run read the signature (a damaged
 * archive, a run that was given up) says "not checked" — not the hourglass of one still on its way.
 */
export default function TenantImportStatusCard({
  importKey,
  initial,
  onDismiss,
  onStatusChange,
  children,
}: TenantImportStatusCardProps) {
  const { t } = useTranslation();
  const [state, setState] = useState<LoadState>(() =>
    initial && initial.key === importKey
      ? { status: 'data', record: initial }
      : { status: 'loading' },
  );

  const headingRef = useRef<HTMLHeadingElement>(null);
  // Every read and every replacement takes a number; only the newest may write the state, so a
  // slow poll that answers after a start (or after a newer poll) cannot bring back an older record.
  const sequence = useRef(0);

  const load = useCallback(async () => {
    const id = ++sequence.current;
    try {
      const record = await getTenantImport(importKey);
      if (id !== sequence.current) return;
      setState({ status: 'data', record });
    } catch (error) {
      if (id !== sequence.current) return;
      if (isApiError(error) && error.statusCode === 404) {
        setState({ status: 'notFound' });
        return;
      }
      setState((previous) => (previous.status === 'data' ? previous : { status: 'error' }));
    }
  }, [importKey]);

  useEffect(() => {
    void load(); // eslint-disable-line react-hooks/set-state-in-effect -- async function, setState is after await
  }, [load]);

  const replace = useCallback((record: TenantImport) => {
    sequence.current += 1;
    setState({ status: 'data', record });
  }, []);

  const focusStatus = useCallback(() => {
    headingRef.current?.focus();
  }, []);

  const active = state.status === 'data' && isActiveImport(state.record.status);
  const shownStatus = state.status === 'data' ? state.record.status : null;

  // The first state counts as a change too: the list may still show an older one.
  useEffect(() => {
    if (shownStatus !== null) onStatusChange?.(shownStatus);
  }, [shownStatus, onStatusChange]);

  // The next read is scheduled only once the previous one answered: reads never overlap.
  useEffect(() => {
    if (!active) return undefined;
    let cancelled = false;
    let timer: number | undefined;
    const schedule = () => {
      timer = window.setTimeout(() => {
        void load().finally(() => {
          if (!cancelled) schedule();
        });
      }, TENANT_IMPORT_POLL_MS);
    };
    schedule();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [active, load]);

  const reportRows = useMemo(() => {
    if (state.status !== 'data') return [];
    return Object.entries(state.record.report).sort(([a], [b]) => compareCodes(a, b));
  }, [state]);

  /** Only what was written: skipped and rebuilt rows and parts not imported are listed, never counted (F-16, F-34). */
  const total = useMemo(
    () =>
      reportRows.reduce((sum, [key, count]) => (isWrittenReportEntry(key) ? sum + count : sum), 0),
    [reportRows],
  );

  /** What the failure names (REQ-056 §8.4 v1.9); an older record carries only the catalogue list. */
  const failureEntries = useMemo(() => {
    if (state.status !== 'data') return [];
    const { failure_entries: entries, missing_catalog_entries: missing } = state.record;
    const refusals = state.record.catalogue_refusals ?? [];
    if (refusals.length > 0) {
      return refusals.map(({ catalogue, name, reason }) =>
        t('pages.tenantImports.status.catalogueRefusal', {
          entry: catalogueEntryText(catalogue, name, t),
          reason: t(`enums.catalogueRefusalReason.${reason}`),
        }),
      );
    }
    return entries.length > 0 ? entries : missing;
  }, [state, t]);

  /** What to do, once per reason: it differs, e.g. an entry of an own species cannot be created here. */
  const advice = useMemo(
    () =>
      state.status === 'data'
        ? reasonsOf(state.record.catalogue_refusals ?? []).map((reason) =>
            t(`pages.tenantImports.status.catalogueAdvice.${reason}`),
          )
        : [],
    [state, t],
  );

  const verified = state.status === 'data' ? state.record.verified : null;

  return (
    <Card sx={{ mb: 3 }} data-testid="tenant-import-status-card">
      <CardContent>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5, mb: 1, flexWrap: 'wrap' }}>
          <AssignmentTurnedInIcon color="primary" aria-hidden />
          <Typography
            ref={headingRef}
            tabIndex={-1}
            variant="h6"
            component="h2"
            sx={{ flex: 1, '&:focus-visible': { outline: 2, outlineColor: 'primary.main' } }}
            data-testid="tenant-import-status-title"
          >
            {t('pages.tenantImports.status.title')}
          </Typography>
          {state.status === 'data' && (
            <Chip
              label={t(`enums.tenantImportStatus.${state.record.status}`)}
              color={STATUS_COLORS[state.record.status]}
              data-testid="tenant-import-status-chip"
            />
          )}
        </Box>
        <Typography
          variant="body2"
          color="text.secondary"
          sx={{ mb: 2, fontFamily: 'monospace', wordBreak: 'break-all' }}
        >
          {t('pages.tenantImports.status.key', { key: importKey })}
        </Typography>

        {state.status === 'loading' && (
          <Box aria-busy="true" data-testid="loading-skeleton">
            <Skeleton variant="rounded" height={48} sx={{ mb: 1 }} />
            <Skeleton variant="rounded" height={48} />
          </Box>
        )}

        {state.status === 'notFound' && (
          <Alert severity="warning" data-testid="tenant-import-not-found">
            {t('pages.tenantImports.status.notFound')}
          </Alert>
        )}

        {state.status === 'error' && (
          <Alert
            severity="warning"
            data-testid="tenant-import-load-error"
            action={
              <Button
                color="inherit"
                size="small"
                onClick={() => {
                  setState({ status: 'loading' });
                  void load();
                }}
                data-testid="tenant-import-retry"
                sx={{ minHeight: 44 }}
              >
                {t('common.retry')}
              </Button>
            }
          >
            {t('pages.tenantImports.status.loadFailed')}
          </Alert>
        )}

        {state.status === 'data' && (
          <Box aria-live="polite" data-testid="tenant-import-status-body">
            {active && (
              <Box sx={{ mb: 2 }}>
                <LinearProgress aria-label={t('pages.tenantImports.status.progressLabel')} />
                <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
                  {t(`pages.tenantImports.status.activeInfo.${state.record.status}`)}
                </Typography>
                {state.record.status === 'running' && state.record.phase && (
                  <Typography
                    variant="body2"
                    sx={{ mt: 0.5, fontWeight: 500 }}
                    data-testid="tenant-import-phase"
                  >
                    {t('pages.tenantImports.status.phase', {
                      phase: t(`pages.tenantImports.list.phase.${state.record.phase}`),
                    })}
                  </Typography>
                )}
              </Box>
            )}

            <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, mb: 2 }}>
              {verified === null ? (
                <Chip
                  size="small"
                  variant="outlined"
                  icon={active ? <HourglassEmptyIcon /> : <RemoveModeratorOutlinedIcon />}
                  label={
                    active
                      ? t('pages.tenantImports.status.verificationPending')
                      : t('pages.tenantImports.status.verificationSkipped')
                  }
                  data-testid="tenant-import-verified"
                />
              ) : (
                <Chip
                  size="small"
                  variant="outlined"
                  icon={verified ? <VerifiedIcon /> : <GppMaybeIcon />}
                  color={verified ? 'success' : 'warning'}
                  label={
                    verified
                      ? t('pages.tenantImports.status.verified')
                      : t('pages.tenantImports.status.unverified')
                  }
                  data-testid="tenant-import-verified"
                />
              )}
              {!BEFORE_START.has(state.record.status) && state.record.status !== 'expired' && (
                <Chip
                  size="small"
                  variant="outlined"
                  label={t('pages.tenantImports.status.plan', {
                    plan: state.record.plan_key ?? t('pages.tenantImports.form.planDefault'),
                  })}
                  data-testid="tenant-import-plan"
                />
              )}
            </Box>
            {(state.record.source_name || state.record.source_slug) && (
              <Typography
                variant="body2"
                sx={{ mb: 1, wordBreak: 'break-word' }}
                data-testid="tenant-import-origin"
              >
                {t('pages.tenantImports.status.origin', {
                  name: state.record.source_name ?? state.record.source_slug ?? '',
                  slug: state.record.source_slug ?? '—',
                })}
              </Typography>
            )}
            {verified === false && (
              <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                {t('pages.tenantImports.status.unverifiedHint')}
              </Typography>
            )}

            <Typography variant="body2" sx={{ mb: 2 }}>
              {t('pages.tenantImports.status.requestedAt', {
                date: formatDateTime(state.record.requested_at),
              })}
              {state.record.completed_at &&
                ` · ${t('pages.tenantImports.status.completedAt', { date: formatDateTime(state.record.completed_at) })}`}
            </Typography>

            {state.record.status === 'completed' && (
              <Alert severity="success" sx={{ mb: 2 }} data-testid="tenant-import-completed">
                <AlertTitle>{t('pages.tenantImports.status.completedTitle')}</AlertTitle>
                {t('pages.tenantImports.status.completedInfo', {
                  count: total,
                  formatted: formatNumber(total),
                })}
                {state.record.target_tenant_key && (
                  <Box sx={{ mt: 1 }}>
                    <Button
                      component={RouterLink}
                      to={`/admin/tenants/${encodeURIComponent(state.record.target_tenant_key)}`}
                      variant="outlined"
                      color="inherit"
                      size="small"
                      sx={{ minHeight: 44 }}
                      data-testid="tenant-import-open-tenant"
                    >
                      {t('pages.tenantImports.status.openTenant')}
                    </Button>
                  </Box>
                )}
              </Alert>
            )}

            {(state.record.status === 'failed' || state.record.status === 'cleanup_pending') && (
              <Alert
                severity={state.record.status === 'failed' ? 'error' : 'warning'}
                sx={{ mb: 2 }}
                data-testid="tenant-import-failed"
              >
                <AlertTitle>
                  {state.record.status === 'failed'
                    ? t('pages.tenantImports.status.failedTitle')
                    : t('pages.tenantImports.status.cleanupPendingTitle')}
                </AlertTitle>
                {t(`pages.tenantImports.failure.${failureCodeKey(state.record.failure_reason)}`, {
                  code: state.record.failure_reason ?? '—',
                })}
                {state.record.status === 'cleanup_pending' && (
                  <Typography variant="body2" sx={{ mt: 1 }}>
                    {t('pages.tenantImports.status.cleanupPendingInfo')}
                  </Typography>
                )}
                {failureEntries.length > 0 && (
                  <FailureEntries entries={failureEntries} advice={advice} />
                )}
              </Alert>
            )}

            {state.record.status === 'expired' && (
              <Alert severity="info" sx={{ mb: 2 }} data-testid="tenant-import-expired">
                <AlertTitle>{t('pages.tenantImports.status.expiredTitle')}</AlertTitle>
                {t('pages.tenantImports.status.expiredInfo')}
              </Alert>
            )}

            {state.record.status === 'awaiting_start' && state.record.failure_reason && (
              <Alert severity="warning" sx={{ mb: 2 }} data-testid="tenant-import-last-run-failed">
                <AlertTitle>{t('pages.tenantImports.status.lastRunFailedTitle')}</AlertTitle>
                {t(`pages.tenantImports.failure.${failureCodeKey(state.record.failure_reason)}`, {
                  code: state.record.failure_reason,
                })}
                <Typography variant="body2" sx={{ mt: 1 }}>
                  {t('pages.tenantImports.status.lastRunFailedInfo')}
                </Typography>
                {failureEntries.length > 0 && (
                  <FailureEntries entries={failureEntries} advice={advice} />
                )}
              </Alert>
            )}

            {reportRows.length > 0 && (
              <>
                <Typography variant="subtitle2" component="h3" sx={{ mb: 1 }}>
                  {t('pages.tenantImports.status.reportTitle')}
                </Typography>
                <Box
                  component="dl"
                  sx={{
                    display: 'grid',
                    gridTemplateColumns: 'minmax(0, 1fr) auto',
                    columnGap: 2,
                    rowGap: 0.5,
                    m: 0,
                  }}
                  data-testid="tenant-import-report"
                >
                  {reportRows.map(([collection, count]) => (
                    <Box
                      key={collection}
                      sx={{ display: 'contents' }}
                      data-testid={`tenant-import-report-row-${collection}`}
                    >
                      <Typography
                        component="dt"
                        variant="body2"
                        sx={{ fontFamily: 'monospace', wordBreak: 'break-all' }}
                      >
                        {collection}
                      </Typography>
                      <Typography component="dd" variant="body2" sx={{ m: 0, textAlign: 'right' }}>
                        {formatNumber(count)}
                      </Typography>
                    </Box>
                  ))}
                </Box>
              </>
            )}
          </Box>
        )}

        {state.status === 'data' &&
          // eslint-disable-next-line react-hooks/refs -- the callbacks read their refs only when called (event handlers, async reads), never during render
          children?.({ record: state.record, replace, reload: load, focusStatus })}

        {/* While the import runs it is not dismissed; the list below names it too (F-33). */}
        {!active && (
          <Box sx={{ mt: 2 }}>
            <Button onClick={onDismiss} sx={{ minHeight: 44 }} data-testid="tenant-import-dismiss">
              {t('pages.tenantImports.status.dismiss')}
            </Button>
          </Box>
        )}
      </CardContent>
    </Card>
  );
}

/** The entries a failure names — identifiers from the archive, never a content. */
function FailureEntries({
  entries,
  advice,
}: {
  entries: readonly string[];
  advice: readonly string[];
}) {
  const { t } = useTranslation();
  return (
    <>
      {advice.map((text) => (
        <Typography key={text} variant="body2" sx={{ mt: 1 }} data-testid="tenant-import-advice">
          {text}
        </Typography>
      ))}
      <Typography variant="body2" component="p" sx={{ mt: 1, fontWeight: 500 }}>
        {t('pages.tenantImports.status.failureEntriesTitle', { count: entries.length })}
      </Typography>
      <Box
        component="ul"
        sx={{ m: 0, mt: 0.5, pl: 2.5, fontFamily: 'monospace', wordBreak: 'break-all' }}
        data-testid="tenant-import-missing-entries"
      >
        {entries.map((entry, index) => (
          <li key={`${index}-${entry}`}>{entry}</li>
        ))}
      </Box>
    </>
  );
}
