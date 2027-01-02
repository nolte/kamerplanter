import { useEffect, useId, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useForm, useWatch } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import ToggleButton from '@mui/material/ToggleButton';
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup';
import Typography from '@mui/material/Typography';
import ContentCopyIcon from '@mui/icons-material/ContentCopy';
import ShareIcon from '@mui/icons-material/Share';
import FormTextField from '@/components/form/FormTextField';
import UnsavedChangesGuard from '@/components/form/UnsavedChangesGuard';
import { useNotification } from '@/hooks/useNotification';
import { createPlantIdentity, setPlantIdentityVisibility } from '@/api/endpoints/plantIdentity';
import {
  IDENTITY_VISIBILITIES,
  PERSONALITY_PRESETS,
  type PlantIdentity,
  type PlantIdentityStart,
} from '@/api/types';
import LevelChoice from './LevelChoice';
import { isProfileOutdated, profileErrorKey } from './profileErrors';
import type { LinkWish } from './ProfileLink';
import { isOutcomeUnknown, readAgain, type ProfileNotice } from './profileNotice';
import ProfilePreviewCard from './ProfilePreviewCard';
import ServerButton from './ServerButton';
import { useDiscardQuestion } from './useDiscardQuestion';
import { useProfilePreview, type ProfilePreview } from './useProfilePreview';
import { useTextHints } from './useTextHints';

const schema = z.object({
  name: z.string().trim().min(1).max(60),
  tone: z.enum(PERSONALITY_PRESETS),
  level: z.enum(IDENTITY_VISIBILITIES),
  indexing: z.boolean(),
});
type WizardData = z.infer<typeof schema>;

/** How far the wizard came: the profile exists, and what has to be said about who can see it. */
export interface WizardResult {
  identity: PlantIdentity;
  /** What to do with the link once it is there. */
  wish: LinkWish | null;
  notice: ProfileNotice | null;
}

interface ProfileWizardProps {
  plantInstanceKey: string;
  start: PlantIdentityStart;
  onCancel: () => void;
  onDone: (result: WizardResult) => void;
  /** The plant got a profile elsewhere meanwhile, or lost it. */
  onOutdated: () => void;
}

