import { useCallback, useEffect, useRef, useState } from 'react';
import type { ChangeEvent, FormEvent } from 'react';
import type { Location } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useNotification } from '@/hooks/useNotification';
import Alert from '@mui/material/Alert';
import AlertTitle from '@mui/material/AlertTitle';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import IconButton from '@mui/material/IconButton';
import LinearProgress from '@mui/material/LinearProgress';
import Typography from '@mui/material/Typography';
import ArrowBackIcon from '@mui/icons-material/ArrowBack';
import UploadFileIcon from '@mui/icons-material/UploadFile';
import PageTitle from '@/components/layout/PageTitle';
import Form from '@/components/form/Form';
import FormActions from '@/components/form/FormActions';
import UnsavedChangesGuard from '@/components/form/UnsavedChangesGuard';
import ConfirmDialog from '@/components/common/ConfirmDialog';
import StepUpConfirmDialog from '@/components/common/StepUpConfirmDialog';
import type { StepUpConfirmation } from '@/components/common/StepUpConfirmDialog';
import TenantImportStatusCard from '@/components/admin/TenantImportStatusCard';
import TenantImportPreflight from '@/components/admin/TenantImportPreflight';
import TenantImportList from '@/components/admin/TenantImportList';
import { requestTenantImport } from '@/api/endpoints/adminTenantImports';
import type { TenantImport, TenantImportStatus } from '@/api/types';
import { useStepUpResume } from '@/hooks/useStepUpReauth';
import { toCredentialStepUpBody } from '@/utils/stepUp';
import {
  TENANT_IMPORT_DEFAULT_MAX_UPLOAD_MB,
  archiveStepUpTarget,
  describeImportRefusal,
  exceedsDefaultCeiling,
  formatArchiveSize,
  isStepUpRefusal,
  looksLikeZip,
  refusalMessage,
} from '@/utils/tenantImport';
import type { ImportRefusal } from '@/utils/tenantImport';
import { ADMIN_PLATFORM_PATH } from '@/routes/adminPaths';

/** The surface id the step-up dialog saves before a fresh sign-in at the identity provider. */
export const TENANT_IMPORT_STEP_UP_SURFACE = 'tenant-import';

/** Query parameter carrying the key of the import the page follows — a reload keeps watching it. */
export const TENANT_IMPORT_SEARCH_PARAM = 'import';

/**
 * The page mirroring the followed import into `?import=` is no navigation away: it keeps the page
 * and its state mounted, so the unsaved-changes guard lets it pass (a dismissal has asked already).
 */
function onlyImportParamChanges(current: Location, next: Location): boolean {
  if (current.pathname !== next.pathname || current.hash !== next.hash) return false;
  const before = new URLSearchParams(current.search);
  const after = new URLSearchParams(next.search);
  before.delete(TENANT_IMPORT_SEARCH_PARAM);
  after.delete(TENANT_IMPORT_SEARCH_PARAM);
  before.sort();
  after.sort();
  return before.toString() === after.toString();
}

/** 48 px touch target on phones (UI-NFR-001 R-011), compact on desktop. */
const TOUCH_SX = { width: { xs: 48, md: 40 }, height: { xs: 48, md: 40 } } as const;

/** The hash the step-up is bound to — computed once per selected file. */
type ArchiveTarget =
  { status: 'idle' } | { status: 'hashing' } | { status: 'ready'; target: string | undefined };

/**
 * Admin › Imports — bring a tenant archive back as a **new** garden (REQ-056 §8.4, §15, #2138,
 * F-17).
 *
 * Guarded by `<RequirePlatformAdmin>` and mounted in full mode only: every route is
 * `require_platform_admin` and refuses an API key. Two steps:
 *
 * 1. **Upload and pre-check.** The admin picks the archive an export produced and confirms the
 *    upload with their own step-up (`tenant_import`), bound to the first 32 hex digits of the
 *    file's SHA-256 — computed here, before the dialog opens, so an e-mailed code or a fresh
 *    sign-in is bound to exactly this file. The upload answer decides only what needs no archive
 *    (role, size, step-up); a refusal closes the dialog and is explained on the page. Every other
 *    archive is accepted (`202`) and pre-checked in the background; nothing is founded yet.
 * 2. **Preview, confirmation, mapping and start.** {@link TenantImportStatusCard} follows the
 *    record (its key sits in the URL, so a reload keeps watching it) and, once the pre-check
 *    is done, {@link TenantImportPreflight} shows the origin, the members and the start form.
 * 3. **The list** (F-33). {@link TenantImportList} names every pre-check and import with source,
 *    target, admins, state, phase and failure — never a member name; "Open" follows an entry in
 *    the status card (asking first when the mapping there is edited).
 *
 * The upload ceiling is the server's (`TENANT_IMPORT_MAX_UPLOAD_MB`, default
 * {@link TENANT_IMPORT_DEFAULT_MAX_UPLOAD_MB} MB, behind the general upload limit): the page only
 * warns about a file above the default and shows the server's `413` with the limit it named.
 */
