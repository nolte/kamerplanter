import { useEffect, useId, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link as RouterLink } from 'react-router-dom';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Checkbox from '@mui/material/Checkbox';
import Collapse from '@mui/material/Collapse';
import FormControlLabel from '@mui/material/FormControlLabel';
import Link from '@mui/material/Link';
import Switch from '@mui/material/Switch';
import ToggleButton from '@mui/material/ToggleButton';
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup';
import Typography from '@mui/material/Typography';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import { listPlantTimeline } from '@/api/endpoints/plantTimeline';
import { EVENT_MODES, type EventMode, type EventPolicy, type PlantEventType } from '@/api/types';
import ConfirmDialog from '@/components/common/ConfirmDialog';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import { useExpertiseLevel } from '@/hooks/useExpertiseLevel';
import { useNotification } from '@/hooks/useNotification';
import { useOnlineStatus } from '@/hooks/useOnlineStatus';
import { EVENT_ICONS } from '../timeline/timelineIcons';
import {
  differs,
  eventTypesOf,
  OWN_ACTION_TYPES,
  QUESTIONS,
  RARE_EVENT_TYPES,
  sent,
  sharedMode,
  typesOf,
  withField,
  withMode,
} from './eventPolicyRules';
import type { EventPolicyState } from './useEventPolicy';

const TELLS = 'pages.plantIdentity.tells';
/** Texts somebody typed or an archive brought along: the server looks through them each time. */
const CHECKED_FIELDS = new Set(['title', 'caption', 'pest_name', 'label']);

interface ToldEventsProps {
  plantInstanceKey: string;
  name: string;
  state: EventPolicyState;
  canEdit: boolean;
}

/** „Was soll {Name} erzählen?“ — three questions, and every kind of event behind "more" (PS-UX-005, F-44). */
export default function ToldEvents({ plantInstanceKey, name, state, canEdit }: ToldEventsProps) {
  const { t } = useTranslation();
  const titleId = useId();
  const moreId = useId();
  const ownHelpId = useId();
  const online = useOnlineStatus();
  const notification = useNotification();
  const [moreOpen, setMoreOpen] = useState(false);
  const [asksReset, setAsksReset] = useState(false);
  const { policy, failed, isSaving, isSaved, isLookedUp } = state;
  const showsOwn = policy?.show_own_actions_immediately ?? false;

  return (
    <Box component="section" aria-labelledby={titleId} data-testid="policy">
      <Typography
        id={titleId}
        component="h3"
        variant="subtitle1"
        sx={{ fontWeight: 600, overflowWrap: 'anywhere' }}
      >
        {t(`${TELLS}.title`, { name })}
      </Typography>
      <Box role="status">
        {(isLookedUp || failed) && (
          <Alert
            severity={failed ? 'error' : 'warning'}
            action={
              <Button
                color="inherit"
                onClick={state.reload}
                sx={{ minHeight: 48 }}
                data-testid="policy-look-again"
              >
                {t(isLookedUp ? 'pages.plantIdentity.notice.lookAgain' : 'common.retry')}
              </Button>
            }
            sx={{ my: 1, flexWrap: 'wrap', '& .MuiAlert-message': { flex: '1 1 200px' } }}
            data-testid="policy-notice"
          >
            {t(`${TELLS}.${failed ? (isLookedUp ? 'unknown' : 'failed') : 'lookedUp'}`, { name })}
          </Alert>
        )}
      </Box>
      {policy === null && !failed && <LoadingSkeleton variant="card" />}
      {policy !== null && (
        <>
          {canEdit && !online && (
            <Typography variant="body2" color="warning.main" data-testid="policy-offline">
              {t('common.pwa.requiresConnectivity')}
            </Typography>
          )}
          <Box sx={{ py: 1 }}>
            {canEdit ? (
              <FormControlLabel
                control={
                  <Switch
                    checked={showsOwn}
                    onChange={(_, isOn) =>
                      state.change({ ...sent(policy), show_own_actions_immediately: isOn })
                    }
                    slotProps={{ input: { 'aria-describedby': ownHelpId } }}
                  />
                }
                disabled={!online}
                label={t(`${TELLS}.own`)}
                sx={{ minHeight: 48 }}
                data-testid="policy-own-actions"
              />
            ) : (
              <Typography sx={{ fontWeight: 500 }} data-testid="policy-own-actions">
                {t(`${TELLS}.own`)}: {t(showsOwn ? 'common.yes' : 'common.no')}
              </Typography>
            )}
            <Typography id={ownHelpId} variant="body2" color="text.secondary">
              {t(`${TELLS}.${showsOwn ? 'ownOn' : 'ownOff'}`)}
            </Typography>
          </Box>

          <Box component="ul" sx={{ m: 0, mt: 1, pl: 2.5, color: 'text.secondary' }}>
            {EVENT_MODES.map((mode) => (
              <Typography key={mode} component="li" variant="body2">
                <strong>{t(`enums.eventMode.${mode}`)}:</strong> {t(`${TELLS}.mode.${mode}`)}
              </Typography>
            ))}
          </Box>
          <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
            {t(`${TELLS}.oneByOne`)}{' '}
            <Link component={RouterLink} to={{ hash: 'timeline' }}>
              {t(`${TELLS}.toTimeline`)}
            </Link>
          </Typography>

          {QUESTIONS.map((question) => {
            const types = typesOf(question, policy);
            const mode = sharedMode(policy, types);
            return (
              <Row
                key={question}
                label={t(`${TELLS}.question.${question}`)}
                mode={mode}
                isLocked={!online}
                onChange={canEdit ? (next) => state.change(withMode(policy, types, next)) : null}
                data-testid={`policy-simple-${question}`}
              >
                {question !== 'watering' && (
                  <Typography variant="body2" color="text.secondary">
                    {types.map((type) => t(`enums.plantEventType.${type}`)).join(', ')}
                  </Typography>
                )}
                {mode === null && (
                  <Typography variant="body2">
                    {t(`${TELLS}.${canEdit ? 'mixed' : 'mixedReadOnly'}`)}
                  </Typography>
                )}
                {showsOwn && question === 'highlights' && <OwnNote />}
              </Row>
            );
          })}

          <Button
            onClick={() => setMoreOpen((shown) => !shown)}
            aria-expanded={moreOpen}
            aria-controls={moreId}
            endIcon={<ExpandMoreIcon sx={{ transform: moreOpen ? 'rotate(180deg)' : undefined }} />}
            sx={{ mt: 1, minHeight: 48 }}
            data-testid="policy-more"
          >
            {t(`${TELLS}.more`)}
          </Button>
          <Collapse in={moreOpen} id={moreId} unmountOnExit>
            <EveryKind
              plantInstanceKey={plantInstanceKey}
              policy={policy}
              isLocked={!online}
              onChange={canEdit ? state.change : null}
            />
            {canEdit && (
              <Button
                variant="outlined"
                onClick={() => setAsksReset(true)}
                sx={{ mt: 2, minHeight: 48 }}
                data-testid="policy-reset"
              >
                {t(`${TELLS}.reset.action`)}
              </Button>
            )}
          </Collapse>
          <Box
            role="status"
            sx={{ minHeight: 24, typography: 'body2', color: 'text.secondary' }}
            data-testid="policy-saving"
          >
            {isSaving ? t(`${TELLS}.saving`) : isSaved && t(`${TELLS}.saved`)}
          </Box>
        </>
      )}
      <ConfirmDialog
        open={asksReset}
        title={t(`${TELLS}.reset.title`)}
        message={t(`${TELLS}.reset.message`)}
        confirmLabel={t(`${TELLS}.reset.action`)}
        onConfirm={() => {
          void state.reset().then((isDone) => {
            setAsksReset(false);
            if (isDone) notification.success(t(`${TELLS}.reset.done`));
          });
        }}
        onCancel={() => setAsksReset(false)}
        loading={isSaving}
        requiresConnectivity
      />
    </Box>
  );
}

