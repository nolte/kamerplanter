import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Typography from '@mui/material/Typography';
import Button from '@mui/material/Button';
import IconButton from '@mui/material/IconButton';
import AutoFixHighIcon from '@mui/icons-material/AutoFixHigh';
import EditIcon from '@mui/icons-material/Edit';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import ErrorDisplay from '@/components/common/ErrorDisplay';
import { errorKey, isApiError } from '@/api/errors';
import { captureHandledError } from '@/observability/errorTracking';
import EmptyState from '@/components/common/EmptyState';
import ProfileCards from './ProfileCards';
import ProfileEditDialog from './ProfileEditDialog';
import { useNotification } from '@/hooks/useNotification';
import { useApiError } from '@/hooks/useApiError';
import * as phasesApi from '@/api/endpoints/phases';
import type { RequirementProfile, NutrientProfile } from '@/api/types';

interface Props {
  /** Key of a growth phase of the catalogue. A plant's phase key may be a phase-sequence entry: use `PlantPhaseTargets`. */
  phaseKey: string;
  phaseName: string;
  readOnly?: boolean;
}

export default function ProfilesSection({ phaseKey, phaseName, readOnly }: Props) {
  const { t } = useTranslation();
  const notification = useNotification();
  const { handleError } = useApiError();
  const [reqProfile, setReqProfile] = useState<RequirementProfile | null>(null);
  const [nutProfile, setNutProfile] = useState<NutrientProfile | null>(null);
  const [loading, setLoading] = useState(true);
  // A failed read is shown with a retry; only a 404 means "no profile yet" and offers to
  // generate the defaults (#3037) — generating over a failed read would overwrite.
  const [loadError, setLoadError] = useState<string | null>(null);
  const [editOpen, setEditOpen] = useState(false);

  const load = async () => {
    setLoading(true);
    setLoadError(null);
    const absent = (err: unknown) => isApiError(err) && err.statusCode === 404;
    try {
      const req = await phasesApi.getRequirementProfile(phaseKey);
      setReqProfile(req);
    } catch (err) {
      setReqProfile(null);
      if (!absent(err)) {
        captureHandledError(err, { source: 'ProfilesSection.requirement' });
        setLoadError(errorKey(err, 'errors.loadFailed'));
      }
    }
    try {
      const nut = await phasesApi.getNutrientProfile(phaseKey);
      setNutProfile(nut);
    } catch (err) {
      setNutProfile(null);
      if (!absent(err)) {
        captureHandledError(err, { source: 'ProfilesSection.nutrient' });
        setLoadError(errorKey(err, 'errors.loadFailed'));
      }
    }
    setLoading(false);
  };

  useEffect(() => { void load(); }, [phaseKey]); // eslint-disable-line react-hooks/exhaustive-deps, react-hooks/set-state-in-effect

  const generateDefaults = async () => {
    try {
      const result = await phasesApi.generateDefaultProfiles(phaseKey);
      setReqProfile(result.requirement);
      setNutProfile(result.nutrient);
      notification.success(t('pages.profiles.generateDefaults'));
    } catch (err) {
      handleError(err);
    }
  };

  const handleEditSaved = () => {
    setEditOpen(false);
    load();
  };

  if (loading) return <LoadingSkeleton variant="card" />;
  if (loadError) return <ErrorDisplay error={loadError} onRetry={() => void load()} />;

  const hasProfiles = !!(reqProfile || nutProfile);

  return (
    <Box sx={{ mt: 3 }}>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2 }}>
        <Typography variant="h6">
          {phaseName} — {t('entities.profile')}
        </Typography>
        <Box sx={{ display: 'flex', gap: 1 }}>
          {!readOnly && !hasProfiles && (
            <Button startIcon={<AutoFixHighIcon />} onClick={generateDefaults} variant="outlined" size="small">
              {t('pages.profiles.generateDefaults')}
            </Button>
          )}
          {!readOnly && hasProfiles && (
            <IconButton onClick={() => setEditOpen(true)} aria-label={t('common.edit')} data-testid="edit-profiles-btn">
              <EditIcon />
            </IconButton>
          )}
        </Box>
      </Box>

      {!hasProfiles ? (
        <EmptyState
          message={t(readOnly ? 'pages.profiles.noCatalogueValue' : 'pages.profiles.noProfiles')}
          actionLabel={!readOnly ? t('pages.profiles.generateDefaults') : undefined}
          onAction={!readOnly ? generateDefaults : undefined}
        />
      ) : (
        <ProfileCards reqProfile={reqProfile} nutProfile={nutProfile} readOnly={readOnly} />
      )}

      {!readOnly && (
        <ProfileEditDialog
          open={editOpen}
          onClose={() => setEditOpen(false)}
          onSaved={handleEditSaved}
          phaseKey={phaseKey}
          phaseName={phaseName}
          reqProfile={reqProfile}
          nutProfile={nutProfile}
        />
      )}
    </Box>
  );
}
