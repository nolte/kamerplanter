import { useCallback, useMemo, useRef, useState } from 'react';
import type { ReactElement } from 'react';
import { useTranslation } from 'react-i18next';
import type { TFunction } from 'i18next';
import Alert from '@mui/material/Alert';
import AlertTitle from '@mui/material/AlertTitle';
import Box from '@mui/material/Box';
import Grid from '@mui/material/Grid';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Button from '@mui/material/Button';
import CircularProgress from '@mui/material/CircularProgress';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import Chip from '@mui/material/Chip';
import type { ChipProps } from '@mui/material/Chip';
import AddIcon from '@mui/icons-material/Add';
import PowerSettingsNewIcon from '@mui/icons-material/PowerSettingsNew';
import PowerOffIcon from '@mui/icons-material/PowerOff';
import LockIcon from '@mui/icons-material/Lock';
import WifiIcon from '@mui/icons-material/Wifi';
import WifiOffIcon from '@mui/icons-material/WifiOff';
import ReportProblemIcon from '@mui/icons-material/ReportProblem';
import PageTitle from '@/components/layout/PageTitle';
import PageHeaderActions from '@/components/layout/PageHeaderActions';
import EmptyState from '@/components/common/EmptyState';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import ConfirmDialog from '@/components/common/ConfirmDialog';
import { kamiEnvironment } from '@/assets/brand/illustrations';
import HelpTooltip from '@/components/common/HelpTooltip';
import { useNotification } from '@/hooks/useNotification';
import { useOnlineStatus } from '@/hooks/useOnlineStatus';
import RequiresConnectivity from '@/components/common/RequiresConnectivity';
import { useActuators } from '@/hooks/useActuators';
import * as api from '@/api/endpoints/environment';
import { isApiError } from '@/api/errors';
import type { Actuator, EmergencyStopResult, LockedDevice } from '@/api/types';
import ActuatorDialog from './ActuatorDialog';
import EmergencyStopBanner from './EmergencyStopBanner';

// UI-NFR-002 R-018: state is never conveyed by color alone — the online chip
// carries a distinct icon so colorblind users can tell states apart.
const onlineIcon: Record<'online' | 'offline', ReactElement> = {
  online: <WifiIcon />,
  offline: <WifiOffIcon />,
};

function stateColor(state: string | null): ChipProps['color'] {
  if (state === null || state === 'off') return 'default';
  if (state === 'fault') return 'error';
  return 'success';
}

/** Icon for the current-state chip. Only `fault` gets a distinct icon (safety-relevant,
 * matches the ReportProblemIcon used elsewhere for destructive/critical states) — `on`/`off`
 * are already distinguished by their translated label text, so an icon there would be noise. */
function stateIcon(state: string | null): ReactElement | undefined {
  return state === 'fault' ? <ReportProblemIcon /> : undefined;
}

/** Known `current_state` values get a translated, human-readable label (UI-NFR-007).
 * Unknown/future values (e.g. a dimmer percentage from a not-yet-wired protocol) fall
 * back to the raw value instead of crashing or showing an untranslated i18n key. */
function stateLabel(t: TFunction, state: string | null): string {
  if (state === null) return t('pages.environmentControl.stateValues.unknown');
  const key = `pages.environmentControl.stateValues.${state}`;
  const translated = t(key);
  return translated === key ? state : translated;
}

/** The state a person may rely on. During an emergency stop, a stored "off" nobody confirmed since is none: the
 * device may have been switched by hand (REQ-018 §1, #3471). */
function knownState(actuator: Actuator, locked: LockedDevice | undefined): string | null {
  const unconfirmed = locked && !locked.fulfilled && locked.demand === (actuator.current_state ?? 'off');
  return unconfirmed ? null : actuator.current_state;
}

/** Only Home Assistant tells whether a device is reachable. For MQTT (no broker client yet) and
 * manual actuators the stored `is_online` is no evidence, so it is not shown (#3463). */