function OwnNote({ photoEntry = false }: { photoEntry?: boolean }) {
  const { t } = useTranslation();
  return (
    <Typography variant="body2" sx={{ fontWeight: 500 }} data-testid="policy-own-note">
      {t(`${TELLS}.${photoEntry ? 'ownNotePhotoEntry' : 'ownNote'}`)}
    </Typography>
  );
}

/** One question or one kind of event, and what is to happen with it. */
function Row({
  label,
  icon,
  mode,
  isLocked,
  onChange,
  children,
  'data-testid': testId,
}: {
  label: string;
  icon?: ReactNode;
  mode: EventMode | null;
  isLocked: boolean;
  /** `null`: only to be read. */
  onChange: ((mode: EventMode) => void) | null;
  children?: ReactNode;
  'data-testid': string;
}) {
  const { t } = useTranslation();
  const labelId = useId();
  return (
    <Box sx={{ py: 1.5, borderBottom: 1, borderColor: 'divider' }} data-testid={testId}>
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
        {icon}
        <Typography id={labelId} sx={{ fontWeight: 500 }}>
          {label}
        </Typography>
      </Box>
      {onChange ? (
        <ToggleButtonGroup
          exclusive
          fullWidth
          value={mode}
          disabled={isLocked}
          onChange={(_, next: EventMode | null) => next && onChange(next)}
          aria-labelledby={labelId}
          sx={{ my: 1, maxWidth: 480 }}
        >
          {EVENT_MODES.map((choice) => (
            <ToggleButton
              key={choice}
              value={choice}
              sx={{ minHeight: 48, px: 0.5, lineHeight: 1.2, textTransform: 'none' }}
              data-testid={`policy-mode-${choice}`}
            >
              {t(`enums.eventMode.${choice}`)}
            </ToggleButton>
          ))}
        </ToggleButtonGroup>
      ) : (
        mode && <Typography>{t(`enums.eventMode.${mode}`)}</Typography>
      )}
      {children}
    </Box>
  );
}

