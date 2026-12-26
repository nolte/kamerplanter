import { useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useForm, useWatch } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import Alert from '@mui/material/Alert';
import AlertTitle from '@mui/material/AlertTitle';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Chip from '@mui/material/Chip';
import Divider from '@mui/material/Divider';
import Typography from '@mui/material/Typography';
import VerifiedUserIcon from '@mui/icons-material/VerifiedUser';
import Form from '@/components/form/Form';
import FormActions from '@/components/form/FormActions';
import FormSelectField from '@/components/form/FormSelectField';
import FormSwitchField from '@/components/form/FormSwitchField';
import FormTextField from '@/components/form/FormTextField';
import StepUpConfirmDialog from '@/components/common/StepUpConfirmDialog';
import type { StepUpConfirmation } from '@/components/common/StepUpConfirmDialog';
import { confirmTenantImport, startTenantImport } from '@/api/endpoints/adminTenantImports';
import type {
  AdminScope,
  TenantImport,
  TenantImportMember,
  TenantImportMemberGrant,
  TenantImportStartRequest,
  TenantRole,
} from '@/api/types';
import { useNotification } from '@/hooks/useNotification';
import { usePlanCatalogue } from '@/hooks/usePlanCatalogue';
import { useStepUpResume } from '@/hooks/useStepUpReauth';
import { formatDateTime } from '@/utils/formatting';
import { toCredentialStepUpBody } from '@/utils/stepUp';
import {
  TENANT_IMPORT_MAX_MAPPED_MEMBERS,
  describeImportRefusal,
  isImportConfirmationRequired,
  isStepUpRefusal,
  refusalMessage,
} from '@/utils/tenantImport';
import type { ImportRefusal } from '@/utils/tenantImport';

/** Surface id of the confirmation dialog — the fresh sign-in at an identity provider returns to it. */
export const TENANT_IMPORT_CONFIRM_SURFACE = 'tenant-import-preflight';

/** Select value standing for "no `plan_key`: the installation's default plan". */
const DEFAULT_PLAN = '__default__';

const ROLES = ['viewer', 'grower', 'lead'] as const satisfies readonly TenantRole[];
const SCOPES: readonly AdminScope[] = ['management', 'technical'];

const EMAIL = z.email();

interface MappingRow {
  user_key: string;
  email: string;
  role: TenantRole;
  management: boolean;
  technical: boolean;
}

interface StartFormData {
  plan_key: string;
  members: MappingRow[];
}

function isRole(value: string): value is TenantRole {
  return (ROLES as readonly string[]).includes(value);
}

/**
 * One row per archive member, the archive's role and scopes pre-selected (acceptance-5). An unknown
 * role pre-selects the lowest one; nothing is granted before the admin starts the import.
 */
function rowsFrom(members: readonly TenantImportMember[]): MappingRow[] {
  return members.map((member) => ({
    user_key: member.user_key,
    email: '',
    role: isRole(member.role) ? member.role : 'viewer',
    management: member.admin_scopes.includes('management'),
    technical: member.admin_scopes.includes('technical'),
  }));
}

/** The rows with an address as the `member_mapping` the start route reads; the others are dropped. */
function toStartRequest(data: StartFormData): TenantImportStartRequest {
  const mapping: Record<string, TenantImportMemberGrant> = {};
  for (const row of data.members) {
    const email = row.email.trim();
    if (!email) continue;
    const scopes: AdminScope[] = [];
    if (row.management) scopes.push('management');
    if (row.technical) scopes.push('technical');
    mapping[row.user_key] = { email, role: row.role, admin_scopes: scopes };
  }
  const body: TenantImportStartRequest = { member_mapping: mapping };
  if (data.plan_key !== DEFAULT_PLAN) body.plan_key = data.plan_key;
  return body;
}

