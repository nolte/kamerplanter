import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Chip from '@mui/material/Chip';
import Typography from '@mui/material/Typography';
import DataTable, { type Column } from '@/components/common/DataTable';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import MobileCard from '@/components/common/MobileCard';
import {
  TENANT_IMPORT_LIST_PAGE_SIZE,
  listTenantImports,
} from '@/api/endpoints/adminTenantImports';
import type { TenantImportListEntry, TenantImportStatus } from '@/api/types';
import { catalogueRefusalsOf, refusalLines } from '@/utils/catalogueRefusal';
import { formatDateTime } from '@/utils/formatting';
import { isActiveImport } from '@/utils/tenantImport';

/** How often the list reads again while one of its entries is on its way (pre-check or run). */
export const TENANT_IMPORT_LIST_POLL_MS = 5000;

/** The most entries one read may ask for (`limit` ≤ 200 on the server). */
const MAX_READ = 200;

/** Entries a failure names that the list shows before "+N more" — the status card shows all. */
const SHOWN_ENTRIES = 3;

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

type LoadState =
  | { status: 'loading' }
  | { status: 'error' }
  | { status: 'data'; rows: TenantImportListEntry[]; more: boolean };

interface TenantImportListProps {
  /** Show the record in the status card above (preview, confirmation, start, failure in full). */
  onOpen: (importKey: string) => void;
  /** Changes whenever the page learned that a record changed (an upload, a start): read again. */
  refreshKey: string | number;
}

/**
 * Admin › Imports — every pre-check and import, newest upload first (F-33, REQ-056 §15).
 *
 * Per entry the upload date, the source (name and short name of the archived garden), the target
 * garden, the uploading and the starting admin, the state — with the phase of a running import —
 * and the failure code with the first entries it names. Never a member name: the server sends none;
 * the names stay behind the admin's own confirmation in the status card. A pre-check that failed on
 * the archive is an entry; a refused upload (role, size, step-up) is none — it is only in the
 * security audit. Entries go 30 days after their end, a pre-checked archive nobody started expires
 * 24 hours after its upload.
 *
 * Reads the first page and "more" on demand; while an entry is on its way it reads every page it
 * shows again every {@link TENANT_IMPORT_LIST_POLL_MS} ms. A table on wide screens, cards on phones.
 */
