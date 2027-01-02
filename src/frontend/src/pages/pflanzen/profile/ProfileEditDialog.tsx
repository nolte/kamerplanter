import { useEffect, useId, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Controller, useFieldArray, useWatch } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import DialogContent from '@mui/material/DialogContent';
import DialogTitle from '@mui/material/DialogTitle';
import IconButton from '@mui/material/IconButton';
import Tooltip from '@mui/material/Tooltip';
import Typography from '@mui/material/Typography';
import useMediaQuery from '@mui/material/useMediaQuery';
import { useTheme } from '@mui/material/styles';
import AddIcon from '@mui/icons-material/Add';
import DeleteIcon from '@mui/icons-material/Delete';
import FormActions from '@/components/form/FormActions';
import FormDateField from '@/components/form/FormDateField';
import FormDialog from '@/components/form/FormDialog';
import FormRow from '@/components/form/FormRow';
import FormSelectField from '@/components/form/FormSelectField';
import FormSwitchField from '@/components/form/FormSwitchField';
import FormTextField from '@/components/form/FormTextField';
import UnsavedChangesGuard from '@/components/form/UnsavedChangesGuard';
import { updatePlantIdentity } from '@/api/endpoints/plantIdentity';
import { listPlantPhotos } from '@/api/endpoints/plantPhotos';
import {
  LOCATION_DISCLOSURES,
  PERSONALITY_PRESETS,
  SINCE_PRECISIONS,
  type PlantIdentity,
  type PlantIdentityFields,
} from '@/api/types';
import { useDialogForm } from '@/hooks/useDialogForm';
import { captureHandledError } from '@/observability/errorTracking';
import { SUPPORTED_LOCALES } from '@/i18n/i18n';
import { formatLanguageName } from '@/utils/formatting';
import PhotoChoice from './PhotoChoice';
import { isProfileOutdated, profileErrorKey } from './profileErrors';
import { isOutcomeUnknown } from './profileNotice';
import { ToneChoice } from './ProfileWizard';
import { useTextHints } from './useTextHints';

const MAX_LINKS = 4;

/** Mirrors `IdentityUpdate`; the server stays the authority. */
function profileSchema(invalidLink: string) {
  return z.object({
    display_name: z.string().trim().min(1).max(60),
    bio: z.string().trim().max(500),
    ambience_text: z.string().trim().max(80),
    origin_text: z.string().trim().max(120),
    since_date: z.string(),
    since_precision: z.enum(SINCE_PRECISIONS),
    age_display: z.boolean(),
    show_cultivar: z.boolean(),
    show_lifespan: z.boolean(),
    location_disclosure: z.enum(LOCATION_DISCLOSURES),
    location_label: z.string().trim().max(100),
    links: z
      .array(
        z.object({
          label: z.string().trim().min(1).max(60),
          url: z
            .string()
            .trim()
            .max(500)
            .refine((url) => /^https:\/\/[^\s/]+\.[^\s/]+/i.test(url), { message: invalidLink }),
        }),
      )
      .max(MAX_LINKS),
    language: z.string().min(2),
    personality_preset: z.enum(PERSONALITY_PRESETS),
    avatar_attachment_id: z.string().nullable(),
    header_attachment_id: z.string().nullable(),
  });
}
type ProfileForm = z.infer<ReturnType<typeof profileSchema>>;

function toForm(identity: PlantIdentity): ProfileForm {
  return {
    display_name: identity.display_name,
    bio: identity.bio ?? '',
    ambience_text: identity.ambience_text ?? '',
    origin_text: identity.origin_text ?? '',
    since_date: identity.since_date ?? '',
    since_precision: identity.since_precision,
    age_display: identity.age_display,
    show_cultivar: identity.show_cultivar,
    show_lifespan: identity.show_lifespan,
    location_disclosure: identity.location_disclosure,
    location_label: identity.location_label ?? '',
    links: identity.links.map(({ label, url }) => ({ label, url })),
    language: identity.language,
    personality_preset: identity.personality_preset,
    avatar_attachment_id: identity.avatar_attachment_id,
    header_attachment_id: identity.header_attachment_id,
  };
}

/**
 * Only what differs from the stored profile, an emptied text as `null`: somebody else may have changed the rest
 * meanwhile, and the server asks about the texts that are sent. `unanswered` are the fields of a try without an
 * answer: what is stored there is not known, so they go along even when they look unchanged.
 */
export function changedFields(
  identity: PlantIdentity,
  values: ProfileForm,
  unanswered: ReadonlySet<string> = new Set(),
): Partial<PlantIdentityFields> {
  const changes: Record<string, unknown> = {};
  for (const [name, value] of Object.entries(values)) {
    const wanted = value === '' ? null : value;
    const stored = identity[name as keyof ProfileForm];
    const before = name === 'links' ? toForm(identity).links : stored;
    if (unanswered.has(name) || JSON.stringify(wanted) !== JSON.stringify(before))
      changes[name] = wanted;
  }
  return changes as Partial<PlantIdentityFields>;
}