interface TenantImportPreflightProps {
  record: TenantImport;
  /** Show the record the confirmation or the start answered with. */
  onRecord: (record: TenantImport) => void;
  /** Read the record again after a refusal that says its state changed. */
  onReload: () => Promise<void>;
  /** Whether the mapping holds edits a navigation would discard (for the page's single guard). */
  onDirtyChange: (dirty: boolean) => void;
  /** Move the focus to the status card's heading once a start the admin asked for was accepted. */
  onStarted: () => void;
}

/**
 * The pre-check's preview, the admin's own confirmation and the start of a tenant import (F-17,
 * REQ-056 §8.4 step 4).
 *
 * Shown while the record waits for its start (`awaiting_start`); it stays mounted while a started
 * run is queued or running, so a run that fails and returns the record to `awaiting_start` finds
 * the mapping as the admin left it and can be started again without a new upload (acceptance-6).
 *
 * Without an own confirmation of this archive at most one hour old, the admin sees the number of
 * members but no names, and confirms with a step-up bound to the target **the record names**
 * (`step_up_target`) — there is no file at this point (acceptance-3). Confirmed, one row per
 * member: display name, previous role and scopes, the e-mail of the target account and the role
 * the admin confirms, pre-selected from the archive (acceptance-5). A row without an address is
 * marked "will be pseudonymised". The start sends only what the form holds; a refusal is shown
 * with its code text, an unresolvable row at its row. A start refused with `401
 * IMPORT_CONFIRMATION_REQUIRED` opens the confirmation and then starts again — it is not an
 * expired sign-in, the session stays. A confirmation by a fresh sign-in at the identity provider
 * leaves the page: the mapping is kept nowhere (no e-mail addresses in browser storage), so the
 * dialog says so, the leave warning stays armed, and back on the page the dialog reopens without
 * starting anything and asks for the addresses again (operator decision 2026-12-06, variant A).
 */