export default function TenantImportList({ onOpen, refreshKey }: TenantImportListProps) {
  const { t } = useTranslation();
  const [state, setState] = useState<LoadState>({ status: 'loading' });
  const shown = useRef(TENANT_IMPORT_LIST_PAGE_SIZE);
  // Only the newest read may write the state: a slow poll never brings back an older list.
  const sequence = useRef(0);

  const load = useCallback(async () => {
    const id = ++sequence.current;
    const limit = Math.min(shown.current, MAX_READ);
    try {
      const rows = await listTenantImports(0, limit);
      if (id !== sequence.current) return;
      setState({ status: 'data', rows, more: rows.length === limit && limit < MAX_READ });
    } catch {
      if (id !== sequence.current) return;
      setState((previous) => (previous.status === 'data' ? previous : { status: 'error' }));
    }
  }, []);

  // Read again whenever the page says a record changed (refreshKey); the read itself sets the state.
  useEffect(() => {
    void load();
  }, [load, refreshKey]);

  const active = state.status === 'data' && state.rows.some((row) => isActiveImport(row.status));

  useEffect(() => {
    if (!active) return undefined;
    let cancelled = false;
    let timer: number | undefined;
    const schedule = () => {
      timer = window.setTimeout(() => {
        void load().finally(() => {
          if (!cancelled) schedule();
        });
      }, TENANT_IMPORT_LIST_POLL_MS);
    };
    schedule();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [active, load]);

  const showMore = () => {
    shown.current = Math.min(shown.current + TENANT_IMPORT_LIST_PAGE_SIZE, MAX_READ);
    void load();
  };

  const columns = useMemo<Column<TenantImportListEntry>[]>(
    () => [
      {
        id: 'requested_at',
        label: t('pages.tenantImports.list.date'),
        render: (row) => (
          <Typography variant="body2" data-testid={`tenant-import-row-${row.key}`}>
            {formatDateTime(row.requested_at)}
          </Typography>
        ),
        sortable: false,
      },
      {
        id: 'source',
        label: t('pages.tenantImports.list.source'),
        render: (row) => <GardenName name={row.source_name} slug={row.source_slug} />,
        sortable: false,
      },
      {
        id: 'target',
        label: t('pages.tenantImports.list.target'),
        render: (row) => <GardenName name={row.target_tenant_name} slug={row.target_tenant_slug} />,
        sortable: false,
        hideBelowBreakpoint: 'lg',
      },
      {
        id: 'admins',
        label: t('pages.tenantImports.list.admins'),
        render: (row) => <Admins row={row} />,
        sortable: false,
        hideBelowBreakpoint: 'lg',
      },
      {
        id: 'status',
        label: t('pages.tenantImports.list.status'),
        render: (row) => <StatusCell row={row} />,
        sortable: false,
      },
      {
        id: 'failure',
        label: t('pages.tenantImports.list.failure'),
        render: (row) => <FailureCell row={row} />,
        sortable: false,
        hideBelowBreakpoint: 'md',
      },
      {
        id: 'actions',
        label: t('pages.tenantImports.list.actions'),
        align: 'right',
        render: (row) => <OpenButton row={row} onOpen={onOpen} />,
        sortable: false,
        searchable: false,
      },
    ],
    [t, onOpen],
  );

  return (
    <Card sx={{ mb: 3 }} data-testid="tenant-import-list">
      <CardContent>
        <Typography variant="h6" component="h2" sx={{ mb: 1 }}>
          {t('pages.tenantImports.list.title')}
        </Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          {t('pages.tenantImports.list.intro')}
        </Typography>

        {state.status === 'loading' && <LoadingSkeleton variant="table" rows={3} />}

        {state.status === 'error' && (
          <Alert
            severity="warning"
            data-testid="tenant-import-list-error"
            action={
              <Button
                color="inherit"
                size="small"
                onClick={() => {
                  setState({ status: 'loading' });
                  void load();
                }}
                data-testid="tenant-import-list-retry"
                sx={{ minHeight: 44 }}
              >
                {t('common.retry')}
              </Button>
            }
          >
            {t('pages.tenantImports.list.loadFailed')}
          </Alert>
        )}

        {state.status === 'data' && (
          <>
            <DataTable
              columns={columns}
              rows={state.rows}
              getRowKey={(row) => row.key}
              variant="simple"
              ariaLabel={t('pages.tenantImports.list.title')}
              emptyMessage={t('pages.tenantImports.list.empty')}
              sectionTestId="tenant-imports-table"
              mobileCardRenderer={(row) => (
                <MobileCard
                  title={
                    <span data-testid={`tenant-import-row-${row.key}`}>
                      {formatDateTime(row.requested_at)}
                    </span>
                  }
                  titleId="requested_at"
                  chips={[{ id: 'status', content: <StatusCell row={row} /> }]}
                  fields={[
                    {
                      id: 'source',
                      label: t('pages.tenantImports.list.source'),
                      value: <GardenName name={row.source_name} slug={row.source_slug} />,
                    },
                    {
                      id: 'target',
                      label: t('pages.tenantImports.list.target'),
                      value: (
                        <GardenName name={row.target_tenant_name} slug={row.target_tenant_slug} />
                      ),
                    },
                    {
                      id: 'admins',
                      label: t('pages.tenantImports.list.admins'),
                      value: <Admins row={row} />,
                    },
                    ...(row.failure_reason
                      ? [
                          {
                            id: 'failure',
                            label: t('pages.tenantImports.list.failure'),
                            value: <FailureCell row={row} />,
                          },
                        ]
                      : []),
                  ]}
                  trailing={<OpenButton row={row} onOpen={onOpen} />}
                />
              )}
            />
            {state.more && (
              <Box sx={{ mt: 2 }}>
                <Button
                  onClick={showMore}
                  sx={{ minHeight: 44 }}
                  data-testid="tenant-import-list-more"
                >
                  {t('pages.tenantImports.list.more')}
                </Button>
              </Box>
            )}
          </>
        )}
      </CardContent>
    </Card>
  );
}

/** A garden by name and short name; a dash while it is not known (yet) or gone. */
function GardenName({ name, slug }: { name: string | null; slug: string | null }) {
  if (!name && !slug) {
    return (
      <Typography variant="body2" color="text.secondary">
        —
      </Typography>
    );
  }
  return (
    <Box sx={{ minWidth: 0 }}>
      <Typography variant="body2" sx={{ wordBreak: 'break-word' }}>
        {name ?? slug}
      </Typography>
      {slug && (
        <Typography
          variant="caption"
          color="text.secondary"
          sx={{ fontFamily: 'monospace', wordBreak: 'break-all' }}
        >
          {slug}
        </Typography>
      )}
    </Box>
  );
}

/** Who uploaded the archive and who started the import last (they may differ). */
function Admins({ row }: { row: TenantImportListEntry }) {
  const { t } = useTranslation();
  const unknown = t('pages.tenantImports.list.adminUnknown');
  return (
    <Box data-testid={`tenant-import-list-admins-${row.key}`}>
      <Typography variant="body2" sx={{ wordBreak: 'break-word' }}>
        {t('pages.tenantImports.list.uploadedBy', { name: row.requested_by_name ?? unknown })}
      </Typography>
      {row.started_by_user_key && (
        <Typography variant="body2" sx={{ wordBreak: 'break-word' }}>
          {t('pages.tenantImports.list.startedBy', { name: row.started_by_name ?? unknown })}
        </Typography>
      )}
    </Box>
  );
}

/** The state, and the phase of a running import (F-33 acceptance-3). */
function StatusCell({ row }: { row: TenantImportListEntry }) {
  const { t } = useTranslation();
  return (
    <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5, alignItems: 'center' }}>
      <Chip
        size="small"
        label={t(`enums.tenantImportStatus.${row.status}`)}
        color={STATUS_COLORS[row.status]}
        data-testid={`tenant-import-list-status-${row.key}`}
      />
      {row.status === 'running' && row.phase && (
        <Typography
          variant="caption"
          color="text.secondary"
          data-testid={`tenant-import-list-phase-${row.key}`}
        >
          {t(`pages.tenantImports.list.phase.${row.phase}`)}
        </Typography>
      )}
    </Box>
  );
}