export default function AdminTenantImportsPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const notification = useNotification();
  const [searchParams, setSearchParams] = useSearchParams();
  // #1815 — back from the fresh sign-in: the file did not survive the redirect.
  const resumed = useStepUpResume(TENANT_IMPORT_STEP_UP_SURFACE);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [fileMissing, setFileMissing] = useState(false);
  const [archiveTarget, setArchiveTarget] = useState<ArchiveTarget>({ status: 'idle' });
  const [dialogOpen, setDialogOpen] = useState(false);
  const [uploadPercent, setUploadPercent] = useState<number | null>(null);
  const [refusal, setRefusal] = useState<ImportRefusal | null>(null);
  const [accepted, setAccepted] = useState<TenantImport | null>(null);
  const [mappingDirty, setMappingDirty] = useState(false);
  // Hiding the card with an edited mapping asks first; confirmed, the mapping is dropped in one
  // render and the card in the next, so nothing sees a navigation while the mapping reads dirty.
  const [dismissAsk, setDismissAsk] = useState(false);
  const [dismissing, setDismissing] = useState(false);
  // The entry of the list to follow once a confirmed dismissal of the edited mapping is through.
  const [followNext, setFollowNext] = useState<string | null>(null);
  // Bumped when the followed record changes its state: the list reads again.
  const [listRefresh, setListRefresh] = useState(0);
  const statusCardRef = useRef<HTMLDivElement>(null);
  const [scrollToCard, setScrollToCard] = useState(false);
  // Mirrored into the URL after the render that cleared the form, so the unsaved-changes guard
  // never sees a navigation while the form still reads as dirty.
  const [importKey, setImportKey] = useState<string | null>(() =>
    searchParams.get(TENANT_IMPORT_SEARCH_PARAM),
  );

  useEffect(() => {
    const current = searchParams.get(TENANT_IMPORT_SEARCH_PARAM);
    if (current === importKey) return;
    const next = new URLSearchParams(searchParams);
    if (importKey) next.set(TENANT_IMPORT_SEARCH_PARAM, importKey);
    else next.delete(TENANT_IMPORT_SEARCH_PARAM);
    setSearchParams(next, { replace: true });
  }, [importKey, searchParams, setSearchParams]);

  // The step-up target of the chosen file; a newer choice wins over a slower hash of an older one.
  useEffect(() => {
    if (!file) return undefined;
    let cancelled = false;
    archiveStepUpTarget(file)
      .then((target) => {
        if (!cancelled) setArchiveTarget({ status: 'ready', target });
      })
      .catch(() => {
        // No digest (e.g. the file became unreadable): the password still confirms unbound acts.
        if (!cancelled) setArchiveTarget({ status: 'ready', target: undefined });
      });
    return () => {
      cancelled = true;
    };
  }, [file]);

  const handleMappingDirty = useCallback((dirty: boolean) => setMappingDirty(dirty), []);

  useEffect(() => {
    if (!dismissing || mappingDirty) return;
    /* eslint-disable react-hooks/set-state-in-effect -- the second step of a confirmed dismissal */
    setDismissing(false);
    setAccepted(null);
    setImportKey(followNext);
    if (followNext) setScrollToCard(true);
    setFollowNext(null);
    /* eslint-enable react-hooks/set-state-in-effect */
  }, [dismissing, mappingDirty, followNext]);

  // An entry opened from the list shows above it: bring the card into view (phones scroll far).
  useEffect(() => {
    if (!scrollToCard || !importKey) return;
    statusCardRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'start' });
    setScrollToCard(false); // eslint-disable-line react-hooks/set-state-in-effect -- one-shot request
  }, [scrollToCard, importKey]);

  const handleDismiss = () => {
    if (mappingDirty) {
      setDismissAsk(true);
      return;
    }
    setAccepted(null);
    setImportKey(null);
  };

  const handleOpen = useCallback(
    (key: string) => {
      if (key === importKey) {
        setScrollToCard(true);
        return;
      }
      if (mappingDirty) {
        setFollowNext(key);
        setDismissAsk(true);
        return;
      }
      setAccepted(null);
      setImportKey(key);
      setScrollToCard(true);
    },
    [importKey, mappingDirty],
  );

  const handleStatusChange = useCallback((_status: TenantImportStatus) => {
    setListRefresh((count) => count + 1);
  }, []);

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    const chosen = event.target.files?.[0] ?? null;
    // Reset the input so choosing the same file again (after a refusal) fires a change again.
    event.target.value = '';
    setFile(chosen);
    setFileMissing(false);
    setRefusal(null);
    setArchiveTarget(chosen ? { status: 'hashing' } : { status: 'idle' });
  };

  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!file) {
      setFileMissing(true);
      return;
    }
    setRefusal(null);
    setDialogOpen(true);
  };

  // The admin's OWN step-up; a refused step-up propagates to the dialog, which shows it.
  const handleConfirm = async (credentials: StepUpConfirmation) => {
    if (!file) return;
    setUploadPercent(0);
    try {
      const record = await requestTenantImport({
        archive: file,
        stepUp: toCredentialStepUpBody(credentials),
        onUploadProgress: setUploadPercent,
      });
      setDialogOpen(false);
      setFile(null);
      setArchiveTarget({ status: 'idle' });
      setAccepted(record);
      setImportKey(record.key);
      notification.success(t('pages.tenantImports.accepted'));
    } catch (error) {
      if (isStepUpRefusal(error)) throw error;
      // The step-up was accepted (or never reached); the archive or the request was not.
      setDialogOpen(false);
      setRefusal(describeImportRefusal(error));
    } finally {
      setUploadPercent(null);
    }
  };

  const fileTooLargeForDefault = file !== null && exceedsDefaultCeiling(file.size);
  const fileNotZip = file !== null && !looksLikeZip(file);
  const hashing = archiveTarget.status === 'hashing';
  const stepUpTarget = archiveTarget.status === 'ready' ? archiveTarget.target : undefined;

  const dialogDescription = (
    <>
      {t('pages.tenantImports.dialogDescription', {
        file: file?.name ?? '',
        size: file ? formatArchiveSize(file.size) : '',
      })}
      {uploadPercent !== null && (
        <>
          <br />
          <br />
          {t('pages.tenantImports.uploadProgress', { percent: uploadPercent })}
          <LinearProgress
            variant={uploadPercent >= 100 ? 'indeterminate' : 'determinate'}
            value={uploadPercent}
            aria-label={t('pages.tenantImports.uploadProgressLabel')}
            sx={{ display: 'block', mt: 1 }}
            data-testid="tenant-import-upload-progress"
          />
          {uploadPercent >= 100 && (
            <>
              <br />
              {t('pages.tenantImports.verifying')}
            </>
          )}
        </>
      )}
    </>
  );

  return (
    <Box sx={{ mt: 2 }} data-testid="tenant-import-admin-page">
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 1 }}>
        <IconButton
          onClick={() => navigate(ADMIN_PLATFORM_PATH)}
          sx={TOUCH_SX}
          aria-label={t('pages.tenantImports.back')}
          data-testid="tenant-imports-back"
        >
          <ArrowBackIcon />
        </IconButton>
        <Box sx={{ flex: 1 }}>
          <PageTitle title={t('pages.tenantImports.title')} sx={{ mb: 0 }} />
        </Box>
      </Box>
      <Typography variant="body1" color="text.secondary" sx={{ mb: 2 }}>
        {t('pages.tenantImports.intro')}
      </Typography>
      <Alert severity="info" sx={{ mb: 3 }} data-testid="tenant-imports-rules">
        {t('pages.tenantImports.rules')}
      </Alert>

      {resumed && (
        <Alert severity="info" sx={{ mb: 3 }} data-testid="tenant-import-resumed">
          {t('pages.tenantImports.resumed')}
        </Alert>
      )}

      {importKey && (
        <Box ref={statusCardRef} sx={{ scrollMarginTop: 72 }}>
          <TenantImportStatusCard
            key={importKey}
            importKey={importKey}
            initial={accepted}
            onDismiss={handleDismiss}
            onStatusChange={handleStatusChange}
          >
            {({ record, replace, reload, focusStatus }) => (
              <TenantImportPreflight
                record={record}
                onRecord={replace}
                onReload={reload}
                onDirtyChange={handleMappingDirty}
                onStarted={focusStatus}
              />
            )}
          </TenantImportStatusCard>
        </Box>
      )}

      {refusal && (
        <Alert
          severity="error"
          sx={{ mb: 3 }}
          onClose={() => setRefusal(null)}
          data-testid="tenant-import-refusal"
        >
          <AlertTitle>{t('pages.tenantImports.refusalTitle')}</AlertTitle>
          {refusalMessage(refusal, t)}
          {refusal.entries.length > 0 && (
            <Box
              component="ul"
              sx={{ m: 0, mt: 1, pl: 2.5, fontFamily: 'monospace', wordBreak: 'break-all' }}
              data-testid="tenant-import-refusal-entries"
            >
              {refusal.entries.map((entry) => (
                <li key={entry}>{entry}</li>
              ))}
            </Box>
          )}
        </Alert>
      )}

      <Form onSubmit={onSubmit} data-testid="tenant-import-upload-form">
        <Card sx={{ mb: 3 }}>
          <CardContent>
            <Typography variant="h6" component="h2" sx={{ mb: 1 }}>
              {t('pages.tenantImports.archive.title')}
            </Typography>
            <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
              {t('pages.tenantImports.archive.description')}
            </Typography>
            <Box
              sx={{
                display: 'flex',
                flexDirection: { xs: 'column', sm: 'row' },
                alignItems: { xs: 'stretch', sm: 'center' },
                gap: 1.5,
                mb: 1,
              }}
            >
              <Button
                variant="outlined"
                startIcon={<UploadFileIcon />}
                onClick={() => fileInputRef.current?.click()}
                aria-describedby="tenant-import-file-hint"
                sx={{ minHeight: 44, flexShrink: 0 }}
                data-testid="tenant-import-file-select"
              >
                {file
                  ? t('pages.tenantImports.archive.change')
                  : t('pages.tenantImports.archive.select')}
              </Button>
              <input
                ref={fileInputRef}
                type="file"
                accept=".zip,application/zip"
                hidden
                onChange={handleFileChange}
                data-testid="tenant-import-file-input"
              />
              <Typography
                variant="body2"
                sx={{ wordBreak: 'break-all' }}
                aria-live="polite"
                data-testid="tenant-import-file-info"
              >
                {file
                  ? t('pages.tenantImports.archive.selected', {
                      name: file.name,
                      size: formatArchiveSize(file.size),
                    })
                  : t('pages.tenantImports.archive.none')}
              </Typography>
            </Box>
            <Typography id="tenant-import-file-hint" variant="body2" color="text.secondary">
              {t('pages.tenantImports.archive.sizeHint', {
                limit: TENANT_IMPORT_DEFAULT_MAX_UPLOAD_MB,
              })}
            </Typography>
            {hashing && (
              <Typography
                variant="body2"
                color="text.secondary"
                sx={{ mt: 1 }}
                data-testid="tenant-import-hashing"
              >
                {t('pages.tenantImports.archive.hashing')}
              </Typography>
            )}
            {fileMissing && (
              <Alert severity="error" sx={{ mt: 2 }} data-testid="tenant-import-file-missing">
                {t('pages.tenantImports.archive.missing')}
              </Alert>
            )}
            {fileNotZip && (
              <Alert severity="warning" sx={{ mt: 2 }} data-testid="tenant-import-file-not-zip">
                {t('pages.tenantImports.archive.notZip')}
              </Alert>
            )}
            {fileTooLargeForDefault && (
              <Alert severity="warning" sx={{ mt: 2 }} data-testid="tenant-import-file-too-large">
                {t('pages.tenantImports.archive.tooLarge', {
                  limit: TENANT_IMPORT_DEFAULT_MAX_UPLOAD_MB,
                })}
              </Alert>
            )}
          </CardContent>
        </Card>

        <Typography variant="body2" color="text.secondary">
          {t('pages.tenantImports.uploadHint')}
        </Typography>
        <FormActions
          onCancel={() => navigate(ADMIN_PLATFORM_PATH)}
          saveLabel={t('pages.tenantImports.upload')}
          disabled={hashing}
          requiresConnectivity
        />
      </Form>

      <TenantImportList onOpen={handleOpen} refreshKey={`${listRefresh}-${accepted?.key ?? ''}`} />

      <UnsavedChangesGuard
        dirty={(file !== null && !dialogOpen) || mappingDirty}
        allowNavigation={onlyImportParamChanges}
      />

      <ConfirmDialog
        open={dismissAsk}
        title={t('pages.tenantImports.preflight.dismissTitle')}
        message={t('pages.tenantImports.preflight.dismissMessage')}
        confirmLabel={t('pages.tenantImports.preflight.dismissConfirm')}
        destructive
        onConfirm={() => {
          setDismissAsk(false);
          setMappingDirty(false);
          setDismissing(true);
        }}
        onCancel={() => {
          setDismissAsk(false);
          setFollowNext(null);
        }}
      />

      <StepUpConfirmDialog
        open={dialogOpen}
        title={t('pages.tenantImports.dialogTitle')}
        description={dialogDescription}
        confirmLabel={t('pages.tenantImports.dialogConfirm')}
        confirmColor="primary"
        testIdPrefix={TENANT_IMPORT_STEP_UP_SURFACE}
        stepUpAction="tenant_import"
        stepUpTarget={stepUpTarget}
        onConfirm={handleConfirm}
        onCancel={() => setDialogOpen(false)}
      />
    </Box>
  );
}
