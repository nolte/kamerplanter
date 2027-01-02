import { useCallback, useId, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import FormControlLabel from '@mui/material/FormControlLabel';
import Switch from '@mui/material/Switch';
import Typography from '@mui/material/Typography';
import {
  getPlantBeforeAfter,
  getPlantProfileViews,
  getPlantYearReview,
} from '@/api/endpoints/plantIdentity';
import type { PlantIdentity } from '@/api/types';
import { yearReviewText } from '@/components/plantProfile/yearReviewText';
import { useOnlineStatus } from '@/hooks/useOnlineStatus';
import MemberComparison from './MemberComparison';
import { useProfilePart, type ProfilePart } from './useProfilePart';

const EXTRAS = 'pages.plantIdentity.extras';
const SHARED = 'pages.publicProfile.extras';

export type ExtraSwitch = 'show_year_review' | 'show_before_after';

interface ProfileExtrasProps {
  identity: PlantIdentity;
  /** Other people can see the profile now. */
  isSeen: boolean;
  /** Changes with everything that may concern what is on the profile. */
  version: string;
  /** A switch of the profile is being saved: the next one has to wait. */
  isSwitching: boolean;
  /** `null`: only to be read. */
  onSwitch: ((which: ExtraSwitch, isOn: boolean) => void) | null;
}

/** PS-UX-016..018 (F-45) — how often the profile was looked at, the year in numbers, and then and now. */
export default function ProfileExtras({
  identity,
  isSeen,
  version,
  isSwitching,
  onSwitch,
}: ProfileExtrasProps) {
  const { t } = useTranslation();
  const isResting = identity.status !== 'active';
  return (
    <>
      {onSwitch && (
        <Views
          plantInstanceKey={identity.plant_instance_key}
          version={version}
          isResting={isResting}
        />
      )}
      {isResting ? (
        <Typography variant="body2" color="text.secondary" data-testid="identity-extras-resting">
          {t(`${EXTRAS}.resting`)}
        </Typography>
      ) : (
        <>
          <YearReview
            identity={identity}
            isSeen={isSeen}
            version={version}
            isSwitching={isSwitching}
            onSwitch={onSwitch}
          />
          <BeforeAfter
            identity={identity}
            isSeen={isSeen}
            version={version}
            isSwitching={isSwitching}
            onSwitch={onSwitch}
          />
        </>
      )}
    </>
  );
}

function Views({
  plantInstanceKey,
  version,
  isResting,
}: {
  plantInstanceKey: string;
  version: string;
  isResting: boolean;
}) {
  const { t } = useTranslation();
  const read = useCallback(
    (signal: AbortSignal) => getPlantProfileViews(plantInstanceKey, signal),
    [plantInstanceKey],
  );
  const part = useProfilePart(read, { version });
  return (
    <Section title={t(`${EXTRAS}.views.title`)} part={part} data-testid="identity-view-count">
      {part.data && (
        <>
          <Typography>
            {part.data.total === 0
              ? t(`${EXTRAS}.views.none`)
              : t(`${EXTRAS}.views.count`, { count: part.data.total })}
          </Typography>
          <Typography variant="body2" color="text.secondary">
            {t(`${EXTRAS}.views.help`)}
            {isResting && ` ${t(`${EXTRAS}.views.resting`)}`}
          </Typography>
        </>
      )}
    </Section>
  );
}

interface ExtraProps {
  identity: PlantIdentity;
  isSeen: boolean;
  version: string;
  isSwitching: boolean;
  onSwitch: ProfileExtrasProps['onSwitch'];
}

function YearReview({ identity, isSeen, version, isSwitching, onSwitch }: ExtraProps) {
  const { t } = useTranslation();
  const key = identity.plant_instance_key;
  const read = useCallback(
    async (signal: AbortSignal) => {
      const running = await getPlantYearReview(key, undefined, signal);
      const last = await getPlantYearReview(key, running.public_year, signal);
      return { publicYear: running.public_year, running: running.review, last: last.review };
    },
    [key],
  );
  const part = useProfilePart(read, { version });
  const { data } = part;
  const isOn = identity.show_year_review;
  const help = !isOn ? 'off' : data?.last === null ? 'onEmpty' : isSeen ? 'on' : 'onUnseen';
  const years = [
    ['last', data?.last],
    ['running', data?.running],
  ] as const;
  return (
    <Section title={t(`${SHARED}.yearReview.title`)} part={part} data-testid="identity-year-review">
      {data && (
        <>
          {years.map(
            ([which, review]) =>
              review && (
                <Box key={which} sx={{ mt: 1 }} data-testid={`year-review-${which}`}>
                  <Typography variant="body2" color="text.secondary">
                    {t(`${EXTRAS}.yearReview.${which}`)}
                  </Typography>
                  <Typography sx={{ overflowWrap: 'anywhere' }}>
                    {yearReviewText(t, identity.display_name, review)}
                  </Typography>
                </Box>
              ),
          )}
          {!data.last && !data.running && <Typography>{t(`${EXTRAS}.yearReview.none`)}</Typography>}
          <OnProfile
            isOn={isOn}
            isSaving={isSwitching}
            help={t(`${EXTRAS}.yearReview.${help}`, { year: String(data.publicYear) })}
            onChange={onSwitch && ((next) => onSwitch('show_year_review', next))}
          />
        </>
      )}
    </Section>
  );
}

function BeforeAfter({ identity, isSeen, version, isSwitching, onSwitch }: ExtraProps) {
  const { t } = useTranslation();
  const key = identity.plant_instance_key;
  const read = useCallback((signal: AbortSignal) => getPlantBeforeAfter(key, signal), [key]);
  const part = useProfilePart(read, { version });
  const isOn = identity.show_before_after;
  const pair = part.data;
  const help = !isOn ? 'off' : pair ? 'on' : 'onEmpty';
  return (
    <Section
      title={t(`${SHARED}.comparison.title`)}
      part={part}
      data-testid="identity-before-after"
    >
      {pair !== undefined && (
        <>
          <Typography variant="body2" color="text.secondary">
            {t(`${EXTRAS}.comparison.${pair ? 'intro' : isSeen ? 'none' : 'noneUnseen'}`)}
          </Typography>
          {pair && <MemberComparison pair={pair} />}
          <OnProfile
            isOn={isOn}
            isSaving={isSwitching}
            help={t(`${EXTRAS}.comparison.${help}`)}
            onChange={onSwitch && ((next) => onSwitch('show_before_after', next))}
          />
        </>
      )}
    </Section>
  );
}

function Section({
  title,
  part,
  children,
  'data-testid': testId,
}: {
  title: string;
  part: ProfilePart<unknown>;
  children: ReactNode;
  'data-testid': string;
}) {
  const { t } = useTranslation();
  const titleId = useId();
  return (
    <Box
      component="section"
      aria-labelledby={titleId}
      aria-busy={part.data === undefined && !part.failed}
      data-testid={testId}
    >
      <Typography id={titleId} component="h3" variant="subtitle1" sx={{ fontWeight: 600 }}>
        {title}
      </Typography>
      {children}
      <Box role="status">
        {part.failed && (
          <Alert
            severity="warning"
            action={
              <Button color="inherit" onClick={part.retry} sx={{ minHeight: 48 }}>
                {t('common.retry')}
              </Button>
            }
            sx={{ mt: 1 }}
          >
            {t(`${EXTRAS}.failed`)}
          </Alert>
        )}
      </Box>
    </Box>
  );
}

/** „Auf dem Profil zeigen“, and what others then see. */
function OnProfile({
  isOn,
  isSaving,
  help,
  onChange,
}: {
  isOn: boolean;
  isSaving: boolean;
  help: string;
  onChange: ((isOn: boolean) => void) | null;
}) {
  const { t } = useTranslation();
  const helpId = useId();
  const online = useOnlineStatus();
  return (
    <Box sx={{ mt: 1 }}>
      {onChange ? (
        <FormControlLabel
          control={
            <Switch
              checked={isOn}
              onChange={(_, next) => {
                if (!isSaving) onChange(next);
              }}
              // Not `disabled`: that would take the keyboard away from the switch just pressed.
              slotProps={{ input: { 'aria-describedby': helpId, 'aria-disabled': isSaving } }}
            />
          }
          disabled={!online}
          label={t(`${EXTRAS}.show`)}
          sx={{ minHeight: 48, opacity: isSaving ? 0.6 : 1 }}
          data-testid="extra-on-profile"
        />
      ) : (
        <Typography sx={{ fontWeight: 500 }} data-testid="extra-on-profile">
          {t(`${EXTRAS}.show`)}: {t(isOn ? 'common.yes' : 'common.no')}
        </Typography>
      )}
      <Typography id={helpId} variant="body2" color="text.secondary">
        {onChange && !online && `${t('common.pwa.requiresConnectivity')}. `}
        {help}
      </Typography>
    </Box>
  );
}
