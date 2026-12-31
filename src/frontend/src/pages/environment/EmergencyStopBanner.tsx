import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Alert from '@mui/material/Alert';
import AlertTitle from '@mui/material/AlertTitle';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import LockOpenIcon from '@mui/icons-material/LockOpen';
import ConfirmDialog from '@/components/common/ConfirmDialog';
import RequiresConnectivity from '@/components/common/RequiresConnectivity';
import { useNotification } from '@/hooks/useNotification';
import { useOnlineStatus } from '@/hooks/useOnlineStatus';
import { useTenantPermissions } from '@/hooks/useTenantPermissions';
import * as api from '@/api/endpoints/environment';
import { parseApiError } from '@/api/errors';
import type { EmergencyStopStatus, LockedDevice } from '@/api/types';
import { formatDateTime } from '@/utils/formatting';

const KEY = 'pages.environmentControl.emergencyLock';

/** What the person reads next to a locked device: done, still to switch by hand, or only held. */
function deviceKey(device: LockedDevice): string {
  if (device.demand === 'hold') return `${KEY}.deviceHold`;
  if (device.demand === 'off') return device.fulfilled ? `${KEY}.deviceOff` : `${KEY}.deviceOffOpen`;
  return device.fulfilled ? `${KEY}.deviceOn` : `${KEY}.deviceOnOpen`;
}

interface EmergencyStopBannerProps {
  status: EmergencyStopStatus;
  /** After a release, also a failed one: what is shown may be outdated. */
  onChanged: () => void;
}

/** The active emergency stop (REQ-018 §1, #3471): scenario, time, locked devices and the release. */
export default function EmergencyStopBanner({ status, onChanged }: EmergencyStopBannerProps) {
  const { t } = useTranslation();
  const notification = useNotification();
  const online = useOnlineStatus();
  const { canEdit } = useTenantPermissions();
  // The stops the person saw when asking for the release: one triggered meanwhile stays active.
  const [lifting, setLifting] = useState<string[] | null>(null);
  const [busy, setBusy] = useState(false);

  // Triggering twice adds a second stop; a person wants to know since when, not how often.
  const scenarios = useMemo(() => {
    const first = new Map<string, string>();
    for (const stop of status.stops) {
      if (!first.has(stop.scenario)) first.set(stop.scenario, stop.triggered_at);
    }
    return [...first];
  }, [status.stops]);

  const handleLift = async () => {
    if (!lifting) return;
    setBusy(true);
    try {
      const result = await api.liftEmergencyStop(lifting);
      if (result.active) notification.warning(t(`${KEY}.stillActive`));
      else notification.success(t(`${KEY}.lifted`));
    } catch (error) {
      notification.error(parseApiError(error, t));
    } finally {
      setBusy(false);
      setLifting(null);
      onChanged();
    }
  };

  return (
    <>
      <Alert severity="error" variant="outlined" sx={{ mb: 2 }} data-testid="emergency-stop-banner">
        <AlertTitle>{t(`${KEY}.title`)}</AlertTitle>
        <Box component="ul" sx={{ m: 0, pl: 2.5 }}>
          {scenarios.map(([scenario, since]) => (
            <li key={scenario} data-testid={`emergency-stop-scenario-${scenario}`}>
              {t(`${KEY}.since`, {
                scenario: t(`enums.emergencyStopScenario.${scenario}`),
                time: formatDateTime(since),
              })}
            </li>
          ))}
        </Box>
        <Box component="p" sx={{ m: 0, mt: 1 }}>
          {t(status.devices.length > 0 ? `${KEY}.devices` : `${KEY}.noDevices`)}
        </Box>
        <Box component="ul" sx={{ m: 0, mt: 0.5, pl: 2.5, overflowWrap: 'anywhere' }}>
          {status.devices.map((device) => {
            const labelKey = deviceKey(device);
            return (
              <li key={device.actuator_key} data-testid={`emergency-locked-${device.actuator_key}`}>
                {t(labelKey, { name: device.name })}
              </li>
            );
          })}
        </Box>
        {canEdit ? (
          <Box sx={{ mt: 1.5 }}>
            <RequiresConnectivity offline={!online} showReason>
              <Button
                variant="contained"
                startIcon={<LockOpenIcon />}
                onClick={() => setLifting(status.stops.map((stop) => stop.key))}
                sx={{ minHeight: 48 }}
                data-testid="emergency-stop-lift-button"
              >
                {t(`${KEY}.lift`)}
              </Button>
            </RequiresConnectivity>
          </Box>
        ) : (
          <Box component="p" sx={{ m: 0, mt: 1 }} data-testid="emergency-stop-lift-hint">
            {t(`${KEY}.liftNeedsGrower`)}
          </Box>
        )}
      </Alert>
      <ConfirmDialog
        open={lifting !== null}
        title={t(`${KEY}.liftTitle`)}
        message={t(`${KEY}.liftConfirm`)}
        confirmLabel={t(`${KEY}.lift`)}
        destructive
        requiresConnectivity
        loading={busy}
        onConfirm={() => void handleLift()}
        onCancel={() => setLifting(null)}
      />
    </>
  );
}
