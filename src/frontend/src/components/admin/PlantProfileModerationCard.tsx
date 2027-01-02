import { useCallback, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { zodResolver } from '@hookform/resolvers/zod';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Chip from '@mui/material/Chip';
import MenuItem from '@mui/material/MenuItem';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import GppMaybeIcon from '@mui/icons-material/GppMaybe';
import ConfirmDialog from '@/components/common/ConfirmDialog';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import OptionsLoadError from '@/components/common/OptionsLoadError';
import StepUpConfirmDialog, {
  type StepUpConfirmation,
} from '@/components/common/StepUpConfirmDialog';
import Form from '@/components/form/Form';
import FormTextField from '@/components/form/FormTextField';
import {
  BLOCKED_PROFILES_SHOWN,
  blockProfile,
  findProfile,
  listBlockedProfiles,
  releaseProfile,
} from '@/api/endpoints/adminPlantProfiles';
import { isApiError } from '@/api/errors';
import {
  PROFILE_RELEASE_REASONS,
  PROFILE_REPORT_REASONS,
  type ModeratedProfile,
  type ProfileModeration,
} from '@/api/types';
import { isFullMode } from '@/config/mode';
import { useApiError } from '@/hooks/useApiError';
import { useAsyncOptions } from '@/hooks/useAsyncOptions';
import { useNotification } from '@/hooks/useNotification';
import { useStepUpResume } from '@/hooks/useStepUpReauth';
import { formatDate } from '@/utils/formatting';
import { toCredentialStepUpBody } from '@/utils/stepUp';

const STEP_UP_SURFACE = 'moderate-profile';

interface Chosen {
  profile: ModeratedProfile;
  reason: ProfileModeration['reason'];
}

/** The slug in what somebody pasted: a whole link, one with a secret part, or only the slug. */
export function slugOf(pasted: string): string {
  const path = pasted.trim().split(/[?#]/)[0].replace(/\/+$/, '');
  return path.slice(path.lastIndexOf('/') + 1).split('~')[0];
}

/**
 * Platform admin: block a single plant profile, or lift the block (F-42, REQ-055 §9.5).
 *
 * The admin sees the address and the state, never a text of the profile or whose it is. With a sign-in both acts need
 * a step-up bound to the profile; in light mode, where nobody signs in, a plain confirmation.
 */
export default function PlantProfileModerationCard() {
  const { t } = useTranslation();
  const notify = useNotification();
  const { handleError } = useApiError();
  const {
    options: blocked,
    loading,
    settled,
    error,
    reload,
  } = useAsyncOptions(listBlockedProfiles);
  // `null`: looked for and not there.
  const [found, setFound] = useState<ModeratedProfile | null | undefined>(undefined);
  const [searching, setSearching] = useState(false);
  // Kept after the dialog closes: its text must not change while it fades out.
  const [chosen, setChosen] = useState<Chosen | null>(null);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const headingRef = useRef<HTMLHeadingElement>(null);
  useStepUpResume(STEP_UP_SURFACE);

  const schema = z.object({
    address: z.string().refine((text) => slugOf(text) !== '', t('validation.required')),
  });
  const { control, handleSubmit } = useForm<{ address: string }>({
    resolver: zodResolver(schema),
    defaultValues: { address: '' },
  });

  const search = async ({ address }: { address: string }) => {
    setSearching(true);
    try {
      setFound(await findProfile(slugOf(address)));
    } catch (err) {
      if (isApiError(err) && err.statusCode === 404) setFound(null);
      else handleError(err);
    } finally {
      setSearching(false);
    }
  };

  const choose = useCallback((next: Chosen) => {
    setChosen(next);
    setOpen(true);
  }, []);

  const act = async (stepUp: Omit<ProfileModeration, 'reason'>) => {
    if (!chosen) return;
    const { profile, reason } = chosen;
    await (profile.is_blocked ? releaseProfile : blockProfile)(profile.key, { reason, ...stepUp });
    notify.success(
      t(`pages.plantProfileModeration.${profile.is_blocked ? 'release' : 'block'}.done`),
    );
    setOpen(false);
    setFound(undefined);
    reload();
  };

  const confirmPlainly = async () => {
    setBusy(true);
    try {
      await act({});
    } catch (err) {
      handleError(err);
      setOpen(false);
      reload();
    } finally {
      setBusy(false);
    }
  };

  const verb = chosen?.profile.is_blocked ? 'release' : 'block';
  const dialog = {
    open: open && chosen !== null,
    title: t(`pages.plantProfileModeration.${verb}.title`),
    confirmLabel: t(`pages.plantProfileModeration.${verb}.button`),
    onCancel: () => setOpen(false),
  };
  const text = chosen?.profile.is_deleted
    ? t('pages.plantProfileModeration.release.textDeleted')
    : t(`pages.plantProfileModeration.${verb}.text`, { slug: chosen?.profile.public_slug ?? '' });

  return (
    <Card variant="outlined" data-testid="plant-profile-moderation-card">
      <CardContent>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5, mb: 1 }}>
          <GppMaybeIcon color="primary" aria-hidden />
          <Typography
            variant="h6"
            component="h2"
            ref={headingRef}
            tabIndex={-1}
            sx={{ outline: 'none' }}
          >
            {t('pages.plantProfileModeration.title')}
          </Typography>
        </Box>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          {t('pages.plantProfileModeration.intro')}
        </Typography>

        <Form
          onSubmit={handleSubmit(search)}
          sx={{
            display: 'flex',
            flexDirection: { xs: 'column', sm: 'row' },
            gap: 1,
            alignItems: { sm: 'flex-start' },
          }}
        >
          <FormTextField
            name="address"
            control={control}
            label={t('pages.plantProfileModeration.address')}
            helperText={t('pages.plantProfileModeration.addressHelper')}
          />
          <Button
            type="submit"
            variant="outlined"
            disabled={searching}
            sx={{ minHeight: 48, mt: { sm: 1 }, flexShrink: 0 }}
            data-testid="profile-find"
          >
            {t('pages.plantProfileModeration.find')}
          </Button>
        </Form>
        <Box role="status">
          {found === null && (
            <Typography variant="body2" data-testid="profile-find-nothing">
              {t('pages.plantProfileModeration.notFound')}
            </Typography>
          )}
        </Box>
        {found && (
          <Box sx={{ mt: 1 }} data-testid="profile-found">
            <ProfileRow key={found.key} profile={found} onChoose={choose} />
          </Box>
        )}

        <Typography variant="subtitle1" component="p" id="blocked-profiles" sx={{ mt: 3, mb: 1 }}>
          {t('pages.plantProfileModeration.blocked')}
        </Typography>
        {loading && !settled && <LoadingSkeleton variant="card" />}
        {error && (
          <OptionsLoadError
            onRetry={reload}
            messageKey="errors.loadFailed"
            data-testid="blocked-profiles-error"
          />
        )}
        {settled && !error && blocked.length === 0 && (
          <Typography variant="body2" data-testid="blocked-profiles-empty">
            {t('pages.plantProfileModeration.empty')}
          </Typography>
        )}
        {!error && blocked.length > 0 && (
          <Box
            component="ul"
            aria-labelledby="blocked-profiles"
            sx={{ listStyle: 'none', m: 0, p: 0, display: 'grid', gap: 2 }}
          >
            {blocked.slice(0, BLOCKED_PROFILES_SHOWN).map((profile) => (
              <li key={profile.key}>
                <ProfileRow profile={profile} onChoose={choose} />
              </li>
            ))}
          </Box>
        )}
        {!error && blocked.length > BLOCKED_PROFILES_SHOWN && (
          <Typography variant="body2" sx={{ mt: 2 }} data-testid="blocked-profiles-more">
            {t('pages.plantProfileModeration.more', { shown: BLOCKED_PROFILES_SHOWN })}
          </Typography>
        )}
      </CardContent>

      {isFullMode ? (
        <StepUpConfirmDialog
          {...dialog}
          description={text}
          confirmColor={verb === 'block' ? 'error' : 'primary'}
          stepUpAction="plant_identity_moderation"
          stepUpTarget={chosen?.profile.key ?? ''}
          testIdPrefix={STEP_UP_SURFACE}
          onConfirm={(confirmation: StepUpConfirmation) =>
            act(toCredentialStepUpBody(confirmation))
          }
        />
      ) : (
        <ConfirmDialog
          {...dialog}
          message={text}
          destructive={verb === 'block'}
          loading={busy}
          onConfirm={() => void confirmPlainly()}
          onExited={() => {
            if (document.activeElement === document.body) headingRef.current?.focus();
          }}
        />
      )}
    </Card>
  );
}

/** One profile with the reason for what can be done to it. */
function ProfileRow({
  profile,
  onChoose,
}: {
  profile: ModeratedProfile;
  onChoose: (chosen: Chosen) => void;
}) {
  const { t } = useTranslation();
  const [reason, setReason] = useState<ProfileModeration['reason'] | ''>('');
  const [missing, setMissing] = useState(false);
  const verb = profile.is_blocked ? 'release' : 'block';
  const reasons = profile.is_blocked ? PROFILE_RELEASE_REASONS : PROFILE_REPORT_REASONS;
  const enumName = profile.is_blocked ? 'profileReleaseReason' : 'profileReportReason';
  const slug = profile.public_slug ?? t('pages.plantProfileModeration.noAddress');

  return (
    <Box
      sx={{ bgcolor: 'action.hover', borderRadius: 1, p: 1.5 }}
      data-testid={`profile-row-${profile.key}`}
    >
      <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 1 }}>
        <Typography sx={{ fontWeight: 'fontWeightMedium', overflowWrap: 'anywhere' }}>
          {slug}
        </Typography>
        <Chip
          size="small"
          color={profile.is_blocked ? 'warning' : 'default'}
          label={t(`pages.plantProfileModeration.${profile.is_blocked ? 'isBlocked' : 'isOpen'}`)}
        />
        {profile.is_deleted && (
          <Chip size="small" label={t('pages.plantProfileModeration.isDeleted')} />
        )}
      </Box>
      {profile.updated_at && (
        <Typography variant="body2" color="text.secondary">
          {t('pages.plantProfileModeration.since', { date: formatDate(profile.updated_at) })}
        </Typography>
      )}
      {profile.is_deleted && (
        <Typography variant="body2" color="text.secondary">
          {t('pages.plantProfileModeration.deletedHint')}
        </Typography>
      )}
      <Box
        sx={{
          display: 'flex',
          flexDirection: { xs: 'column', sm: 'row' },
          gap: 1,
          mt: 1.5,
          alignItems: { sm: 'flex-start' },
        }}
      >
        <TextField
          select
          fullWidth
          size="small"
          required
          label={t('pages.plantProfileModeration.reason')}
          value={reason}
          onChange={(event) => {
            setReason(event.target.value as ProfileModeration['reason']);
            setMissing(false);
          }}
          error={missing}
          helperText={
            missing ? t('validation.required') : t('pages.plantProfileModeration.reasonHelper')
          }
          data-testid={`profile-reason-${profile.key}`}
        >
          {reasons.map((value) => (
            <MenuItem key={value} value={value}>
              {t(`enums.${enumName}.${value}`)}
            </MenuItem>
          ))}
        </TextField>
        <Button
          variant="outlined"
          color={profile.is_blocked ? 'primary' : 'error'}
          onClick={() => {
            if (reason) onChoose({ profile, reason });
            else setMissing(true);
          }}
          aria-label={t(`pages.plantProfileModeration.${verb}.action`, { slug })}
          sx={{ minHeight: { xs: 48, sm: 40 }, flexShrink: 0 }}
          data-testid={`profile-${verb}-${profile.key}`}
        >
          {t(`pages.plantProfileModeration.${verb}.button`)}
        </Button>
      </Box>
    </Box>
  );
}
