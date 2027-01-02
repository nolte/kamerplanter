import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Typography from '@mui/material/Typography';

interface WhoSeesWhatProps {
  name: string;
  /**
   * Whether new photos and milestones appear at once when somebody records their own (PS-SOC-004a); `null` when that
   * could not be read.
   */
  showsOwnActions: boolean | null;
}

/** PS-UX-003 — what everybody can rely on, whatever level is chosen, and what appears without another question. */
export default function WhoSeesWhat({ name, showsOwnActions }: WhoSeesWhatProps) {
  const { t } = useTranslation();
  return (
    <Box data-testid="identity-who-sees-what">
      <Typography variant="body2">{t('pages.plantIdentity.whoSees.seen')}</Typography>
      {showsOwnActions !== false && (
        <Typography
          variant="body2"
          sx={{ mt: 0.5, fontWeight: 500, overflowWrap: 'anywhere' }}
          data-testid="identity-own-actions"
        >
          {t(`pages.plantIdentity.whoSees.${showsOwnActions ? 'own' : 'ownMaybe'}`, { name })}
        </Typography>
      )}
      <Typography variant="body2" sx={{ mt: 0.5 }}>
        {t('pages.plantIdentity.whoSees.never')}
      </Typography>
    </Box>
  );
}
