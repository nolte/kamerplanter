import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import Button from '@mui/material/Button';
import ListItemIcon from '@mui/material/ListItemIcon';
import ListItemText from '@mui/material/ListItemText';
import Menu from '@mui/material/Menu';
import MenuItem from '@mui/material/MenuItem';
import MoreVertIcon from '@mui/icons-material/MoreVert';

export interface ManageAction {
  key: string;
  label: string;
  icon: ReactNode;
  run: () => void;
  /** Why it is not possible now. It stays reachable then, so the reason can be read and heard. */
  blocked?: string;
  disabled?: boolean;
  destructive?: boolean;
}

/** The menu that manages a dashboard or a view (REQ-045 §3.10): no step needs dragging. */
export default function DashboardManageMenu({
  scope,
  label,
  name,
  actions,
  disabled,
}: {
  scope: 'dashboard' | 'view';
  /** The button's text; its accessible name adds the `name` of what is managed. */
  label: string;
  name: string;
  actions: ManageAction[];
  disabled: boolean;
}) {
  const { t } = useTranslation();
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);
  const menuId = `dashboard-manage-${scope}-menu`;

  return (
    <>
      <Button
        variant="outlined"
        color="inherit"
        endIcon={<MoreVertIcon />}
        disabled={disabled}
        onClick={({ currentTarget }) => setAnchor(currentTarget)}
        aria-label={t('dashboard.views.manageOf', { what: label, name })}
        aria-haspopup="menu"
        aria-expanded={anchor !== null}
        aria-controls={anchor ? menuId : undefined}
        sx={{ minHeight: 48, textTransform: 'none' }}
        data-testid={`dashboard-manage-${scope}`}
      >
        {label}
      </Button>
      <Menu id={menuId} anchorEl={anchor} open={anchor !== null} onClose={() => setAnchor(null)}>
        {actions.map(({ key, label: text, icon, run, blocked, disabled: off, destructive }) => (
          <MenuItem
            key={key}
            disabled={off}
            aria-disabled={blocked ? true : undefined}
            onClick={() => {
              if (blocked) return;
              setAnchor(null);
              run();
            }}
            // MUI drops the 48px floor from the `sm` breakpoint up.
            sx={{ minHeight: 48, whiteSpace: 'normal', ...(destructive && { color: 'error.main' }) }}
            data-testid={`dashboard-manage-${scope}-${key}`}
          >
            <ListItemIcon sx={destructive ? { color: 'error.main' } : undefined}>{icon}</ListItemIcon>
            <ListItemText primary={text} secondary={blocked} sx={{ maxWidth: 280 }} />
          </MenuItem>
        ))}
      </Menu>
    </>
  );
}
