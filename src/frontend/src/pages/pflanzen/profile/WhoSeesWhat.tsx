import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Typography from '@mui/material/Typography';

/** PS-UX-003 — the two sentences everybody can rely on, whatever level is chosen. */
export default function WhoSeesWhat({ since }: { since: string | null }) {
  const { t } = useTranslation();
  const year = since?.slice(0, 4) ?? new Date().getFullYear();
  return (
    <Box data-testid="identity-who-sees-what">
      <Typography variant="body2">{t('pages.plantIdentity.whoSees.seen', { year })}</Typography>
      <Typography variant="body2" sx={{ mt: 0.5 }}>
        {t('pages.plantIdentity.whoSees.never')}
      </Typography>
    </Box>
  );
}
