import { lazy, Suspense, useCallback, useEffect, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import { isAxiosError } from 'axios';
import Alert from '@mui/material/Alert';
import Avatar from '@mui/material/Avatar';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import CircularProgress from '@mui/material/CircularProgress';
import Container from '@mui/material/Container';
import Link from '@mui/material/Link';
import Typography from '@mui/material/Typography';
import FlagOutlinedIcon from '@mui/icons-material/FlagOutlined';
import OpenInNewIcon from '@mui/icons-material/OpenInNew';
import { visuallyHidden } from '@mui/utils';
import { getPublicPlant } from '@/api/endpoints/publicPlants';
import type { PublicPlant, PublicPlantProfile } from '@/api/types';
import { formatDate, formatDateWith } from '@/utils/formatting';
import { usePublicPageHead } from './usePublicPageHead';

const ProfileReportDialog = lazy(() => import('./ProfileReportDialog'));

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

/** `2024`, `2024-03` or `2024-03-14`, as exact as the garden chose. */
function partialDate(value: string): string {
  if (value.length === 4) return value;
  return value.length === 7
    ? formatDateWith(`${value}-01`, { month: 'long', year: 'numeric' })
    : formatDate(value);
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
    plant?.allow_indexing ?? false,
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
      {profile.header_url && (
        <Box
          component="img"
          src={profile.header_url}
          alt=""
          sx={{ display: 'block', width: '100%', aspectRatio: '16 / 9', objectFit: 'cover' }}
          data-testid="public-profile-header"
        />
      )}
      <Box sx={{ px: { xs: 2, sm: 3 } }}>
        {profile.avatar_url && (
          <Avatar
            src={profile.avatar_url}
            alt={t('pages.publicProfile.avatarAlt', { name: profile.display_name })}
            sx={{
              width: 112,
              height: 112,
              mt: profile.header_url ? -7 : 3,
              border: 4,
              borderColor: 'background.default',
            }}
            data-testid="public-avatar"
          >
            {/* Shown when the picture does not load; the name itself is the heading below. */}
            {[...profile.display_name.trim()][0]?.toUpperCase()}
          </Avatar>
        )}
        <Typography
          variant="h4"
          component="h1"
          lang={language}
          sx={{ mt: 2, overflowWrap: 'anywhere' }}
        >
          {profile.display_name}
        </Typography>
        {profile.common_name && (
          <Typography
            variant="subtitle1"
            lang={language}
            color="text.secondary"
            sx={{ overflowWrap: 'anywhere' }}
          >
            {profile.common_name}
          </Typography>
        )}
        {profile.bio && (
          <Typography
            lang={language}
            sx={{ mt: 2, whiteSpace: 'pre-line', overflowWrap: 'anywhere' }}
          >
            {profile.bio}
          </Typography>
        )}
        <Facts profile={profile} language={language} />
        {profile.links.length > 0 && (
          <Box component="section" aria-labelledby="public-links" sx={{ mt: 3 }}>
            <Typography id="public-links" variant="h6" component="h2">
              {t('pages.publicProfile.links')}
            </Typography>
            <Box component="ul" sx={{ listStyle: 'none', m: 0, p: 0 }}>
              {profile.links.map((link) => (
                <li key={`${link.url} ${link.label}`}>
                  <Link
                    href={link.url}
                    target="_blank"
                    rel="noopener noreferrer nofollow ugc"
                    sx={{
                      display: 'inline-flex',
                      alignItems: 'center',
                      gap: 0.5,
                      minHeight: 48,
                      overflowWrap: 'anywhere',
                    }}
                  >
                    <span lang={language}>{link.label}</span>
                    <OpenInNewIcon fontSize="inherit" aria-hidden />
                    <Box component="span" sx={visuallyHidden}>
                      {t('pages.publicProfile.linkHint')}
                    </Box>
                  </Link>
                </li>
              ))}
            </Box>
          </Box>
        )}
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
      </Box>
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

function Facts({ profile, language }: { profile: PublicPlantProfile; language: string }) {
  const { t } = useTranslation();
  const { lifespan } = profile;
  let lived: string | null = null;
  if (lifespan) {
    const until = partialDate(lifespan.until);
    lived = lifespan.since
      ? t('pages.publicProfile.lifespanRange', { since: partialDate(lifespan.since), until })
      : t('pages.publicProfile.lifespanUntil', { until });
  }
  const own = (text: string | null): ReactNode => text && <span lang={language}>{text}</span>;
  const facts: [string, ReactNode][] = [
    ['species', profile.scientific_name && <i lang="la">{profile.scientific_name}</i>],
    ['cultivar', own(profile.cultivar)],
    ['since', !lived && profile.since && partialDate(profile.since)],
    ['lifespan', lived],
    ['ambience', own(profile.ambience_text)],
    ['origin', own(profile.origin_text)],
    ['location', own(profile.location_label)],
  ];
  const known = facts.filter(([, value]) => Boolean(value));
  if (known.length === 0) return null;
  return (
    <Box component="section" aria-labelledby="public-facts" sx={{ mt: 3 }}>
      <Typography id="public-facts" variant="h6" component="h2">
        {t('pages.publicProfile.about')}
      </Typography>
      <Box component="dl" sx={{ m: 0 }}>
        {known.map(([name, value]) => (
          <Box key={name} sx={{ py: 1 }}>
            <Typography component="dt" variant="body2" color="text.secondary">
              {t(`pages.publicProfile.${name}`)}
            </Typography>
            <Typography component="dd" sx={{ m: 0, overflowWrap: 'anywhere' }}>
              {value}
            </Typography>
          </Box>
        ))}
      </Box>
    </Box>
  );
}
