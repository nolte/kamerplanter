import axios from 'axios';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Collapse from '@mui/material/Collapse';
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
 * REQ-055 PS-UX-014 — "Gib Mona ein Profil", after the first photo or watering, until the person says
 * "not now" or the plant has a profile.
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
        // A hint nobody asked for: without an answer there is none. Being offline is no fault to report.
        const wasAnswered = !axios.isAxiosError(error) || error.response !== undefined;
        if (!request.signal.aborted && wasAnswered)
          captureHandledError(error, { source: 'ProfileNudge' });
      });
    return () => request.abort();
  }, [plantInstanceKey, occasion]);

  const dismiss = async () => {
    setDue(false);
    try {
      await dismissPlantIdentityNudge(plantInstanceKey);
    } catch (error) {
      setDue(true);
      handleError(error);
    }
  };

  // The region is there before the hint: only then is the hint read out. It opens instead of jumping in.
  return (
    <Box role="status">
      {due && (
        <Collapse in appear>
          <Paper
            variant="outlined"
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
        </Collapse>
      )}
    </Box>
  );
}
