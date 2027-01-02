import { lazy, Suspense, useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import { isAxiosError } from 'axios';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import CircularProgress from '@mui/material/CircularProgress';
import Container from '@mui/material/Container';
import Typography from '@mui/material/Typography';
import FlagOutlinedIcon from '@mui/icons-material/FlagOutlined';
import { visuallyHidden } from '@mui/utils';
import { getPublicPlant } from '@/api/endpoints/publicPlants';
import type { PublicPlant } from '@/api/types';
import PlantProfileView from '@/components/plantProfile/PlantProfileView';
import { usePublicPageHead } from './usePublicPageHead';

const ProfileReportDialog = lazy(() => import('./ProfileReportDialog'));
// A part that does not load must not take the profile with it.
const PublicEvents = lazy(() =>
  import('./PublicEvents').catch(() => ({ default: EventsNotLoaded })),
);
/** Most profiles have neither; then nothing is loaded for them. */
const PublicExtras = lazy(() => import('./PublicExtras').catch(() => ({ default: () => <></> })));

function EventsNotLoaded() {
  const { t } = useTranslation();
  return (
    <Alert severity="warning" sx={{ mt: 3 }} data-testid="public-events-failed">
      {t('pages.publicProfile.events.failedReload')}
    </Alert>
  );
}

type Shown =
  | { state: 'loading' }
  | { state: 'ready'; plant: PublicPlant }
  | { state: 'notFound' | 'busy' | 'failed' };

/** What the visitor is told. A refusal because of too many requests says nothing about the profile either. */
function reasonOf(error: unknown): 'notFound' | 'busy' | 'failed' {
  const status = isAxiosError(error) ? error.response?.status : undefined;
  if (status === 404) return 'notFound';
  return status === 429 ? 'busy' : 'failed';
}

/**
 * A plant profile for everybody (F-42, REQ-055 §23.6): no sign-in and no navigation of the app around it.
 *
 * Every reason not to show a profile looks the same here, because the server tells none.
 */
export default function PublicPlantPage() {
  const { t } = useTranslation();
  const { address = '' } = useParams();
  const navigate = useNavigate();
  const { search } = useLocation();
  const [shown, setShown] = useState<Shown>({ state: 'loading' });
  const [attempt, setAttempt] = useState(0);
  const plant = shown.state === 'ready' ? shown.plant : null;
  const nothing = shown.state === 'loading' || shown.state === 'ready' ? null : shown.state;
  const secret = address.split('~')[1];
  const current = plant ? `${plant.slug}${secret ? `~${secret}` : ''}` : address;

  useEffect(() => {
    const request = new AbortController();
    getPublicPlant(address, request.signal)
      .then((found) => setShown({ state: 'ready', plant: found }))
      .catch((error: unknown) => {
        if (!request.signal.aborted) setShown({ state: reasonOf(error) });
      });
    return () => request.abort();
  }, [address, attempt]);

  // The mark that led here from the preview page does not belong into an address people copy, nor does an old slug.
  useEffect(() => {
    if (search || current !== address) void navigate(`/p/${current}`, { replace: true });
  }, [address, current, navigate, search]);

  const retry = useCallback(() => {
    setShown({ state: 'loading' });
    setAttempt((n) => n + 1);
  }, []);

  usePublicPageHead(
    plant?.profile.display_name ?? t('pages.publicProfile.title'),
    shown.state === 'loading' ? null : (plant?.allow_indexing ?? false),
  );

  return (
    <Box
      component="main"
      sx={{ minHeight: '100vh', bgcolor: 'background.default' }}
      data-testid="public-plant-page"
    >
      {/* Always there: a screen reader reads out only what changes in a region it knows. */}
      <Box role="status">
        {shown.state === 'loading' && (
          <Box
            sx={{ display: 'flex', justifyContent: 'center', pt: 12 }}
            data-testid="public-loading"
          >
            <CircularProgress aria-hidden />
            <Box component="span" sx={visuallyHidden}>
              {t('pages.publicProfile.loading')}
            </Box>
          </Box>
        )}
        {nothing && <Nothing why={nothing} />}
      </Box>
      {nothing && nothing !== 'notFound' && (
        <Box sx={{ textAlign: 'center' }}>
          <Button
            variant="contained"
            onClick={retry}
            sx={{ minHeight: 48 }}
            data-testid="public-retry"
          >
            {t('common.retry')}
          </Button>
        </Box>
      )}
      {plant && <Profile plant={plant} address={current} />}
    </Box>
  );
}

function Nothing({ why }: { why: 'notFound' | 'busy' | 'failed' }) {
  const { t } = useTranslation();
  return (
    <Container
      maxWidth="sm"
      sx={{ pt: { xs: 8, sm: 12 }, pb: 3, textAlign: 'center' }}
      data-testid={why === 'notFound' ? 'public-not-found' : `public-${why}`}
    >
      <Typography variant="h5" component="h1" gutterBottom>
        {t(`pages.publicProfile.${why}.title`)}
      </Typography>
      <Typography>{t(`pages.publicProfile.${why}.message`)}</Typography>
      {why === 'notFound' && (
        <Typography color="text.secondary" sx={{ mt: 2 }}>
          {t('pages.publicProfile.notFound.hint')}
        </Typography>
      )}
    </Container>
  );
}

function Profile({ plant, address }: { plant: PublicPlant; address: string }) {
  const { t } = useTranslation();
  const { profile, language } = plant;
  const [reporting, setReporting] = useState(false);
  const [reported, setReported] = useState(false);

  return (
    <Container maxWidth="sm" disableGutters sx={{ pb: 6 }} data-testid="public-profile">
      <PlantProfileView
        profile={profile}
        language={language}
        titleImage={
          profile.header_url && (
            <Box
              component="img"
              src={profile.header_url}
              alt=""
              sx={{ display: 'block', width: '100%', aspectRatio: '16 / 9', objectFit: 'cover' }}
              data-testid="public-profile-header"
            />
          )
        }
        photo={profile.avatar_url}
      >
        {(plant.year_review || plant.before_after) && (
          <Suspense fallback={null}>
            <PublicExtras plant={plant} />
          </Suspense>
        )}
        <Suspense fallback={null}>
          <PublicEvents address={address} language={language} />
        </Suspense>
        {(plant.can_report || plant.shows_footer) && (
          <Box component="footer" sx={{ mt: 5, pt: 2, borderTop: 1, borderColor: 'divider' }}>
            {reported && (
              <Alert severity="success" sx={{ mb: 2 }} data-testid="public-report-sent">
                {t('pages.publicProfile.report.sent')}
              </Alert>
            )}
            {plant.can_report && (
              <Button
                color="inherit"
                startIcon={<FlagOutlinedIcon />}
                onClick={() => {
                  setReported(false);
                  setReporting(true);
                }}
                sx={{ minHeight: 48 }}
                data-testid="public-report"
              >
                {t('pages.publicProfile.report.action')}
              </Button>
            )}
            {plant.shows_footer && (
              <Typography
                variant="body2"
                color="text.secondary"
                sx={{ mt: 1 }}
                data-testid="public-footer"
              >
                {t('pages.publicProfile.madeWith')}
              </Typography>
            )}
          </Box>
        )}
      </PlantProfileView>
      {reporting && (
        <Suspense fallback={null}>
          <ProfileReportDialog
            address={address}
            onClose={() => setReporting(false)}
            onSent={() => {
              setReporting(false);
              setReported(true);
            }}
          />
        </Suspense>
      )}
    </Container>
  );
}
