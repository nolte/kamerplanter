import { useTranslation } from 'react-i18next';
import { Link as RouterLink } from 'react-router-dom';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import type { PhotoOnProfile } from './usePhotoOnProfile';
import ServerButton from './ServerButton';

const TEXTS = 'pages.plantIdentity.photo';

/** Whether the photo just added is on the profile of the plant, and what can be done about it. */
export default function ProfilePhotoNotice({ state }: { state: PhotoOnProfile }) {
  const { t } = useTranslation();
  const { place, problemKey, isSaving, choose, retry, dismiss, dialog } = state;
  const change = place === 'shown' ? 'internal' : place === 'hidden' ? 'public' : null;
  return (
    <>
      <Box role="status">
        {place !== null && (
          <Alert
            severity={place === 'shown' ? 'success' : 'info'}
            onClose={dismiss}
            slotProps={{ closeButton: { 'aria-label': t('common.close'), sx: { p: 1.5 } } }}
            sx={{ mb: 2 }}
            data-testid="photo-on-profile"
            data-place={place}
          >
            {t(`${TEXTS}.${place}`)}
            {problemKey && (
              <Box sx={{ mt: 1, fontWeight: 600 }} data-testid="photo-on-profile-problem">
                {t(problemKey)}
              </Box>
            )}
            <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, mt: 1 }}>
              {change && (
                <ServerButton
                  color="inherit"
                  variant="outlined"
                  onClick={() => void choose(change)}
                  loading={isSaving}
                  sx={{ minHeight: 48 }}
                  data-testid="photo-on-profile-change"
                >
                  {t(`${TEXTS}.${change === 'public' ? 'show' : 'takeOff'}`)}
                </ServerButton>
              )}
              {place === 'unchecked' && (
                <ServerButton
                  color="inherit"
                  variant="outlined"
                  onClick={() => void retry()}
                  loading={isSaving}
                  sx={{ minHeight: 48 }}
                  data-testid="photo-on-profile-retry"
                >
                  {t('common.retry')}
                </ServerButton>
              )}
              {place !== 'gone' && (
                <Button
                  component={RouterLink}
                  to={{
                    hash: place === 'resting' || place === 'unknown' ? 'timeline' : 'identity',
                  }}
                  color="inherit"
                  sx={{ minHeight: 48 }}
                  data-testid="photo-on-profile-more"
                >
                  {t(
                    `${TEXTS}.${place === 'resting' || place === 'unknown' ? 'toTimeline' : 'toProfile'}`,
                  )}
                </Button>
              )}
            </Box>
          </Alert>
        )}
      </Box>
      {dialog}
    </>
  );
}