/** The failure code and the first entries it names; the status card shows all of them and the next steps. */
function FailureCell({ row }: { row: TenantImportListEntry }) {
  const { t } = useTranslation();
  if (!row.failure_reason) {
    return (
      <Typography variant="body2" color="text.secondary">
        —
      </Typography>
    );
  }
  const { refusals } = catalogueRefusalsOf(row);
  const lines =
    refusals.length > 0
      ? refusalLines(refusals, t, (entry, reason) =>
          t('pages.tenantImports.status.catalogueRefusal', {
            entry,
            reason: t(`enums.catalogueRefusalReason.${reason}`),
          }),
        )
      : row.failure_entries;
  /** What the record could not keep counts as well. */
  const unkept = Math.max((row.failure_entries_total ?? 0) - row.failure_entries.length, 0);
  const rest = Math.max(lines.length - SHOWN_ENTRIES, 0) + unkept;
  return (
    <Box data-testid={`tenant-import-list-failure-${row.key}`} sx={{ minWidth: 0 }}>
      <Typography variant="body2" sx={{ fontFamily: 'monospace', wordBreak: 'break-all' }}>
        {row.failure_reason}
      </Typography>
      {row.status !== 'failed' && row.status !== 'cleanup_pending' && (
        <Typography variant="caption" color="text.secondary">
          {t('pages.tenantImports.list.lastRun')}
        </Typography>
      )}
      {lines.length > 0 && (
        <Box
          component="ul"
          sx={{
            m: 0,
            mt: 0.5,
            pl: 2,
            fontSize: '0.75rem',
            overflowWrap: 'anywhere',
            ...(refusals.length === 0 && { fontFamily: 'monospace' }),
          }}
        >
          {lines.slice(0, SHOWN_ENTRIES).map((line, index) => (
            <li key={`${index}-${line}`}>{line}</li>
          ))}
          {rest > 0 && <li>{t('pages.tenantImports.list.moreEntries', { count: rest })}</li>}
        </Box>
      )}
      {refusals.length > 0 && (
        <Typography variant="caption" component="p" sx={{ mt: 0.5 }}>
          {t('pages.tenantImports.list.nothingTakenOver')}
        </Typography>
      )}
    </Box>
  );
}

function OpenButton({
  row,
  onOpen,
}: {
  row: TenantImportListEntry;
  onOpen: (importKey: string) => void;
}) {
  const { t } = useTranslation();
  return (
    <Button
      size="small"
      variant="outlined"
      onClick={() => onOpen(row.key)}
      sx={{ minHeight: 44 }}
      aria-label={t('pages.tenantImports.list.openLabel', {
        date: formatDateTime(row.requested_at),
      })}
      data-testid={`tenant-import-open-${row.key}`}
    >
      {t('pages.tenantImports.list.open')}
    </Button>
  );
}
