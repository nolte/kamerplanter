import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Paper from '@mui/material/Paper';
import Typography from '@mui/material/Typography';
import { dismissPlantIdentityNudge, isPlantIdentityNudgeDue } from '@/api/endpoints/plantIdentity';
import { useApiError } from '@/hooks/useApiError';
import { captureHandledError } from '@/observability/errorTracking';
import PlantCoverPreview from '../photos/PlantCoverPreview';

interface ProfileNudgeProps {
  plantInstanceKey: string;
  name: string;
  /** Anything that changes when the plant was watered or photographed: asks again. */
  occasion: string;
  onOpen: () => void;
}

/**
 * REQ-055 PS-UX-014 — "Gib Mona ein Profil", once for each person and plant, after the first photo or watering.
 *
 * Whether it is due is the server's answer, so that "not now" holds on every device.
 */
export default function ProfileNudge({
  plantInstanceKey,
  name,
  occasion,
  onOpen,
}: ProfileNudgeProps) {
  const { t } = useTranslation();
  const { handleError } = useApiError();
  const [due, setDue] = useState(false);

  useEffect(() => {
    const request = new AbortController();
    isPlantIdentityNudgeDue(plantInstanceKey, request.signal)
      .then((answer) => !request.signal.aborted && setDue(answer))
      .catch((error: unknown) => {
        // A hint nobody asked for: without an answer there is none.
        if (!request.signal.aborted) captureHandledError(error, { source: 'ProfileNudge' });
      });
    return () => request.abort();
  }, [plantInstanceKey, occasion]);

  if (!due) return null;

  const dismiss = async () => {
    setDue(false);
    try {
      await dismissPlantIdentityNudge(plantInstanceKey);
    } catch (error) {
      setDue(true);
      handleError(error);
    }
  };

  return (
    <Paper
      variant="outlined"
      role="status"
      sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 2, p: 2, mb: 3 }}
      data-testid="identity-nudge"
    >
      <PlantCoverPreview key={occasion} plantInstanceKey={plantInstanceKey} size={56} />
      <Typography sx={{ flex: '1 1 200px', overflowWrap: 'anywhere' }}>
        {t('pages.plantIdentity.nudge.text', { name })}
      </Typography>
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>
        <Button
          variant="contained"
          onClick={onOpen}
          sx={{ minHeight: 44 }}
          data-testid="identity-nudge-open"
        >
          {t('pages.plantIdentity.nudge.open')}
        </Button>
        <Button
          onClick={() => void dismiss()}
          sx={{ minHeight: 44 }}
          data-testid="identity-nudge-dismiss"
        >
          {t('pages.plantIdentity.nudge.dismiss')}
        </Button>
      </Box>
    </Paper>
  );
}
