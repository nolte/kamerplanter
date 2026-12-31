import { type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link as RouterLink } from 'react-router-dom';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import IconButton from '@mui/material/IconButton';
import Skeleton from '@mui/material/Skeleton';
import Stack from '@mui/material/Stack';
import Tooltip from '@mui/material/Tooltip';
import Typography from '@mui/material/Typography';
import ChevronRightIcon from '@mui/icons-material/ChevronRight';
import { isApiError } from '@/api/errors';
import { widgetDefinition } from '@/config/dashboardWidgetCatalog';
import { useModuleVisibility } from '@/hooks/useModuleVisibility';

/** The page of the widget's list, or `null` while editing or when the user has hidden the module. */
export function useWidgetListPath(widgetKey: string, editMode: boolean): string | null {
  const { isPathVisible } = useModuleVisibility();
  const path = widgetDefinition(widgetKey)?.navigateTo;
  return !editMode && path && isPathVisible(path) ? path : null;
}

/** A widget text that is a link of at least 48 px, or plain text without a target. */
export function WidgetLink({ to, label, children }: { to: string | null; label?: string; children: ReactNode }) {
  const sx = { display: 'flex', flexDirection: 'column', justifyContent: 'center', minHeight: 48, minWidth: 0 };
  if (!to) return <Box sx={sx}>{children}</Box>;
  return (
    <Box
      component={RouterLink}
      to={to}
      aria-label={label}
      sx={{
        ...sx,
        color: 'inherit',
        textDecoration: 'none',
        borderRadius: 1,
        '&:hover': { textDecoration: 'underline' },
        '&:focus-visible': { outline: '2px solid', outlineColor: 'primary.main' },
      }}
    >
      {children}
    </Box>
  );
}

/**
 * Card, heading and the states every self-loading widget has (REQ-009 §1.8): loading, a failure with a retry, a
 * location that is gone, nothing to show, content. A failure never looks like "nothing to do".
 */
export default function DataWidgetShell({
  widgetKey,
  icon,
  editMode,
  loading,
  error,
  onRetry,
  hasLocation = false,
  empty,
  children,
}: {
  widgetKey: string;
  icon: ReactNode;
  editMode: boolean;
  loading: boolean;
  error: unknown;
  onRetry: () => void;
  /** The instance is limited to a location, so a 404 means that this location is gone. */
  hasLocation?: boolean;
  /** Shown instead of the content when there is nothing to list. */
  empty: ReactNode | null;
  children: ReactNode;
}) {
  const { t } = useTranslation();
  const listPath = useWidgetListPath(widgetKey, editMode);
  const label = t(`dashboard.widgets.${widgetKey}.label`);
  const testId = `widget-${widgetKey}`;

  const content = () => {
    if (loading) {
      return (
        <Stack aria-busy="true" spacing={1} data-testid={`${testId}-loading`}>
          <Skeleton variant="rounded" height={48} />
          <Skeleton variant="rounded" height={48} />
        </Stack>
      );
    }
    if (error) {
      if (hasLocation && isApiError(error) && error.statusCode === 404) {
        return (
          <Alert severity="info" variant="outlined" data-testid={`${testId}-location-gone`}>
            {t('dashboard.widgets.shared.locationGone')}
          </Alert>
        );
      }
      return (
        <Alert
          severity="error"
          variant="outlined"
          data-testid={`${testId}-error`}
          action={
            <Button color="inherit" size="small" onClick={onRetry} disabled={editMode} sx={{ minHeight: 48 }}>
              {t('common.retry')}
            </Button>
          }
        >
          {t('dashboard.widgets.shared.loadError')}
        </Alert>
      );
    }
    if (empty) {
      return (
        <Box data-testid={`${testId}-empty`} sx={{ color: 'text.secondary', typography: 'body2' }}>
          {empty}
        </Box>
      );
    }
    return children;
  };

  return (
    <Card sx={{ height: '100%', overflow: 'auto' }} data-testid={testId}>
      <CardContent>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 1, minHeight: 48 }}>
          {icon}
          <Typography variant="subtitle1" component="h2" sx={{ flexGrow: 1, minWidth: 0, overflowWrap: 'anywhere' }}>
            {label}
          </Typography>
          {listPath && (
            <Tooltip title={t('dashboard.nav.openListNamed', { widget: label })}>
              <IconButton
                component={RouterLink}
                to={listPath}
                aria-label={t('dashboard.nav.openListNamed', { widget: label })}
                sx={{ width: 48, height: 48 }}
                data-testid={`${testId}-open`}
              >
                <ChevronRightIcon />
              </IconButton>
            </Tooltip>
          )}
        </Box>
        {/* `useWidgetActions` moves the focus here when the row it was in is gone. */}
        <Box tabIndex={-1} sx={{ outline: 'none' }} data-widget-body>
          {content()}
        </Box>
      </CardContent>
    </Card>
  );
}