export default function TenantImportPreflight({
  record,
  onRecord,
  onReload,
  onDirtyChange,
  onStarted,
}: TenantImportPreflightProps) {
  const { t } = useTranslation();
  const notification = useNotification();
  const { plans, status: plansStatus } = usePlanCatalogue();
  // Back from a fresh sign-in at the identity provider: reopen the confirmation for this record.
  const resumed = useStepUpResume(TENANT_IMPORT_CONFIRM_SURFACE);
  const [dialogOpen, setDialogOpen] = useState(resumed);
  // Why the dialog opened: on the admin's request, because the start found no confirmation, or on
  // the way back from a fresh sign-in (the mapping did not survive the redirect).
  const [confirmReason, setConfirmReason] = useState<'request' | 'expired' | 'resumed'>(
    resumed ? 'resumed' : 'request',
  );
  const [refusal, setRefusal] = useState<ImportRefusal | null>(null);
  // A refusal belongs to the state it arose in: once the record moves on (a reload after 409, a
  // start, another admin's run), it is gone — also when the record later waits again.
  const [refusalStatus, setRefusalStatus] = useState(record.status);
  if (record.status !== refusalStatus) {
    setRefusalStatus(record.status);
    setRefusal(null);
  }
  const [starting, setStarting] = useState(false);
  const [focusMembers, setFocusMembers] = useState(false);
  // The start the missing confirmation interrupted; it runs again once the admin confirmed.
  const [pendingStart, setPendingStart] = useState<TenantImportStartRequest | null>(null);
  const membersHeadingRef = useRef<HTMLHeadingElement>(null);
  // The panel — to put the focus into the first row a start refused (rows carry `data-row-key`).
  const [section, setSection] = useState<HTMLElement | null>(null);
  // A start the admin asked for was accepted: the focus moves on once the form (and a
  // confirmation dialog that would restore the focus on its way out) has left.
  const [focusAfterStart, setFocusAfterStart] = useState(false);

  const schema = useMemo(() => {
    const emailInvalid = t('pages.tenantImports.form.emailInvalid');
    return z.object({
      plan_key: z.string(),
      members: z
        .array(
          z.object({
            user_key: z.string(),
            email: z
              .string()
              .trim()
              .max(320, emailInvalid)
              .refine((value) => value === '' || EMAIL.safeParse(value).success, emailInvalid),
            role: z.enum(ROLES),
            management: z.boolean(),
            technical: z.boolean(),
          }),
        )
        // Each account once: the server refuses an account mapped twice (both rows).
        .superRefine((rows, ctx) => {
          const seen = new Set<string>();
          rows.forEach((row, index) => {
            const email = row.email.trim().toLowerCase();
            if (!email) return;
            if (seen.has(email)) {
              ctx.addIssue({
                code: 'custom',
                path: [index, 'email'],
                message: t('pages.tenantImports.form.emailDuplicate'),
              });
            }
            seen.add(email);
          });
        }),
    });
  }, [t]);

  const {
    control,
    handleSubmit,
    reset,
    setError,
    getValues,
    formState: { isDirty },
  } = useForm<StartFormData>({
    resolver: zodResolver(schema),
    defaultValues: { plan_key: DEFAULT_PLAN, members: rowsFrom(record.members) },
  });
  const rows = useWatch({ control, name: 'members' });

  // The names arrive with the confirmation (or with the poll that finds the uploader's own): fill
  // the rows once. A later confirmation of the same archive keeps what the admin entered.
  useEffect(() => {
    if (!record.members_visible || record.members.length === 0) return;
    if (getValues('members').length > 0) return;
    reset({ plan_key: getValues('plan_key'), members: rowsFrom(record.members) });
  }, [record.members, record.members_visible, getValues, reset]);

  // After the confirmation the focus goes to the member list it opened, not back to the button.
  useEffect(() => {
    if (!focusMembers || !record.members_visible) return;
    membersHeadingRef.current?.focus();
    setFocusMembers(false); // eslint-disable-line react-hooks/set-state-in-effect -- one-shot focus request
  }, [focusMembers, record.members_visible]);

  // Reported while the confirmation is open too: a fresh sign-in at the identity provider leaves
  // the page, and the mapping is deliberately kept nowhere (no e-mail addresses in browser
  // storage) — the browser's leave warning is the admin's last chance to keep it.
  const hasEntries = isDirty || pendingStart !== null;
  useEffect(() => {
    onDirtyChange(hasEntries);
  }, [hasEntries, onDirtyChange]);
  useEffect(() => () => onDirtyChange(false), [onDirtyChange]);

  useEffect(() => {
    if (!focusAfterStart || record.status === 'awaiting_start') return;
    setFocusAfterStart(false); // eslint-disable-line react-hooks/set-state-in-effect -- one-shot focus request
    onStarted();
  }, [focusAfterStart, record.status, onStarted]);

  const planOptions = useMemo(
    () => [
      { value: DEFAULT_PLAN, label: t('pages.tenantImports.form.planDefault') },
      ...plans.map((plan) => ({
        value: plan.key,
        label: plan.is_default
          ? t('pages.tenantImports.form.planIsDefault', { name: plan.name })
          : plan.name,
      })),
    ],
    [plans, t],
  );

  const roleOptions = useMemo(
    () => ROLES.map((role) => ({ value: role, label: t(`enums.tenantRole.${role}`) })),
    [t],
  );

  const membersByKey = useMemo(
    () => new Map(record.members.map((member) => [member.user_key, member])),
    [record.members],
  );

  const mappedCount = rows.filter((row) => row.email.trim() !== '').length;
  const tooManyMapped = mappedCount > TENANT_IMPORT_MAX_MAPPED_MEMBERS;

  if (record.status !== 'awaiting_start') {
    // Mounted on purpose while a started run is on its way: its mapping survives a failed run.
    return null;
  }

  const originLabel = record.source_name ?? record.source_slug ?? record.key;

  const roleLabel = (role: string) => (isRole(role) ? t(`enums.tenantRole.${role}`) : role);
  const scopeLabel = (scope: string) =>
    (SCOPES as readonly string[]).includes(scope) ? t(`enums.adminScope.${scope}`) : scope;

  const showMemberRefusals = (entries: readonly string[]) => {
    const refused = new Set(entries);
    let firstRefused: string | null = null;
    getValues('members').forEach((row, index) => {
      if (refused.has(row.user_key)) {
        setError(`members.${index}.email`, {
          type: 'server',
          message: t('pages.tenantImports.form.memberRefusedAtStart'),
        });
        firstRefused ??= row.user_key;
      }
    });
    // `shouldFocus` cannot reach the input: the shared field hands its ref to the wrapper.
    if (firstRefused !== null) {
      section
        ?.querySelector<HTMLInputElement>(
          `li[data-row-key="${CSS.escape(firstRefused)}"] input[type="email"]`,
        )
        ?.focus();
    }
  };

  const runStart = async (body: TenantImportStartRequest) => {
    setRefusal(null);
    setStarting(true);
    try {
      const started = await startTenantImport(record.key, body);
      setPendingStart(null);
      reset(getValues());
      notification.success(t('pages.tenantImports.preflight.started'));
      onRecord(started);
      // The form leaves with the waiting state; the focus goes to the status it now follows.
      setFocusAfterStart(true);
    } catch (error) {
      if (isImportConfirmationRequired(error)) {
        // Not an expired session: the admin's confirmation of this archive is missing or old.
        setPendingStart(body);
        setConfirmReason('expired');
        setDialogOpen(true);
        return;
      }
      const described = describeImportRefusal(error);
      setRefusal(described);
      if (described.code === 'IMPORT_MEMBER_NOT_FOUND') showMemberRefusals(described.entries);
      if (described.code === 'IMPORT_NOT_STARTABLE') await onReload();
    } finally {
      setStarting(false);
    }
  };

  const onSubmit = (data: StartFormData) => runStart(toStartRequest(data));

  // The admin's OWN step-up for this archive; a refused step-up propagates to the dialog.
  const handleConfirm = async (credentials: StepUpConfirmation) => {
    try {
      const confirmed = await confirmTenantImport(record.key, toCredentialStepUpBody(credentials));
      setDialogOpen(false);
      setRefusal(null);
      onRecord(confirmed);
      const retry = pendingStart;
      if (retry && confirmed.status === 'awaiting_start') await runStart(retry);
      else setFocusMembers(true);
    } catch (error) {
      if (isStepUpRefusal(error)) throw error;
      setDialogOpen(false);
      setPendingStart(null);
      const described = describeImportRefusal(error);
      setRefusal(described);
      if (described.code === 'IMPORT_NOT_STARTABLE') await onReload();
    }
  };

  const openConfirm = () => {
    setConfirmReason('request');
    setPendingStart(null);
    setDialogOpen(true);
  };

  const dialogDescription = (
    <>
      {confirmReason === 'expired' && (
        <>
          {t('pages.tenantImports.preflight.confirmExpired')}
          <br />
          <br />
        </>
      )}
      {confirmReason === 'resumed' && (
        <>
          <span data-testid="tenant-import-confirm-resumed">
            {t('pages.tenantImports.preflight.confirmResumed')}
          </span>
          <br />
          <br />
        </>
      )}
      {t('pages.tenantImports.preflight.confirmDescription', { origin: originLabel })}
      {hasEntries && (
        <>
          <br />
          <br />
          <span data-testid="tenant-import-confirm-leaves-page">
            {t('pages.tenantImports.preflight.confirmLeavesPage')}
          </span>
        </>
      )}
    </>
  );

  return (
    <Box
      component="section"
      ref={setSection}
      aria-labelledby="tenant-import-preflight-title"
      sx={{ mt: 2 }}
      data-testid="tenant-import-preflight"
    >
      <Divider sx={{ mb: 2 }} />
      <Typography id="tenant-import-preflight-title" variant="h6" component="h3" sx={{ mb: 1 }}>
        {t('pages.tenantImports.preflight.title')}
      </Typography>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
        {t('pages.tenantImports.preflight.intro')}
      </Typography>
      <Typography variant="body2" sx={{ mb: 2 }} data-testid="tenant-import-member-count">
        {t('pages.tenantImports.preflight.memberCount', { count: record.member_count })}
      </Typography>

      {refusal && (
        <Alert
          severity="error"
          sx={{ mb: 2 }}
          onClose={() => setRefusal(null)}
          data-testid="tenant-import-start-refusal"
        >
          <AlertTitle>{t('pages.tenantImports.preflight.refusalTitle')}</AlertTitle>
          {refusalMessage(refusal, t)}
        </Alert>
      )}

      {!record.members_visible ? (
        <Alert
          severity="info"
          icon={<VerifiedUserIcon />}
          sx={{ mb: 2 }}
          data-testid="tenant-import-confirm-needed"
          action={
            <Button
              color="inherit"
              variant="outlined"
              onClick={openConfirm}
              sx={{ minHeight: 44, whiteSpace: 'nowrap' }}
              data-testid="tenant-import-confirm-open"
            >
              {t('pages.tenantImports.preflight.confirmOpen')}
            </Button>
          }
        >
          {t('pages.tenantImports.preflight.confirmNeeded')}
        </Alert>
      ) : (
        <Form onSubmit={handleSubmit(onSubmit)}>
          {record.confirmed_until && (
            <Typography
              variant="body2"
              color="text.secondary"
              sx={{ mb: 2 }}
              data-testid="tenant-import-confirmed-until"
            >
              {t('pages.tenantImports.preflight.confirmedUntil', {
                date: formatDateTime(record.confirmed_until),
              })}
            </Typography>
          )}

          <Typography
            ref={membersHeadingRef}
            tabIndex={-1}
            variant="subtitle1"
            component="h4"
            sx={{ mb: 0.5, fontWeight: 500, '&:focus': { outline: 'none' } }}
            data-testid="tenant-import-members-title"
          >
            {t('pages.tenantImports.members.title')}
          </Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
            {t('pages.tenantImports.members.description')}
          </Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            {t('pages.tenantImports.members.ownerHint')}
          </Typography>

          {rows.length === 0 && (
            <Typography variant="body2" sx={{ mb: 2 }} data-testid="member-mapping-empty">
              {t('pages.tenantImports.members.empty')}
            </Typography>
          )}

          <Box
            component="ol"
            sx={{ listStyle: 'none', m: 0, p: 0 }}
            data-testid="member-mapping-list"
          >
            {rows.map((row, index) => {
              const member = membersByKey.get(row.user_key);
              const name = member?.display_name || t('pages.tenantImports.members.noDisplayName');
              const mapped = row.email.trim() !== '';
              const previous = member
                ? [roleLabel(member.role), ...member.admin_scopes.map(scopeLabel)].join(' · ')
                : '—';
              return (
                <Box
                  component="li"
                  key={row.user_key}
                  data-row-key={row.user_key}
                  sx={{ border: 1, borderColor: 'divider', borderRadius: 1, p: 2, mb: 2 }}
                  data-testid={`member-mapping-row-${row.user_key}`}
                >
                  <Box
                    sx={{
                      display: 'flex',
                      flexWrap: 'wrap',
                      alignItems: 'flex-start',
                      gap: 1,
                      mb: 1,
                    }}
                  >
                    <Box sx={{ flex: '1 1 12rem', minWidth: 0 }}>
                      <Typography
                        variant="subtitle2"
                        component="h5"
                        sx={{ wordBreak: 'break-word' }}
                      >
                        {name}
                      </Typography>
                      <Typography
                        variant="body2"
                        color="text.secondary"
                        data-testid={`member-mapping-previous-${row.user_key}`}
                      >
                        {t('pages.tenantImports.members.previous', { role: previous })}
                      </Typography>
                      <Typography
                        variant="caption"
                        color="text.secondary"
                        sx={{ fontFamily: 'monospace', wordBreak: 'break-all' }}
                      >
                        {t('pages.tenantImports.members.archiveKey', { key: row.user_key })}
                      </Typography>
                    </Box>
                    <Chip
                      size="small"
                      variant="outlined"
                      color={mapped ? 'success' : 'default'}
                      label={
                        mapped
                          ? t('pages.tenantImports.members.mapped')
                          : t('pages.tenantImports.members.pseudonymised')
                      }
                      data-testid={`member-mapping-state-${row.user_key}`}
                    />
                  </Box>
                  <Box
                    sx={{
                      display: 'grid',
                      gridTemplateColumns: { xs: '1fr', md: 'minmax(0, 2fr) minmax(10rem, 1fr)' },
                      columnGap: 2,
                    }}
                  >
                    <FormTextField
                      name={`members.${index}.email`}
                      control={control}
                      type="email"
                      label={t('pages.tenantImports.form.emailFor', { name })}
                      helperText={t('pages.tenantImports.form.emailHelper')}
                    />
                    <FormSelectField
                      name={`members.${index}.role`}
                      control={control}
                      label={t('pages.tenantImports.form.role')}
                      options={roleOptions}
                      helperText={t('pages.tenantImports.form.roleHelper')}
                    />
                  </Box>
                  <Box sx={{ display: 'flex', flexWrap: 'wrap', columnGap: 3 }}>
                    <FormSwitchField
                      name={`members.${index}.management`}
                      control={control}
                      label={t('enums.adminScope.management')}
                      helperText={t('pages.tenantImports.form.managementHelper')}
                    />
                    <FormSwitchField
                      name={`members.${index}.technical`}
                      control={control}
                      label={t('enums.adminScope.technical')}
                      helperText={t('pages.tenantImports.form.technicalHelper')}
                    />
                  </Box>
                </Box>
              );
            })}
          </Box>

          {tooManyMapped && (
            <Alert severity="error" sx={{ mb: 2 }} data-testid="tenant-import-too-many-mapped">
              {t('pages.tenantImports.form.tooManyMembers', {
                max: TENANT_IMPORT_MAX_MAPPED_MEMBERS,
              })}
            </Alert>
          )}

          <Typography
            variant="body2"
            sx={{ mb: 2 }}
            aria-live="polite"
            data-testid="tenant-import-mapping-summary"
          >
            {t('pages.tenantImports.preflight.summary', {
              count: rows.length,
              mapped: mappedCount,
              pseudonymised: rows.length - mappedCount,
            })}
          </Typography>

          <Typography variant="subtitle1" component="h4" sx={{ mb: 1, fontWeight: 500 }}>
            {t('pages.tenantImports.plan.title')}
          </Typography>
          <FormSelectField
            name="plan_key"
            control={control}
            label={t('pages.tenantImports.form.plan')}
            options={planOptions}
            helperText={
              plansStatus === 'error'
                ? t('pages.tenantImports.form.planLoadFailed')
                : t('pages.tenantImports.form.planHelper')
            }
          />

          <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
            {t('pages.tenantImports.preflight.startHint')}
          </Typography>
          <FormActions
            onCancel={() => {
              setRefusal(null);
              reset({ plan_key: DEFAULT_PLAN, members: rowsFrom(record.members) });
            }}
            loading={starting}
            disabled={tooManyMapped}
            saveLabel={t('pages.tenantImports.start')}
            requiresConnectivity
          />
        </Form>
      )}

      <StepUpConfirmDialog
        open={dialogOpen}
        title={t('pages.tenantImports.preflight.confirmTitle')}
        description={dialogDescription}
        confirmLabel={t('pages.tenantImports.preflight.confirmButton')}
        confirmColor="primary"
        testIdPrefix={TENANT_IMPORT_CONFIRM_SURFACE}
        stepUpAction="tenant_import"
        stepUpTarget={record.step_up_target ?? undefined}
        onConfirm={handleConfirm}
        onCancel={() => {
          setPendingStart(null);
          setDialogOpen(false);
        }}
      />
    </Box>
  );
}
