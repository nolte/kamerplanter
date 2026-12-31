import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Dialog from '@mui/material/Dialog';
import DialogActions from '@mui/material/DialogActions';
import DialogContent from '@mui/material/DialogContent';
import DialogTitle from '@mui/material/DialogTitle';
import List from '@mui/material/List';
import ListItem from '@mui/material/ListItem';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import { visuallyHidden } from '@mui/utils';
import AddIcon from '@mui/icons-material/Add';
import type { DashboardWidgetInstance } from '@/api/types';
import type { WidgetKey } from '@/config/dashboardWidgetCatalog';
import { useWidgetCatalogGroups } from '@/hooks/useWidgetCatalogGroups';
import { MAX_WIDGETS } from '@/lib/dashboardLayoutOps';

/**
 * REQ-045 §3.8 — the widget catalog on the dashboard (from 600px up). It stays open after a widget was added, so
 * several can be, also the same one again. What is added goes into the working copy of the edit session.
 */
export default function WidgetCatalogDialog({
  widgets,
  unavailableReason,
  onAdd,
  onClose,
}: {
  /** The widgets of the working copy. */
  widgets: DashboardWidgetInstance[];
  unavailableReason: (widgetKey: string) => string | null;
  onAdd: (widgetKey: WidgetKey) => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const groups = useWidgetCatalogGroups();
  const [search, setSearch] = useState('');
  const [announcement, setAnnouncement] = useState('');
  const full = widgets.length >= MAX_WIDGETS;
  const countOf = (key: string) => widgets.filter((w) => w.widget_key === key).length;

  const wanted = search.trim().toLocaleLowerCase();
  const found = groups
    .map(({ category, widgets: offered }) => ({
      category,
      offered: offered.filter((w) =>
        `${t(w.labelKey)}\n${t(w.descriptionKey)}`.toLocaleLowerCase().includes(wanted),
      ),
    }))
    .filter(({ offered }) => offered.length > 0);

  const add = (key: WidgetKey, label: string) => {
    if (full) return;
    onAdd(key);
    setAnnouncement(t('dashboard.catalog.added', { widget: label, count: countOf(key) + 1 }));
  };

  return (
    <Dialog
      open
      onClose={onClose}
      fullWidth
      maxWidth="sm"
      scroll="paper"
      aria-labelledby="widget-catalog-title"
      data-testid="widget-catalog-dialog"
    >
      <DialogTitle id="widget-catalog-title">{t('dashboard.catalog.title')}</DialogTitle>
      <Box sx={{ px: 3, pb: 2 }}>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          {t('dashboard.catalog.intro')}
        </Typography>
        <TextField
          type="search"
          label={t('dashboard.catalog.search')}
          value={search}
          onChange={({ target }) => setSearch(target.value)}
          fullWidth
          size="small"
          sx={{ '& .MuiInputBase-root': { minHeight: 48 } }}
          slotProps={{ htmlInput: { 'data-testid': 'widget-catalog-search' } }}
        />
        {full && (
          <Alert severity="info" sx={{ mt: 2 }} data-testid="widget-catalog-full">
            {t('dashboard.catalog.full', { max: MAX_WIDGETS })}
          </Alert>
        )}
        <Box role="status" sx={visuallyHidden} data-testid="widget-catalog-status">
          {announcement}
        </Box>
      </Box>
      <DialogContent dividers>
        {found.length === 0 && (
          <Typography role="status" color="text.secondary" data-testid="widget-catalog-no-match">
            {t('dashboard.catalog.noMatch', { search: search.trim() })}
          </Typography>
        )}
        {found.map(({ category, offered }) => (
          <Box key={category} component="section" sx={{ mb: 2 }} data-testid={`widget-catalog-${category}`}>
            <Typography variant="subtitle1" component="h3" id={`widget-catalog-heading-${category}`}>
              {t(`dashboard.categories.${category}`)}
            </Typography>
            <List disablePadding aria-labelledby={`widget-catalog-heading-${category}`}>
              {offered.map(({ key, labelKey, descriptionKey }) => {
                const label = t(labelKey);
                const reasonKey = unavailableReason(key);
                const count = countOf(key);
                return (
                  <ListItem
                    key={key}
                    disableGutters
                    divider
                    sx={{ gap: 2, justifyContent: 'space-between' }}
                    data-testid={`widget-catalog-item-${key}`}
                  >
                    <Box sx={{ minWidth: 0, ...(reasonKey && { opacity: 0.7 }) }}>
                      <Typography>{label}</Typography>
                      <Typography variant="body2" color="text.secondary">
                        {t(descriptionKey)}
                      </Typography>
                      {(reasonKey || count > 0) && (
                        <Typography variant="body2" sx={{ fontWeight: 500 }}>
                          {reasonKey
                            ? `${t('dashboard.unavailable')}: ${t(reasonKey)}`
                            : t('dashboard.catalog.onDashboard', { count })}
                        </Typography>
                      )}
                    </Box>
                    <Button
                      variant="outlined"
                      startIcon={<AddIcon />}
                      disabled={reasonKey !== null}
                      // Not `disabled` at the limit: that would drop the focus with the last widget added.
                      aria-disabled={full || undefined}
                      onClick={() => add(key, label)}
                      aria-label={t('dashboard.catalog.addOf', { widget: label })}
                      sx={{ flexShrink: 0, minHeight: 48, ...(full && { opacity: 0.5 }) }}
                      data-testid={`widget-catalog-add-${key}`}
                    >
                      {t('common.add')}
                    </Button>
                  </ListItem>
                );
              })}
            </List>
          </Box>
        ))}
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} sx={{ minHeight: 48 }} data-testid="widget-catalog-close">
          {t('common.done')}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
