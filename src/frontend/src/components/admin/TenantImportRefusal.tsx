import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link as RouterLink } from 'react-router-dom';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Typography from '@mui/material/Typography';
import { generateImportCarePlans } from '@/api/endpoints/adminTenantImports';
import type { ImportCarePlanResult, TenantImport } from '@/api/types';
import { useApiError } from '@/hooks/useApiError';
import {
  catalogueRefusalsOf,
  entriesTitle,
  rawEntriesOf,
  refusalGroups,
  refusalLines,
  unlistedEntries,
  type RefusalGroup,
} from '@/utils/catalogueRefusal';

interface TenantImportRefusalProps {
  /** A record with a `failure_reason`. */
  record: TenantImport;
}

function adviceKey(step: RefusalGroup['step']): string {
  if (step === 'carePlan') return 'carePlans.advice';
  return step.startsWith('missing.')
    ? `missingAdvice.${step.slice('missing.'.length)}`
    : `catalogueAdvice.${step}`;
}

/**
 * What a refused import names and what to do about it (REQ-056 §8.4, F-57).
 *
 * Catalogue entries are grouped by their next step: the step first, then each entry with its reason and the number of
 * the garden's records that refer to it. Every other failure lists its entries as the server names them. The names come
 * from a foreign archive and are rendered as text. Shared care plans the server offers can be generated from here.
 */
export default function TenantImportRefusal({ record }: TenantImportRefusalProps) {
  const { t } = useTranslation();
  const raw = rawEntriesOf(record);
  const { refusals, legacy } = catalogueRefusalsOf(record);
  if (raw.length === 0 && refusals.length === 0) return null;
  const groups = refusalGroups(refusals);
  const plans = [...new Set(refusals.flatMap(({ care_plan: plan }) => (plan ? [plan] : [])))];
  const reasonLine = (entry: string, reason: string) =>
    t('pages.tenantImports.status.catalogueRefusal', {
      entry,
      reason: t(`enums.catalogueRefusalReason.${reason}`),
    });

  return (
    <>
      <Typography variant="body2" component="p" sx={{ mt: 1, fontWeight: 500 }}>
        {entriesTitle(record, t)}
      </Typography>
      {legacy && (
        <Typography variant="body2" sx={{ mt: 1 }} data-testid="tenant-import-legacy-hint">
          {t('pages.tenantImports.status.legacyEntries')}
        </Typography>
      )}
      <Box data-testid="tenant-import-missing-entries">
        {groups.map(({ step, refusals: entries }) => (
          <Box key={step} sx={{ mt: 1 }}>
            {!legacy && (
              <Typography variant="body2" data-testid="tenant-import-advice">
                {t(`pages.tenantImports.status.${adviceKey(step)}`)}
              </Typography>
            )}
            <EntryList lines={refusalLines(entries, t, reasonLine)} />
            {step === 'ambiguous' && (
              <Button
                component={RouterLink}
                to="/admin/platform"
                color="inherit"
                size="small"
                sx={{ minHeight: 44 }}
                data-testid="tenant-import-open-duplicates"
              >
                {t('pages.tenantImports.status.openDuplicates')}
              </Button>
            )}
            {step === 'carePlan' && (
              <CarePlans
                key={record.key}
                record={record}
                plans={plans}
                others={groups.length > 1}
              />
            )}
          </Box>
        ))}
        {groups.length === 0 && <EntryList lines={raw} monospace />}
      </Box>
    </>
  );
}

function EntryList({
  lines,
  monospace = false,
}: {
  lines: readonly string[];
  monospace?: boolean;
}) {
  return (
    <Box
      component="ul"
      sx={{
        m: 0,
        mt: 0.5,
        pl: 2.5,
        overflowWrap: 'anywhere',
        ...(monospace && { fontFamily: 'monospace' }),
      }}
    >
      {lines.map((line, index) => (
        <li key={`${index}-${line}`}>{line}</li>
      ))}
    </Box>
  );
}

interface CarePlansProps {
  record: TenantImport;
  plans: readonly string[];
  /** The refusal names entries beside the plans: the import fails again until they are settled too. */
  others: boolean;
}

/** Generates the shared care plans the refusal names (F-57 acceptance-2); repeating it changes nothing. */
function CarePlans({ record, plans, others }: CarePlansProps) {
  const { t } = useTranslation();
  const { handleError } = useApiError();
  const [busy, setBusy] = useState(false);
  const [results, setResults] = useState<ImportCarePlanResult[] | null>(null);

  const generate = async () => {
    setBusy(true);
    try {
      setResults(await generateImportCarePlans(record.key));
    } catch (error) {
      handleError(error);
    } finally {
      setBusy(false);
    }
  };

  /** What follows: generate the rest, settle what could not be generated, or import again. */
  const next = (found: readonly ImportCarePlanResult[]): string => {
    if (found.some(({ outcome }) => outcome === 'postponed')) return 'again';
    if (found.some(({ outcome }) => outcome === 'unavailable')) return 'unavailable';
    return record.status === 'failed' ? 'upload' : 'start';
  };

  const step = results && next(results);
  // A plan that is there may be one somebody else is generating right now, with half of its steps.
  const wait =
    (step === 'upload' || step === 'start') && results?.some(({ outcome }) => outcome === 'exists');
  const sentences = [
    ...(wait ? ['wait'] : []),
    `next.${step}`,
    ...(others ? ['others'] : []),
    ...(unlistedEntries(record) > 0 ? ['more'] : []),
  ];

  return (
    <Box sx={{ mt: 1 }} data-testid="tenant-import-care-plans">
      <Button
        variant="outlined"
        color="inherit"
        loading={busy}
        loadingPosition="start"
        onClick={() => void generate()}
        sx={{ minHeight: 44 }}
        data-testid="tenant-import-generate-care-plans"
      >
        {t('pages.tenantImports.status.carePlans.generate', { count: plans.length })}
      </Button>
      {results && (
        <Alert severity="info" sx={{ mt: 1 }} data-testid="tenant-import-care-plan-results">
          <EntryList
            lines={results.map(({ name, outcome }) =>
              t('pages.tenantImports.status.carePlans.result', {
                name,
                outcome: t(`enums.sharedPlanOutcome.${outcome}`),
              }),
            )}
          />
          <Typography variant="body2" sx={{ mt: 1 }}>
            {sentences.map((key) => t(`pages.tenantImports.status.carePlans.${key}`)).join(' ')}
          </Typography>
        </Alert>
      )}
    </Box>
  );
}
