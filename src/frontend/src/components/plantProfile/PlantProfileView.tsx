import { useId, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import Avatar from '@mui/material/Avatar';
import Box from '@mui/material/Box';
import Link from '@mui/material/Link';
import Typography from '@mui/material/Typography';
import OpenInNewIcon from '@mui/icons-material/OpenInNew';
import { visuallyHidden } from '@mui/utils';
import type { PublicPlantProfile } from '@/api/types';
import { formatDate, formatDateWith } from '@/utils/formatting';

interface PlantProfileViewProps {
  profile: PublicPlantProfile;
  /** The language the garden wrote in. */
  language: string;
  titleImage?: ReactNode;
  /** The address of a picture everybody can load, or an element for one that needs the sign-in. */
  photo?: ReactNode;
  /** Inside a page that has a heading of its own. */
  embedded?: boolean;
  /** Below the links. */
  children?: ReactNode;
}

/** `2024`, `2024-03` or `2024-03-14`, as exact as the garden chose. */
function partialDate(value: string): string {
  if (value.length === 4) return value;
  return value.length === 7
    ? formatDateWith(`${value}-01`, { month: 'long', year: 'numeric' })
    : formatDate(value);
}

/** A plant profile as everybody sees it: the public page (F-42) and its preview in the garden (F-43). */
export default function PlantProfileView({
  profile,
  language,
  titleImage,
  photo,
  embedded = false,
  children,
}: PlantProfileViewProps) {
  const { t } = useTranslation();
  const linksId = useId();
  const heading = embedded ? 'h3' : 'h1';
  const subheading = embedded ? 'h4' : 'h2';
  return (
    <>
      {titleImage}
      <Box sx={{ px: { xs: 2, sm: 3 } }}>
        {photo && (
          <Avatar
            {...(typeof photo === 'string' ? { src: photo } : {})}
            alt={t('pages.publicProfile.avatarAlt', { name: profile.display_name })}
            sx={{
              width: 112,
              height: 112,
              mt: titleImage ? -7 : 3,
              border: 4,
              borderColor: 'background.default',
            }}
            data-testid="public-avatar"
          >
            {/* The letter is shown when the picture does not load; the name itself is the heading below. */}
            {typeof photo === 'string' ? [...profile.display_name.trim()][0]?.toUpperCase() : photo}
          </Avatar>
        )}
        <Typography
          variant="h4"
          component={heading}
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
        <Facts profile={profile} language={language} heading={subheading} />
        {profile.links.length > 0 && (
          <Box component="section" aria-labelledby={linksId} sx={{ mt: 3 }}>
            <Typography id={linksId} variant="h6" component={subheading}>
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
        {children}
      </Box>
    </>
  );
}

function Facts({
  profile,
  language,
  heading,
}: {
  profile: PublicPlantProfile;
  language: string;
  heading: 'h2' | 'h4';
}) {
  const { t } = useTranslation();
  const id = useId();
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
    <Box component="section" aria-labelledby={id} sx={{ mt: 3 }}>
      <Typography id={id} variant="h6" component={heading}>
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
