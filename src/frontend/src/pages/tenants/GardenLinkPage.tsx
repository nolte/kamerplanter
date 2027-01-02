import { useContext, useState, type ReactNode } from 'react';
import { Navigate, useLocation, useNavigate, useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import ConfirmDialog from '@/components/common/ConfirmDialog';
import ErrorDisplay from '@/components/common/ErrorDisplay';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import PageTitle from '@/components/layout/PageTitle';
import { isLightMode } from '@/config/mode';
import { KioskContext } from '@/kiosk/KioskProvider';
import { KIOSK_START_PATH } from '@/kiosk/kioskStartPath';
import { switchGarden } from '@/lib/switchGarden';
import NotFoundPage from '@/pages/NotFoundPage';
import { gardenLinkTarget } from '@/routes/gardenLinks';
import { useAppDispatch, useAppSelector } from '@/store/hooks';
import { loadMyTenants } from '@/store/slices/tenantSlice';

interface GardenNoticeProps {
  title: string;
  testId: string;
  children: ReactNode;
  actions: ReactNode;
}

function GardenNotice({ title, testId, children, actions }: GardenNoticeProps) {
  return (
    <Box sx={{ maxWidth: 560, overflowWrap: 'anywhere' }} data-testid={testId}>
      <PageTitle title={title} />
      <Stack spacing={2}>{children}</Stack>
      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2} sx={{ mt: 3 }}>
        {actions}
      </Stack>
    </Box>
  );
}

/**
 * `/t/:slug/*` — an address that names a garden (#3518): a printed plant label, a link of an MCP tool.
 *
 * The garden that is selected already passes straight on. Another garden of the person is switched to only after a
 * question, because the switch changes what every page shows. A garden the person does not belong to and one that does
 * not exist get the same answer: the page knows only the person's own gardens and asks the server about no other.
 */
export default function GardenLinkPage() {
  const { t } = useTranslation();
  const dispatch = useAppDispatch();
  const navigate = useNavigate();
  const location = useLocation();
  const { slug } = useParams();
  const { activeTenant, myTenants, loaded, error } = useAppSelector((s) => s.tenants);
  const isKiosk = useContext(KioskContext)?.isKiosk ?? false;
  const [switching, setSwitching] = useState(false);

  const target = gardenLinkTarget(location);
  const home = isKiosk ? KIOSK_START_PATH : '/dashboard';
  const goHome = () => navigate(home, { replace: true });

  if (target === null) return <NotFoundPage />;

  // While switching, the new garden is selected already, but the page is about to load anew on the target.
  if (isLightMode || (!switching && activeTenant?.slug === slug)) {
    return <Navigate to={target} replace />;
  }

  if (!activeTenant && !loaded) {
    return error ? (
      <ErrorDisplay error={error} onRetry={() => void dispatch(loadMyTenants())} />
    ) : (
      <LoadingSkeleton variant="card" />
    );
  }

  const homeButton = (
    <Button variant="outlined" onClick={goHome} sx={{ minHeight: 48 }} data-testid="garden-link-home">
      {t(isKiosk ? 'pages.kiosk.home' : 'pages.error.backHome')}
    </Button>
  );

  const garden = myTenants.find((tenant) => tenant.slug === slug);
  if (!garden) {
    return (
      <GardenNotice
        title={t('pages.tenants.gardenLink.unknownTitle')}
        testId="garden-link-unknown"
        actions={
          <>
            {activeTenant && (
              <Button
                variant="contained"
                onClick={() => navigate(target, { replace: true })}
                sx={{ minHeight: 48 }}
                data-testid="garden-link-open-here"
              >
                {t('pages.tenants.gardenLink.openInGarden', { name: activeTenant.name })}
              </Button>
            )}
            {homeButton}
          </>
        }
      >
        <Typography>{t('pages.tenants.gardenLink.unknownMessage')}</Typography>
        {/* The kiosk shell has no garden switcher to point at. */}
        {activeTenant && !isKiosk && <Typography>{t('pages.tenants.gardenLink.renamedHint')}</Typography>}
      </GardenNotice>
    );
  }

  if (isKiosk) {
    // The shell has no switcher to return with: the next person would log their work in the wrong garden.
    return (
      <GardenNotice
        title={t('pages.tenants.gardenLink.otherGardenTitle')}
        testId="garden-link-kiosk"
        actions={homeButton}
      >
        <Typography>{t('pages.tenants.gardenLink.kioskMessage', { name: garden.name })}</Typography>
      </GardenNotice>
    );
  }

  const handleSwitch = () => {
    setSwitching(true);
    void switchGarden(dispatch, garden.slug, target);
  };

  return (
    <Box data-testid="garden-link-page">
      <PageTitle title={t('pages.tenants.gardenLink.otherGardenTitle')} />
      <ConfirmDialog
        open
        title={t('pages.tenants.gardenLink.switchTitle', { name: garden.name })}
        message={t('pages.tenants.gardenLink.switchMessage', { name: garden.name })}
        confirmLabel={t('pages.tenants.gardenLink.switchConfirm')}
        onConfirm={handleSwitch}
        onCancel={goHome}
        loading={switching}
        requiresConnectivity
      />
    </Box>
  );
}