/** PS-UX-002 — a profile in three steps: name, who may see it, preview. Nothing is saved before the last one. */
export default function ProfileWizard({
  plantInstanceKey,
  start,
  onCancel,
  onDone,
  onOutdated,
}: ProfileWizardProps) {
  const { t } = useTranslation();
  const notification = useNotification();
  const levelTitleId = useId();
  const headingRef = useRef<HTMLHeadingElement>(null);
  const { askingAboutTexts, dialog } = useTextHints();
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [saving, setSaving] = useState<LinkWish | 'save' | null>(null);
  const [error, setError] = useState<string | null>(null);

  const {
    control,
    trigger,
    getValues,
    setValue,
    formState: { isDirty },
  } = useForm<WizardData>({
    resolver: zodResolver(schema),
    defaultValues: {
      name: start.display_name,
      tone: 'friendly',
      level: 'internal',
      indexing: false,
    },
  });
  const { name, tone, level, indexing } = useWatch({ control }) as WizardData;
  const shownName = name.trim() || start.display_name;

  const { leaving, question } = useDiscardQuestion(isDirty);

  // The new step replaces the button that led here.
  useEffect(() => {
    headingRef.current?.focus();
  }, [step]);

  const toLevels = async () => {
    if (await trigger('name')) setStep(2);
  };

  const save = async (wish: LinkWish | null) => {
    setSaving(wish ?? 'save');
    setError(null);
    const values = getValues();
    let identity: PlantIdentity;
    try {
      identity = await createPlantIdentity(plantInstanceKey, {
        display_name: values.name.trim(),
        personality_preset: values.tone,
      });
    } catch (err) {
      if (isProfileOutdated(err)) {
        onOutdated();
        return;
      }
      setError(profileErrorKey(err));
      setSaving(null);
      return;
    }
    const succeed = (saved: PlantIdentity) => {
      const savedLevel = t(`enums.identityVisibility.${saved.visibility}`);
      notification.success(
        t('pages.plantIdentity.wizard.saved', { name: saved.display_name, level: savedLevel }),
      );
      onDone({
        identity: saved,
        wish: saved.visibility === 'internal' ? null : wish,
        notice: null,
      });
    };
    if (values.level === 'internal') {
      succeed(identity);
      return;
    }
    // From here on the profile exists, whatever happens: the card shows it, and the level can be chosen there.
    try {
      const shared = await askingAboutTexts((confirmed) =>
        setPlantIdentityVisibility(plantInstanceKey, values.level, values.indexing, confirmed),
      );
      if (shared !== null) succeed(shared);
      else
        onDone({
          identity,
          wish: null,
          notice: { textKey: 'pages.plantIdentity.level.notPublished' },
        });
    } catch (err) {
      if (isProfileOutdated(err)) {
        onOutdated();
        return;
      }
      if (!isOutcomeUnknown(err)) {
        const notice = { textKey: profileErrorKey(err), savedLevel: identity.visibility };
        onDone({ identity, wish: null, notice });
        return;
      }
      const found = await readAgain(plantInstanceKey);
      if (found.identity?.visibility === values.level) succeed(found.identity);
      else onDone({ identity: found.identity ?? identity, wish: null, notice: found.notice });
    }
  };

  // At the level of the garden the server has nothing public to show; what it would be says more than an empty card.
  const preview = useProfilePreview(plantInstanceKey, level === 'internal' ? 'unlisted' : level, {
    displayName: name.trim(),
    enabled: step === 3,
  });
  const isSeen = preview.data !== null && !preview.failed;

  const titleKey = {
    1: 'pages.plantIdentity.wizard.nameTitle',
    2: 'pages.plantIdentity.level.title',
    3: 'pages.plantIdentity.wizard.previewTitle',
  }[step];

  return (
    <Box
      component="form"
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        if (step === 1) void toLevels();
      }}
      sx={{ maxWidth: 640 }}
      data-testid={`identity-step-${step}`}
    >
      <UnsavedChangesGuard dirty={isDirty} />
      <Typography variant="body2" color="text.secondary">
        {t('pages.plantIdentity.wizard.step', { step })}
      </Typography>
      <Typography
        ref={headingRef}
        tabIndex={-1}
        id={levelTitleId}
        component="h2"
        variant="h5"
        sx={{ mb: 2, outline: 'none' }}
      >
        {t(titleKey)}
      </Typography>

      {step === 1 && (
        <>
          <FormTextField
            name="name"
            control={control}
            label={t('pages.plantIdentity.wizard.name')}
            helperText={t('pages.plantIdentity.wizard.nameHelp')}
            required
          />
          <ToneChoice
            name={shownName}
            value={tone}
            onChange={(next) => setValue('tone', next, { shouldDirty: true })}
          />
        </>
      )}
      {step === 2 && (
        <LevelChoice
          value={level}
          onChange={(next) => setValue('level', next, { shouldDirty: true })}
          indexing={indexing}
          onIndexingChange={(next) => setValue('indexing', next, { shouldDirty: true })}
          restriction={start.visibility_restriction}
          firstTime
          name={shownName}
          showsOwnActions
          labelledBy={levelTitleId}
        />
      )}
      {step === 3 && <PreviewStep preview={preview} name={name.trim()} level={level} />}

      {error && (
        <Alert severity="error" sx={{ mt: 2 }} data-testid="identity-wizard-error">
          {t(error)}
        </Alert>
      )}

      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, mt: 3 }}>
        <Button
          onClick={step === 1 ? () => leaving(onCancel) : () => setStep(step === 3 ? 2 : 1)}
          disabled={saving !== null}
          sx={{ minHeight: 48 }}
          data-testid="identity-back"
        >
          {t(step === 1 ? 'common.cancel' : 'pages.plantIdentity.wizard.back')}
        </Button>
        {step < 3 && (
          <Button
            variant="contained"
            onClick={step === 1 ? () => void toLevels() : () => setStep(3)}
            sx={{ minHeight: 48 }}
            data-testid="identity-next"
          >
            {t('pages.plantIdentity.wizard.next')}
          </Button>
        )}
        {step === 3 && level === 'internal' && (
          <ServerButton
            variant="contained"
            onClick={() => void save(null)}
            disabled={!isSeen}
            loading={saving === 'save'}
            sx={{ minHeight: 48 }}
            data-testid="identity-publish"
          >
            {t('pages.plantIdentity.wizard.save')}
          </ServerButton>
        )}
        {step === 3 && level !== 'internal' && (
          <>
            <ServerButton
              variant="contained"
              startIcon={<ContentCopyIcon />}
              onClick={() => void save('copy')}
              loading={saving === 'copy'}
              disabled={saving !== null || !isSeen}
              sx={{ minHeight: 48 }}
              data-testid="identity-copy-link"
            >
              {t('pages.plantIdentity.link.copy')}
            </ServerButton>
            <ServerButton
              variant="outlined"
              startIcon={<ShareIcon />}
              onClick={() => void save('share')}
              loading={saving === 'share'}
              disabled={saving !== null || !isSeen}
              sx={{ minHeight: 48 }}
              data-testid="identity-share"
            >
              {t('pages.plantIdentity.link.share')}
            </ServerButton>
          </>
        )}
      </Box>
      {dialog}
      {question}
    </Box>
  );
}