interface ProfileEditDialogProps {
  identity: PlantIdentity;
  /** i18n key of what was not done because of the texts. */
  becauseKey: string | null;
  onClose: () => void;
  onSaved: (identity: PlantIdentity) => void;
  /** Somebody else deleted it. */
  onOutdated: () => void;
  /** Closed after a change nobody answered: what is stored is not known here. */
  onLeftUncertain: () => void;
}

/** What stands on the profile: pictures, texts, facts, links. Mounted while open. */
export default function ProfileEditDialog({
  identity,
  becauseKey,
  onClose,
  onSaved,
  onOutdated,
  onLeftUncertain,
}: ProfileEditDialogProps) {
  const { t } = useTranslation();
  const theme = useTheme();
  const fullScreen = useMediaQuery(theme.breakpoints.down('sm'));
  const titleId = useId();
  const { askingAboutTexts, dialog } = useTextHints();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  /** Fields of tries nobody answered. They stay after a refusal: that says nothing about the try before. */
  const [unanswered, setUnanswered] = useState<ReadonlySet<string>>(new Set());
  const leave = unanswered.size > 0 ? onLeftUncertain : onClose;
  const [photos, setPhotos] = useState<string[] | null>(null);
  const [photosFailed, setPhotosFailed] = useState(false);

  const {
    control,
    handleSubmit,
    setValue,
    formState: { isDirty },
  } = useDialogForm<ProfileForm>({
    resolver: zodResolver(profileSchema(t('pages.plantIdentity.edit.linkInvalid'))),
    defaultValues: toForm(identity),
  });
  const links = useFieldArray({ control, name: 'links' });
  const disclosure = useWatch({ control, name: 'location_disclosure' });
  const name = useWatch({ control, name: 'display_name' });
  const tone = useWatch({ control, name: 'personality_preset' });

  useEffect(() => {
    let current = true;
    listPlantPhotos(identity.plant_instance_key)
      .then((gallery) => current && setPhotos(gallery.photos.map((photo) => photo.attachment_id)))
      .catch((err: unknown) => {
        captureHandledError(err, { source: 'ProfileEditDialog.photos' });
        if (current) setPhotosFailed(true);
      });
    return () => {
      current = false;
    };
  }, [identity.plant_instance_key]);

  const save = async (values: ProfileForm) => {
    const changes = changedFields(identity, values, unanswered);
    if (Object.keys(changes).length === 0) {
      leave();
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const saved = await askingAboutTexts((confirmed) =>
        updatePlantIdentity(identity.plant_instance_key, changes, confirmed),
      );
      if (saved !== null) onSaved(saved);
      else setSaving(false);
    } catch (err) {
      if (isProfileOutdated(err)) {
        onOutdated();
        return;
      }
      const isUnknown = isOutcomeUnknown(err);
      if (isUnknown) setUnanswered(new Set([...unanswered, ...Object.keys(changes)]));
      setError(isUnknown ? 'pages.plantIdentity.edit.maybeSaved' : profileErrorKey(err));
      setSaving(false);
    }
  };

  const languages = [...new Set([...SUPPORTED_LOCALES, identity.language])].map((value) => ({
    value,
    label: formatLanguageName(value),
  }));
  const hasPhotos =
    (photos ?? []).length > 0 ||
    identity.avatar_attachment_id !== null ||
    identity.header_attachment_id !== null;

  const section = (key: string) => (
    <Typography component="h3" variant="subtitle1" sx={{ fontWeight: 600, mt: 3, mb: 1.5 }}>
      {t(`pages.plantIdentity.edit.${key}`)}
    </Typography>
  );

  return (
    <>
      <FormDialog
        control={control}
        open
        onClose={saving ? undefined : leave}
        fullScreen={fullScreen}
        maxWidth="sm"
        fullWidth
        aria-labelledby={titleId}
        data-testid="identity-edit-dialog"
      >
        <DialogTitle id={titleId}>{t('pages.plantIdentity.edit.title')}</DialogTitle>
        <DialogContent>
          <UnsavedChangesGuard dirty={isDirty} />
          <form onSubmit={handleSubmit(save)} noValidate>
            {becauseKey && (
              <Alert severity="info" data-testid="identity-edit-because">
                {t(becauseKey)}
              </Alert>
            )}
            {section('pictures')}
            {photosFailed && (
              <Alert severity="warning" sx={{ mb: 2 }}>
                {t('pages.plantIdentity.edit.photosFailed')}
              </Alert>
            )}
            {photos !== null && !hasPhotos && (
              <Typography variant="body2" color="text.secondary">
                {t('pages.plantIdentity.edit.noPhotos')}
              </Typography>
            )}
            {photos !== null &&
              hasPhotos &&
              (['avatar', 'header'] as const).map((place) => (
                <Controller
                  key={place}
                  name={`${place}_attachment_id`}
                  control={control}
                  render={({ field }) => (
                    <PhotoChoice
                      label={t(`pages.plantIdentity.edit.${place}`)}
                      help={t(`pages.plantIdentity.edit.${place}Help`)}
                      photos={photos}
                      value={field.value}
                      onChange={field.onChange}
                      data-testid={`identity-edit-${place}`}
                    />
                  )}
                />
              ))}

            {section('texts')}
            <FormTextField
              name="display_name"
              control={control}
              label={t('pages.plantIdentity.fields.display_name')}
              required
            />
            <ToneChoice
              name={name.trim() || identity.display_name}
              value={tone}
              onChange={(next) => setValue('personality_preset', next, { shouldDirty: true })}
            />
            <FormTextField
              name="bio"
              control={control}
              label={t('pages.plantIdentity.fields.bio')}
              helperText={t('pages.plantIdentity.edit.bioHelp')}
              multiline
              minRows={3}
              maxRows={8}
            />
            <FormTextField
              name="ambience_text"
              control={control}
              label={t('pages.plantIdentity.fields.ambience_text')}
              helperText={t('pages.plantIdentity.edit.ambienceHelp')}
            />
            <FormTextField
              name="origin_text"
              control={control}
              label={t('pages.plantIdentity.fields.origin_text')}
              helperText={t('pages.plantIdentity.edit.originHelp')}
            />
            <FormSelectField
              name="language"
              control={control}
              label={t('pages.plantIdentity.edit.language')}
              helperText={t('pages.plantIdentity.edit.languageHelp')}
              options={languages}
            />

            {section('facts')}
            <FormRow>
              <FormDateField
                name="since_date"
                control={control}
                label={t('pages.plantIdentity.edit.since')}
              />
              <FormSelectField
                name="since_precision"
                control={control}
                label={t('pages.plantIdentity.edit.precision')}
                options={SINCE_PRECISIONS.map((value) => ({
                  value,
                  label: t(`enums.sincePrecision.${value}`),
                }))}
              />
            </FormRow>
            <FormSwitchField
              name="age_display"
              control={control}
              label={t('pages.plantIdentity.edit.ageDisplay')}
            />
            <FormSwitchField
              name="show_cultivar"
              control={control}
              label={t('pages.plantIdentity.edit.showCultivar')}
            />
            <FormSwitchField
              name="show_lifespan"
              control={control}
              label={t('pages.plantIdentity.edit.showLifespan')}
            />
            <FormSelectField
              name="location_disclosure"
              control={control}
              label={t('pages.plantIdentity.edit.place')}
              helperText={t('pages.plantIdentity.edit.placeHelp')}
              options={LOCATION_DISCLOSURES.map((value) => ({
                value,
                label: t(`enums.locationDisclosure.${value}`),
              }))}
            />
            {disclosure !== 'none' && (
              <FormTextField
                name="location_label"
                control={control}
                label={t('pages.plantIdentity.edit.placeLabel')}
                helperText={t('pages.plantIdentity.edit.placeLabelHelp')}
              />
            )}

            {section('links')}
            <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
              {t('pages.plantIdentity.edit.linksHelp')}
            </Typography>
            {links.fields.map((link, index) => (
              <Box key={link.id} sx={{ display: 'flex', alignItems: 'flex-start', gap: 1 }}>
                <Box sx={{ flex: 1, minWidth: 0 }}>
                  <FormRow>
                    <FormTextField
                      name={`links.${index}.label`}
                      control={control}
                      label={t('pages.plantIdentity.edit.linkLabel')}
                      required
                    />
                    <FormTextField
                      name={`links.${index}.url`}
                      control={control}
                      label={t('pages.plantIdentity.edit.linkUrl')}
                      placeholder="https://"
                      required
                    />
                  </FormRow>
                </Box>
                <Tooltip title={t('pages.plantIdentity.edit.linkRemove', { number: index + 1 })}>
                  <IconButton
                    onClick={() => links.remove(index)}
                    aria-label={t('pages.plantIdentity.edit.linkRemove', { number: index + 1 })}
                    sx={{ width: 48, height: 48 }}
                  >
                    <DeleteIcon />
                  </IconButton>
                </Tooltip>
              </Box>
            ))}
            {links.fields.length < MAX_LINKS && (
              <Button
                startIcon={<AddIcon />}
                onClick={() => links.append({ label: '', url: '' })}
                sx={{ minHeight: 44 }}
                data-testid="identity-link-add"
              >
                {t('pages.plantIdentity.edit.linkAdd')}
              </Button>
            )}

            {error && (
              <Alert severity="error" sx={{ mt: 2 }} data-testid="identity-edit-error">
                {t(error)}
              </Alert>
            )}
            <FormActions onCancel={leave} loading={saving} requiresConnectivity />
          </form>
        </DialogContent>
      </FormDialog>
      {dialog}
    </>
  );
}