/** The rare kinds this plant has an entry of. Asks again only for those still missing, so many of one hide no other. */
async function rareTypesOf(
  plantInstanceKey: string,
  signal: AbortSignal,
): Promise<ReadonlySet<PlantEventType>> {
  const found = new Set<PlantEventType>();
  let missing: PlantEventType[] = [...RARE_EVENT_TYPES];
  while (missing.length > 0) {
    const { items } = await listPlantTimeline(plantInstanceKey, { event_types: missing }, signal);
    for (const event of items) found.add(event.event_type);
    const left = missing.filter((type) => !found.has(type));
    if (left.length === missing.length) break;
    missing = left;
  }
  return found;
}

function EveryKind({
  plantInstanceKey,
  policy,
  isLocked,
  onChange,
}: {
  plantInstanceKey: string;
  policy: EventPolicy;
  isLocked: boolean;
  onChange: EventPolicyState['change'] | null;
}) {
  const { t } = useTranslation();
  const { isFieldVisible } = useExpertiseLevel();
  const showsAll = isFieldVisible('intermediate');
  const [present, setPresent] = useState<ReadonlySet<PlantEventType>>(new Set());

  useEffect(() => {
    if (showsAll) return;
    const request = new AbortController();
    rareTypesOf(plantInstanceKey, request.signal)
      .then(setPresent)
      .catch(() => {
        // Rather one too many than one that is there and cannot be found.
        if (!request.signal.aborted) setPresent(new Set(RARE_EVENT_TYPES));
      });
    return () => request.abort();
  }, [plantInstanceKey, showsAll]);

  const rare: ReadonlySet<PlantEventType> = new Set(RARE_EVENT_TYPES);
  const types = eventTypesOf(policy).filter(
    (type) => showsAll || !rare.has(type) || present.has(type) || differs(policy, type),
  );
  const isShort = types.length < eventTypesOf(policy).length;

  return (
    <Box data-testid="policy-every-kind">
      {types.map((type) => {
        const Icon = EVENT_ICONS[type];
        return (
          <Row
            key={type}
            label={t(`enums.plantEventType.${type}`)}
            icon={Icon && <Icon color="action" aria-hidden />}
            mode={policy.rules[type].mode}
            isLocked={isLocked}
            onChange={onChange && ((mode) => onChange(withMode(policy, [type], mode)))}
            data-testid={`policy-row-${type}`}
          >
            {policy.show_own_actions_immediately && OWN_ACTION_TYPES.has(type) && <OwnNote />}
            {policy.show_own_actions_immediately && type === 'journal_entry' && (
              <OwnNote photoEntry />
            )}
            <Details
              type={type}
              policy={policy}
              isLocked={isLocked}
              onChange={
                onChange && ((field, isShown) => onChange(withField(policy, type, field, isShown)))
              }
            />
          </Row>
        );
      })}
      {isShort && (
        <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
          {t(`${TELLS}.rare`)}
        </Typography>
      )}
    </Box>
  );
}

/** „Was wird gezeigt?“ — only what the server lets a garden release. */
function Details({
  type,
  policy,
  isLocked,
  onChange,
}: {
  type: PlantEventType;
  policy: EventPolicy;
  isLocked: boolean;
  onChange: ((field: string, isShown: boolean) => void) | null;
}) {
  const { t } = useTranslation();
  const id = useId();
  const [isOpen, setIsOpen] = useState(false);
  const fields = policy.disclosable[type] ?? [];
  const shown = policy.rules[type].disclose;
  const nameOf = (field: string) => t(`${TELLS}.field.${field}`, { defaultValue: field });
  const always =
    type === 'phase_changed' || type === 'propagated' ? `always.${type}` : 'always.other';
  return (
    <>
      <Button
        size="small"
        onClick={() => setIsOpen((open) => !open)}
        aria-expanded={isOpen}
        aria-controls={id}
        aria-label={`${t(`${TELLS}.whatIsShown`)} ${t(`enums.plantEventType.${type}`)}`}
        endIcon={<ExpandMoreIcon sx={{ transform: isOpen ? 'rotate(180deg)' : undefined }} />}
        sx={{ minHeight: 48 }}
        data-testid="policy-details"
      >
        {t(`${TELLS}.whatIsShown`)}
      </Button>
      <Collapse in={isOpen} id={id} unmountOnExit>
        <Typography variant="body2">{t(`${TELLS}.${always}`)}</Typography>
        {onChange ? (
          fields.map((field) => (
            <FormControlLabel
              key={field}
              control={
                <Checkbox
                  checked={shown.includes(field)}
                  onChange={(_, isShown) => onChange(field, isShown)}
                />
              }
              disabled={isLocked}
              label={nameOf(field)}
              sx={{ display: 'flex', minHeight: 48 }}
              data-testid={`policy-field-${field}`}
            />
          ))
        ) : (
          <Typography variant="body2">
            {shown.length > 0
              ? t(`${TELLS}.also`, { fields: shown.map(nameOf).join(', ') })
              : t(`${TELLS}.nothingElse`)}
          </Typography>
        )}
        {fields.some((field) => CHECKED_FIELDS.has(field)) && (
          <Typography variant="body2" color="text.secondary">
            {t(`${TELLS}.checked`)}
          </Typography>
        )}
        <Typography variant="body2" color="text.secondary">
          {t(`${TELLS}.never`)}
        </Typography>
      </Collapse>
    </>
  );
}
