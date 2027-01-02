import { useEffect, useId, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Dialog from '@mui/material/Dialog';
import DialogActions from '@mui/material/DialogActions';
import DialogContent from '@mui/material/DialogContent';
import DialogTitle from '@mui/material/DialogTitle';
import FormControlLabel from '@mui/material/FormControlLabel';
import Radio from '@mui/material/Radio';
import RadioGroup from '@mui/material/RadioGroup';
import Typography from '@mui/material/Typography';
import { getPlantTimelineEvent } from '@/api/endpoints/plantTimeline';
import type { PlantIdentity, PlantTimelineEvent, PlantTimelineEventDetail } from '@/api/types';
import { useNotification } from '@/hooks/useNotification';
import { formatEventTime } from '@/utils/relativeTime';
import { profileErrorKey } from '../profile/profileErrors';
import ServerButton from '../profile/ServerButton';
import { textFieldKey } from '../profile/TextHintsDialog';
import { useDiscardQuestion } from '../profile/useDiscardQuestion';
import { eventText } from './timelineEvents';
import { choiceOf, useEventVisibility, type EventChoice } from './useEventVisibility';

const TEXTS = 'pages.plantTimeline.visibility';
const CHOICES = ['rule', 'public', 'internal'] as const;

interface EventVisibilityDialogProps {
  plantInstanceKey: string;
  event: PlantTimelineEvent;
  identity: PlantIdentity;
  onClose: (isSaved: boolean) => void;
  /** What is stored now, and whether others may see something else since the list was read. */
  onRead: (event: PlantTimelineEvent, isSeenDifferently: boolean) => void;
  /** What the page shows may not be what is stored: read it again. */
  onOutdated: () => void;
}

/** Texts missing from what others see; nothing is missing from an entry they do not see at all. */
const missingFrom = (found: PlantTimelineEventDetail) =>
  found.effective_visibility === 'public' ? found.withheld_texts : [];

/** Who may see one event of a plant (PS-EVT-005, F-44). Mounted while open. */
export default function EventVisibilityDialog({
  plantInstanceKey,
  event,
  identity,
  onClose,
  onRead,
  onOutdated,
}: EventVisibilityDialogProps) {
  const { t } = useTranslation();
  const notification = useNotification();
  const titleId = useId();
  const { choose, dialog } = useEventVisibility(plantInstanceKey);
  const [stored, setStored] = useState(() => choiceOf(event));
  const [choice, setChoice] = useState(stored);
  const [withheld, setWithheld] = useState<string[]>([]);
  const [isWaiting, setIsWaiting] = useState(event.hidden_because === 'waiting');
  const [saving, setSaving] = useState(false);
  /** i18n key of what has to be said about the last attempt. */
  const [problemKey, setProblemKey] = useState<string | null>(null);
  const { leaving, question } = useDiscardQuestion(choice !== stored);
  /** A change nobody answered may be stored, or still arrive. */
  const isUncertain = useRef(false);
  const cancel = () =>
    leaving(() => {
      onClose(false);
      if (isUncertain.current) onOutdated();
    });

  // The list may be older than this dialog, and only the single event says which texts are missing on the profile.
  const isTouched = useRef(false);
  const openedRead = useRef<AbortController | null>(null);
  const { key: eventKey, effective_visibility: listedVisibility } = event;
  useEffect(() => {
    const request = new AbortController();
    openedRead.current = request;
    getPlantTimelineEvent(plantInstanceKey, eventKey, request.signal).then(
      (found) => {
        if (request.signal.aborted) return;
        onRead(found, found.effective_visibility !== listedVisibility);
        setWithheld(missingFrom(found));
        setStored(choiceOf(found));
        setIsWaiting(found.hidden_because === 'waiting');
        if (!isTouched.current) setChoice(choiceOf(found));
      },
      // Saving says what is wrong, if anything is.
      () => undefined,
    );
    return () => request.abort();
  }, [plantInstanceKey, eventKey, listedVisibility, onRead]);

  const missing = (fields: string[]) =>
    t(`${TEXTS}.withheld`, { fields: fields.map((field) => t(textFieldKey(field))).join(', ') });
  const outcome = (saved: PlantTimelineEventDetail) => {
    if (saved.effective_visibility === 'public') return t(`${TEXTS}.nowShown`);
    return saved.hidden_because
      ? t(`pages.plantTimeline.hiddenBecause.${saved.hidden_because}`)
      : t(`${TEXTS}.nowHidden`);
  };
  const finish = (saved: PlantTimelineEventDetail) => {
    onRead(saved, true);
    if (saved.visibility === 'public' && saved.withheld_texts.length > 0)
      notification.warning(`${outcome(saved)} ${missing(saved.withheld_texts)}`);
    else notification.success(outcome(saved));
    onClose(true);
  };
  const save = async () => {
    openedRead.current?.abort();
    setSaving(true);
    setProblemKey(null);
    const result = await choose(eventKey, choice);
    switch (result.state) {
      case 'saved':
        finish(result.event);
        return;
      case 'conflict':
      case 'gone':
        notification.error(t(`${TEXTS}.${result.state}`));
        onClose(false);
        onOutdated();
        return;
      case 'notSaved':
        isUncertain.current = true;
        onRead(result.event, true);
        setStored(choiceOf(result.event));
        setChoice(choiceOf(result.event));
        setWithheld(missingFrom(result.event));
        setIsWaiting(result.event.hidden_because === 'waiting');
        setProblemKey(`${TEXTS}.lookedUp`);
        break;
      case 'unknown':
        isUncertain.current = true;
        setProblemKey(`${TEXTS}.unknown`);
        break;
      case 'textsFirst':
        setProblemKey(`${TEXTS}.textsFirst`);
        break;
      case 'refused':
        setProblemKey(profileErrorKey(result.error));
    }
    setSaving(false);
  };

  const isSeen = identity.effective_visibility !== 'internal';
  const isRetold = event.origin === 'backfill' || event.origin === 'import';
  const help: Record<EventChoice, string> = {
    rule: t(`${TEXTS}.${isWaiting ? 'ruleWaiting' : isRetold ? 'ruleRetold' : 'ruleHelp'}`, {
      name: identity.display_name,
    }),
    public: t(`${TEXTS}.${isSeen ? 'publicHelp' : 'publicHelpUnseen'}`),
    internal: t(`${TEXTS}.internalHelp`),
  };

  return (
    <>
      <Dialog
        open
        onClose={saving ? undefined : cancel}
        maxWidth="xs"
        fullWidth
        aria-labelledby={titleId}
        data-testid="event-visibility-dialog"
      >
        <DialogTitle id={titleId}>{t(`${TEXTS}.title`)}</DialogTitle>
        <DialogContent>
          <Typography sx={{ overflowWrap: 'anywhere' }}>
            {eventText(t, event)}, {formatEventTime(event.occurred_at)}
          </Typography>
          <RadioGroup
            aria-labelledby={titleId}
            value={choice}
            onChange={(_, next) => {
              isTouched.current = true;
              setChoice(next as EventChoice);
            }}
          >
            {CHOICES.map((option) => (
              <Box key={option} sx={{ py: 0.5 }}>
                <FormControlLabel
                  value={option}
                  control={
                    <Radio slotProps={{ input: { 'aria-describedby': `${titleId}-${option}` } }} />
                  }
                  label={t(`${TEXTS}.${option}`)}
                  sx={{ minHeight: 48 }}
                  data-testid={`event-visibility-${option}`}
                />
                <Typography
                  id={`${titleId}-${option}`}
                  variant="body2"
                  color="text.secondary"
                  sx={{ pl: 4, overflowWrap: 'anywhere' }}
                >
                  {help[option]}
                </Typography>
              </Box>
            ))}
          </RadioGroup>
          {withheld.length > 0 && choice !== 'internal' && (
            <Alert severity="info" sx={{ mt: 1 }} data-testid="event-visibility-withheld">
              {missing(withheld)}
            </Alert>
          )}
          <Box role="status">
            {problemKey && (
              <Alert severity="warning" sx={{ mt: 1 }} data-testid="event-visibility-problem">
                {t(problemKey)}
              </Alert>
            )}
          </Box>
        </DialogContent>
        <DialogActions>
          <Button onClick={cancel} disabled={saving} sx={{ minHeight: 48 }}>
            {t('common.cancel')}
          </Button>
          <ServerButton
            variant="contained"
            onClick={() => void save()}
            loading={saving}
            sx={{ minHeight: 48 }}
            data-testid="event-visibility-save"
          >
            {t('common.save')}
          </ServerButton>
        </DialogActions>
      </Dialog>
      {dialog}
      {question}
    </>
  );
}