function reportsReachability(actuator: Actuator): boolean {
  return actuator.protocol === 'home_assistant';
}

export default function EnvironmentControlPage() {
  const { t } = useTranslation();
  const notification = useNotification();
  const { actuators, loading, loaded, stopStatus, reload } = useActuators();
  // UI-NFR-012 R-020c/R-020e: an actuator command must reach Home Assistant/MQTT in real time; offline on/off is
  // locked. The emergency stop is not (REQ-018, see below).
  const online = useOnlineStatus();

  const [dialogOpen, setDialogOpen] = useState(false);
  const [emergencyOpen, setEmergencyOpen] = useState(false);
  const [emergencyLoading, setEmergencyLoading] = useState(false);
  // The last emergency stop that did not reach every device. Stays on the page until the user closes it:
  // a toast disappears after seconds, and these devices still have to be switched by hand.
  const [incompleteStop, setIncompleteStop] = useState<EmergencyStopResult | null>(null);
  // The result appears while the confirm dialog still hides the page from assistive technology, so its
  // `role="alert"` is not announced. It gets the focus once the dialog is gone.
  const resultRef = useRef<HTMLDivElement>(null);
  const focusResult = useRef(false);
  const handleEmergencyDialogExited = useCallback(() => {
    if (focusResult.current) resultRef.current?.focus();
    focusResult.current = false;
  }, []);
  // Tracks the exact actuator+command in flight so only the clicked button shows a
  // spinner, while BOTH buttons on that card stay disabled to prevent a second command
  // racing the first (UI-NFR-008 double-submit protection extended to card actions).
  const [busy, setBusy] = useState<{ key: string; command: 'turn_on' | 'turn_off' } | null>(null);

  // A command against an active emergency stop waits here for the person's confirmation (REQ-018 §1, #3471).
  const [lockedCommand, setLockedCommand] = useState<{
    actuator: Actuator;
    command: 'turn_on' | 'turn_off';
  } | null>(null);
  const lockedDevices = useMemo(
    () =>
      new Map(
        stopStatus && stopStatus !== 'unknown'
          ? stopStatus.devices.map((device) => [device.actuator_key, device])
          : [],
      ),
    [stopStatus],
  );

  const handleCreated = useCallback(() => {
    setDialogOpen(false);
    notification.success(t('pages.environmentControl.actuatorCreated'));
    reload();
  }, [notification, t, reload]);

  const handleCommand = useCallback(
    async (actuator: Actuator, command: 'turn_on' | 'turn_off', confirmed = false) => {
      const demand = lockedDevices.get(actuator.key)?.demand;
      if (!confirmed && demand && demand !== (command === 'turn_on' ? 'on' : 'off')) {
        setLockedCommand({ actuator, command });
        return;
      }
      setBusy({ key: actuator.key, command });
      try {
        const event = await api.sendCommand(actuator.key, command, undefined, confirmed);
        // A failed dispatch (e.g. Home Assistant unreachable) still returns 201 —
        // the backend degrades gracefully to a manual fallback task (REQ-018 §6) rather
        // than throwing. Surface that distinction instead of a blanket "sent" message,
        // otherwise the user believes the device reacted when only a task was queued.
        // A manual actuator's command succeeds by creating that task — nothing was sent either.
        if (event.event_source === 'fallback_task') {
          notification.warning(t('pages.environmentControl.commandQueued'));
        } else if (event.success) {
          notification.success(t('pages.environmentControl.commandSent'));
        } else {
          // Neither reached nor handed to a person: the task could not be stored.
          notification.error(t('pages.environmentControl.commandFailed'));
        }
        reload();
      } catch (error) {
        if (isApiError(error) && error.errorCode === 'ACTUATOR_LOCKED') {
          // Somebody triggered the stop after this page was loaded.
          setLockedCommand({ actuator, command });
          reload();
        } else {
          notification.error(t('errors.generic'));
        }
      } finally {
        setBusy(null);
        if (confirmed) setLockedCommand(null);
      }
    },
    [lockedDevices, notification, t, reload],
  );

  const handleEmergencyStop = useCallback(async () => {
    setEmergencyLoading(true);
    setIncompleteStop(null);
    try {
      const result = await api.emergencyStop('fire_alarm');
      // The backend isolates each device (a bulkhead: one dispatch failure never
      // aborts the rest of the emergency stop) and reports every device it did
      // not reach in `failed`. Reporting only `stopped` here would let the user
      // believe every device is safe — always surface `failed`.
      if (result.failed.length > 0 || result.automation_locked === false) {
        setIncompleteStop(result);
        focusResult.current = true;
      } else {
        notification.warning(
          t('pages.environmentControl.emergencyDone', { count: result.stopped.length }),
        );
      }
      reload();
    } catch {
      notification.error(t('errors.generic'));
    } finally {
      setEmergencyLoading(false);
    }
    // Close only after the request settles — while it's in flight the ConfirmDialog
    // stays open with its native `loading` state (spinner, no backdrop/Escape dismiss),
    // so the safety-critical action can't be accidentally re-triggered mid-request.
    setEmergencyOpen(false);
  }, [notification, t, reload]);

  const onlineCount = useMemo(
    () => actuators.filter((a) => reportsReachability(a) && a.is_online).length,
    [actuators],
  );

  return (
    <Box sx={{ p: 3 }} data-testid="environment-control-page">
      <PageTitle
        title={t('pages.environmentControl.title')}
        action={
          // The emergency stop is the action that stays visible on `xs`, not
          // "create actuator". R-024 asks for one directly reachable action;
          // putting a safety control two taps deep in an overflow menu would
          // satisfy the letter of the rule and defeat its purpose. Creating an
          // actuator tolerates the extra tap, stopping one does not.
          //
          // Accepted consequence: `primary` always renders outermost right, so
          // from `sm` up the two buttons swap places compared to before —
          // the red stop now sits right of "create actuator" instead of left of
          // it. That costs the cross-page rule of thumb "the contained button
          // is the rightmost one" (R-034) on this page alone. Taken knowingly:
          // consistent button order is worth less than a stop control that is
          // never a menu entry.
          <PageHeaderActions
            primary={{
              label: t('pages.environmentControl.emergencyStop'),
              icon: <ReportProblemIcon />,
              variant: 'outlined',
              color: 'error',
              // REQ-018: the stop is never locked by connectivity — `navigator.onLine` can say "offline" while
              // the backend is reachable (backend on localhost, kiosk host without uplink). The request goes;
              // a failure surfaces as an error toast. An offline warning below says the connection may be down.
              // The server picks the devices of the scenario itself (POST /emergency-stop takes no list), so the
              // stop is disabled only when the list was read and is really empty — not while it is loading or
              // could not be read (opened offline).
              disabled: (loaded && actuators.length === 0) || emergencyLoading,
              testId: 'emergency-stop-button',
              onClick: () => setEmergencyOpen(true),
            }}
            secondary={[
              {
                label: t('pages.environmentControl.createActuator'),
                icon: <AddIcon />,
                variant: 'contained',
                testId: 'create-actuator-button',
                onClick: () => setDialogOpen(true),
              },
            ]}
          />
        }
      />

      {!online && (
        <Alert severity="warning" sx={{ mb: 2 }} data-testid="environment-offline-warning">
          {t('pages.environmentControl.offlineWarning')}
        </Alert>
      )}

      {stopStatus === 'unknown' && (
        <Alert severity="warning" sx={{ mb: 2 }} data-testid="emergency-stop-unknown">
          {t('pages.environmentControl.emergencyLock.unknown')}
        </Alert>
      )}

      {incompleteStop && (
        <Alert
          severity="error"
          ref={resultRef}
          tabIndex={-1}
          sx={{ mb: 2 }}
          onClose={() => setIncompleteStop(null)}
          closeText={t('common.close')}
          data-testid="emergency-stop-result"
        >
          <AlertTitle>
            {incompleteStop.failed.length > 0
              ? t('pages.environmentControl.emergencyPartialFailure', {
                  stoppedCount: incompleteStop.stopped.length,
                  failedCount: incompleteStop.failed.length,
                })
              : t('pages.environmentControl.emergencyDone', { count: incompleteStop.stopped.length })}
          </AlertTitle>
          {incompleteStop.automation_locked === false && (
            <Box component="p" sx={{ m: 0, mb: 1 }} data-testid="emergency-stop-not-locked">
              {t('pages.environmentControl.emergencyLock.notStored')}
            </Box>
          )}
          {incompleteStop.failed.length > 0 && t('pages.environmentControl.emergencySwitchByHand')}
          <Box component="ul" sx={{ m: 0, mt: 0.5, pl: 2.5, overflowWrap: 'anywhere' }}>
            {incompleteStop.failed.map((key) => {
              const name = actuators.find((a) => a.key === key)?.name ?? key;
              return (
                <li key={key} data-testid={`emergency-failed-${key}`}>
                  {t(
                    incompleteStop.task_created?.includes(key)
                      ? 'pages.environmentControl.emergencyFailedWithTask'
                      : 'pages.environmentControl.emergencyFailedWithoutTask',
                    { name },
                  )}
                </li>
              );
            })}
          </Box>
          {incompleteStop.failed.some(
            (key) => actuators.find((a) => a.key === key)?.protocol === 'manual',
          ) && (
            <Box component="p" sx={{ m: 0, mt: 1 }}>
              {t('pages.environmentControl.emergencyReportManual')}
            </Box>
          )}
        </Alert>
      )}

      {stopStatus && stopStatus !== 'unknown' && stopStatus.active && (
        <EmergencyStopBanner status={stopStatus} onChanged={reload} />
      )}

      <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: 0.5, mb: 3 }}>
        <Typography color="text.secondary">{t('pages.environmentControl.intro')}</Typography>
        <HelpTooltip term="aktor" iconOnly />
      </Box>

      {loading ? (
        <LoadingSkeleton variant="card" />
      ) : actuators.length === 0 ? (
        <EmptyState
          message={t('pages.environmentControl.emptyTitle')}
          description={t('pages.environmentControl.emptyDescription')}
          actionLabel={t('pages.environmentControl.createActuator')}
          onAction={() => setDialogOpen(true)}
          illustration={kamiEnvironment}
        />
      ) : (
        <>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            {t('pages.environmentControl.summary', {
              total: actuators.length,
              online: onlineCount,
            })}
          </Typography>
          <Grid container spacing={2}>
            {actuators.map((actuator) => {
              const cardBusy = busy?.key === actuator.key;
              const state = knownState(actuator, lockedDevices.get(actuator.key));
              return (
              <Grid key={actuator.key} size={{ xs: 12, sm: 6, md: 4, lg: 3 }}>
                <Card variant="outlined" data-testid={`actuator-card-${actuator.key}`}>
                  <CardContent>
                    <Box
                      sx={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'flex-start',
                        gap: 1,
                        mb: 1,
                      }}
                    >
                      <Typography variant="h6" component="h2">
                        {actuator.name}
                      </Typography>
                      {reportsReachability(actuator) && (
                        <Chip
                          size="small"
                          icon={onlineIcon[actuator.is_online ? 'online' : 'offline']}
                          label={t(
                            actuator.is_online
                              ? 'pages.environmentControl.online'
                              : 'pages.environmentControl.offline',
                          )}
                          color={actuator.is_online ? 'success' : 'default'}
                        />
                      )}
                    </Box>

                    <Stack direction="row" spacing={1} sx={{ flexWrap: 'wrap', gap: 0.5, mb: 1.5 }}>
                      <Chip
                        size="small"
                        variant="outlined"
                        label={t(`enums.actuatorType.${actuator.actuator_type}`)}
                      />
                      <Chip
                        size="small"
                        variant="outlined"
                        label={t(`enums.actuatorProtocol.${actuator.protocol}`)}
                      />
                      <Chip
                        size="small"
                        icon={stateIcon(state)}
                        color={stateColor(state)}
                        label={t('pages.environmentControl.stateLabel', {
                          state: stateLabel(t, state),
                        })}
                      />
                      {lockedDevices.has(actuator.key) && (
                        <Chip
                          size="small"
                          icon={<LockIcon />}
                          color="error"
                          variant="outlined"
                          label={t('pages.environmentControl.emergencyLock.chip')}
                          data-testid={`actuator-locked-${actuator.key}`}
                        />
                      )}
                    </Stack>

                    {actuator.protocol === 'mqtt' && (
                      <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
                        {t('pages.environmentControl.mqttUnavailable')}
                      </Typography>
                    )}

                    {actuator.power_watts != null && (
                      <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
                        {t('pages.environmentControl.powerWattsValue', { watts: actuator.power_watts })}
                      </Typography>
                    )}

                    <Stack direction="row" spacing={1} sx={{ flexWrap: 'wrap', rowGap: 1 }}>
                      <RequiresConnectivity offline={!online}>
                        <Button
                          size="small"
                          variant="contained"
                          startIcon={
                            cardBusy && busy?.command === 'turn_on' ? (
                              <CircularProgress size={16} color="inherit" />
                            ) : (
                              <PowerSettingsNewIcon />
                            )
                          }
                          disabled={cardBusy}
                          aria-busy={cardBusy && busy?.command === 'turn_on'}
                          onClick={() => handleCommand(actuator, 'turn_on')}
                          sx={{ minHeight: 48 }}
                          data-testid={`turn-on-${actuator.key}`}
                        >
                          {t('pages.environmentControl.turnOn')}
                        </Button>
                      </RequiresConnectivity>
                      <RequiresConnectivity offline={!online}>
                        <Button
                          size="small"
                          variant="outlined"
                          startIcon={
                            cardBusy && busy?.command === 'turn_off' ? (
                              <CircularProgress size={16} color="inherit" />
                            ) : (
                              <PowerOffIcon />
                            )
                          }
                          disabled={cardBusy}
                          aria-busy={cardBusy && busy?.command === 'turn_off'}
                          onClick={() => handleCommand(actuator, 'turn_off')}
                          sx={{ minHeight: 48 }}
                          data-testid={`turn-off-${actuator.key}`}
                        >
                          {t('pages.environmentControl.turnOff')}
                        </Button>
                      </RequiresConnectivity>
                    </Stack>
                  </CardContent>
                </Card>
              </Grid>
              );
            })}
          </Grid>
        </>
      )}

      <ActuatorDialog
        open={dialogOpen}
        onClose={() => setDialogOpen(false)}
        onCreated={handleCreated}
      />
      <ConfirmDialog
        open={emergencyOpen}
        title={t('pages.environmentControl.emergencyStop')}
        message={t('pages.environmentControl.emergencyConfirm')}
        confirmLabel={t('pages.environmentControl.emergencyStop')}
        destructive
        loading={emergencyLoading}
        onConfirm={handleEmergencyStop}
        onCancel={() => setEmergencyOpen(false)}
        onExited={handleEmergencyDialogExited}
      />
      <ConfirmDialog
        open={lockedCommand !== null}
        title={t('pages.environmentControl.emergencyLock.commandTitle')}
        message={t('pages.environmentControl.emergencyLock.commandConfirm', {
          name: lockedCommand?.actuator.name ?? '',
        })}
        confirmLabel={t(
          lockedCommand?.command === 'turn_off'
            ? 'pages.environmentControl.turnOff'
            : 'pages.environmentControl.turnOn',
        )}
        destructive
        requiresConnectivity
        loading={busy !== null}
        onConfirm={() => {
          if (lockedCommand) void handleCommand(lockedCommand.actuator, lockedCommand.command, true);
        }}
        onCancel={() => setLockedCommand(null)}
      />
    </Box>
  );
}
