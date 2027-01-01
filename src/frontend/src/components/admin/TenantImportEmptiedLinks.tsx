import { useTranslation } from 'react-i18next';
import Alert from '@mui/material/Alert';
import AlertTitle from '@mui/material/AlertTitle';
import Typography from '@mui/material/Typography';
import EntryList from '@/components/admin/EntryList';
import type { TenantImport } from '@/api/types';
import { refusalLines } from '@/utils/catalogueRefusal';
import { formatNumber } from '@/utils/formatting';

interface TenantImportEmptiedLinksProps {
  /** A record that waits for its start, or one that is completed. */
  record: TenantImport;
}

/**
 * Which records of the garden's past lose the link to a shared template or nutrient plan this installation lacks
 * (REQ-056 §8.4, #3510): before the start what will happen, afterwards what happened. Nothing when no link is lost, and
 * for a record from before the count. The names come from a foreign archive and are rendered as text.
 */
export default function TenantImportEmptiedLinks({ record }: TenantImportEmptiedLinksProps) {
  const { t } = useTranslation();
  const entries = record.emptied_catalogue_entries ?? [];
  const records = record.emptied_records ?? 0;
  if (records === 0) return null;
  const phase = record.status === 'completed' ? 'done' : 'before';
  const total = record.emptied_catalogue_entries_total ?? entries.length;
  const key = 'pages.tenantImports.status.emptied';

  return (
    <Alert
      severity={phase === 'before' ? 'warning' : 'info'}
      sx={{ mb: 2 }}
      data-testid="tenant-import-emptied-links"
    >
      <AlertTitle>{t(`${key}.${phase}Title`)}</AlertTitle>
      {t(`${key}.${phase}`, { count: records, formatted: formatNumber(records) })}
      <EntryList lines={refusalLines(entries, t, (entry) => entry)} />
      {total > entries.length && (
        <Typography variant="body2" sx={{ mt: 1 }}>
          {t(`${key}.listed`, {
            listed: formatNumber(entries.length),
            total: formatNumber(total),
          })}
        </Typography>
      )}
      {phase === 'before' && (
        <Typography variant="body2" sx={{ mt: 1 }}>
          {t(`${key}.keep`)}
        </Typography>
      )}
    </Alert>
  );
}
