import { useEffect, useId, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Avatar from '@mui/material/Avatar';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import Chip from '@mui/material/Chip';
import Link from '@mui/material/Link';
import Typography from '@mui/material/Typography';
import LocalFloristIcon from '@mui/icons-material/LocalFlorist';
import type { PlantIdentityStart } from '@/api/types';
import { formatDateWith } from '@/utils/formatting';
import WhoSeesWhat from './WhoSeesWhat';

interface ProfileEmptyStateProps {
  start: PlantIdentityStart;
  canCreate: boolean;
  /** The plant left the garden. */
  removed: boolean;
  /** The heading takes the focus: this replaced what the person was on. */
  movesFocus: boolean;
  onCreate: () => void;
}

/** PS-UX-002 — what a profile is, what it would look like, and what is already there for it. */
export default function ProfileEmptyState({
  start,
  canCreate,
  removed,
  movesFocus,
  onCreate,
}: ProfileEmptyStateProps) {
  const { t } = useTranslation();
  const explanationId = useId();
  const [explained, setExplained] = useState(false);
  const name = start.display_name;
  const headingRef = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (movesFocus) headingRef.current?.focus();
  }, [movesFocus]);

  const facts = [
    start.photo_count ? t('pages.plantIdentity.empty.photos', { count: start.photo_count }) : null,
    start.watering_count
      ? t('pages.plantIdentity.empty.waterings', { count: start.watering_count })
      : null,
    t('pages.plantIdentity.empty.since', {
      date: formatDateWith(start.since, { month: 'long', year: 'numeric' }),
    }),
  ].filter((fact) => fact !== null);

  return (
    <Box data-testid="identity-empty-state" sx={{ maxWidth: 640 }}>
      <Typography
        ref={headingRef}
        tabIndex={-1}
        component="h2"
        variant="h5"
        sx={{ overflowWrap: 'anywhere', outline: 'none' }}
      >
        {t('pages.plantIdentity.empty.title', { name })}
      </Typography>
      <Typography sx={{ mt: 1, overflowWrap: 'anywhere' }}>
        {t('pages.plantIdentity.empty.benefit', { name })}
      </Typography>

      <ExampleCard />

      <Typography variant="body2" color="text.secondary" data-testid="identity-stock">
        {t('pages.plantIdentity.empty.stock', { facts: facts.join(', ') })}
      </Typography>

      {canCreate ? (
        <Button
          variant="contained"
          onClick={onCreate}
          sx={{ mt: 2, minHeight: 48 }}
          data-testid="identity-create"
        >
          {t('pages.plantIdentity.empty.create')}
        </Button>
      ) : (
        <Typography sx={{ mt: 2 }} data-testid="identity-create-unavailable">
          {t(removed ? 'pages.plantIdentity.empty.removed' : 'pages.plantIdentity.empty.viewer', {
            name,
          })}
        </Typography>
      )}

      <Box sx={{ mt: 1 }}>
        <Link
          component="button"
          type="button"
          onClick={() => setExplained((open) => !open)}
          aria-expanded={explained}
          aria-controls={explanationId}
          sx={{ minHeight: 44 }}
          data-testid="identity-what-others-see"
        >
          {t('pages.plantIdentity.empty.whatOthersSee')}
        </Link>
        <Box id={explanationId}>{explained && <WhoSeesWhat name={name} showsOwnActions />}</Box>
      </Box>
    </Box>
  );
}

/** Nothing in it is from the garden, and it says so. */
function ExampleCard() {
  const { t } = useTranslation();
  return (
    <Card
      variant="outlined"
      sx={{ my: 3, p: 2, maxWidth: 360 }}
      data-testid="identity-example-card"
    >
      <Chip label={t('pages.plantIdentity.empty.example')} size="small" />
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 2, mt: 1.5 }}>
        <Avatar
          role="img"
          aria-label={t('pages.plantIdentity.empty.exampleImage')}
          sx={{ width: 72, height: 72, bgcolor: 'success.light', color: 'success.contrastText' }}
        >
          <LocalFloristIcon sx={{ fontSize: 40 }} />
        </Avatar>
        <Box>
          <Typography sx={{ fontWeight: 600 }}>
            {t('pages.plantIdentity.empty.exampleName')}
          </Typography>
          <Typography variant="body2" color="text.secondary">
            {t('pages.plantIdentity.empty.exampleSpecies')}
          </Typography>
          <Typography variant="body2" color="text.secondary">
            {t('pages.plantIdentity.empty.exampleSince')}
          </Typography>
        </Box>
      </Box>
      <Box component="ul" sx={{ pl: 2.5, mt: 1.5, mb: 0 }}>
        {['exampleEvent1', 'exampleEvent2'].map((event) => (
          <Typography key={event} component="li" variant="body2">
            {t(`pages.plantIdentity.empty.${event}`)}
          </Typography>
        ))}
      </Box>
    </Card>
  );
}