/** „So klingt Mona“ — used by the edit dialog too. */
export function ToneChoice({
  name,
  value,
  onChange,
}: {
  name: string;
  value: WizardData['tone'];
  onChange: (tone: WizardData['tone']) => void;
}) {
  const { t } = useTranslation();
  const labelId = useId();
  return (
    <Box sx={{ mb: 2 }}>
      <Typography id={labelId} sx={{ fontWeight: 600, overflowWrap: 'anywhere' }}>
        {t('pages.plantIdentity.wizard.toneTitle', { name })}
      </Typography>
      <Typography
        sx={{ my: 1, overflowWrap: 'anywhere' }}
        aria-live="polite"
        data-testid="identity-tone-sample"
      >
        {t(`pages.plantIdentity.wizard.sample.${value}`, { name })}
      </Typography>
      <ToggleButtonGroup
        exclusive
        value={value}
        onChange={(_, next: WizardData['tone'] | null) => next && onChange(next)}
        aria-labelledby={labelId}
      >
        {PERSONALITY_PRESETS.map((tone) => (
          <ToggleButton
            key={tone}
            value={tone}
            sx={{ minHeight: 44, textTransform: 'none' }}
            data-testid={`identity-tone-${tone}`}
          >
            {t(`enums.personalityPreset.${tone}`)}
          </ToggleButton>
        ))}
      </ToggleButtonGroup>
      <Typography variant="body2" color="text.secondary" sx={{ mt: 1, overflowWrap: 'anywhere' }}>
        {t('pages.plantIdentity.wizard.toneHelp', { name })}
      </Typography>
    </Box>
  );
}

function PreviewStep({
  preview,
  name,
  level,
}: {
  preview: ProfilePreview;
  name: string;
  level: WizardData['level'];
}) {
  const { t, i18n } = useTranslation();
  return (
    <>
      <Typography sx={{ mb: 2 }} data-testid="identity-what-happens">
        {t(`pages.plantIdentity.wizard.preview.${level}`)}
      </Typography>
      <ProfilePreviewCard
        preview={preview}
        language={i18n.language}
        instead={{ display_name: name }}
      />
    </>
  );
}
