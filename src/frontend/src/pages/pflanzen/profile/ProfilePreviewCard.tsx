import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import Box from '@mui/material/Box';
import AuthImage from '@/components/common/AuthImage';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import PlantProfileView from '@/components/plantProfile/PlantProfileView';
import type { PublicPlantProfile } from '@/api/types';
import type { ProfilePreview } from './useProfilePreview';

interface ProfilePreviewCardProps {
  preview: ProfilePreview;
  language: string;
  /** Shown when nobody outside the garden would see anything. */
  instead: Pick<PublicPlantProfile, 'display_name'> & Partial<PublicPlantProfile>;
  /** What others see of the plant's history; only below what they see of the profile. */
  events?: ReactNode;
}

const NOTHING: Omit<PublicPlantProfile, 'display_name'> = {
  scientific_name: null,
  common_name: null,
  cultivar: null,
  bio: null,
  ambience_text: null,
  origin_text: null,
  since: null,
  location_label: null,
  links: [],
  avatar_url: null,
  header_url: null,
  lifespan: null,
};

/** The profile as the public page draws it, with the pictures loaded as the garden may. */
export default function ProfilePreviewCard({
  preview,
  language,
  instead,
  events,
}: ProfilePreviewCardProps) {
  const { t } = useTranslation();
  const { data, failed, retry } = preview;
  if (failed) {
    return (
      <Alert
        severity="error"
        action={
          <Button color="inherit" onClick={retry}>
            {t('common.retry')}
          </Button>
        }
        data-testid="identity-preview-failed"
      >
        {t('pages.plantIdentity.preview.failed')}
      </Alert>
    );
  }
  if (data === null) return <LoadingSkeleton variant="card" />;

  const profile = data.profile ?? { ...NOTHING, ...instead };
  return (
    <Card variant="outlined" sx={{ maxWidth: 480 }} data-testid="identity-preview">
      <PlantProfileView
        profile={profile}
        language={language}
        embedded
        titleImage={
          data.member_header_url && (
            <Box
              sx={{ aspectRatio: '16 / 9', overflow: 'hidden' }}
              data-testid="identity-preview-header"
            >
              <AuthImage uri={data.member_header_url} alt="" width="100%" height="100%" />
            </Box>
          )
        }
        photo={
          data.member_avatar_url && (
            <AuthImage
              uri={data.member_avatar_url}
              alt={t('pages.plantIdentity.preview.photoAlt', { name: profile.display_name })}
              width="100%"
              height="100%"
              data-testid="identity-preview-photo"
            />
          )
        }
      >
        <Box sx={{ pb: 2 }}>{data.profile !== null && events}</Box>
      </PlantProfileView>
    </Card>
  );
}
