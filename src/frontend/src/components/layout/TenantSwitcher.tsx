import { useTranslation } from 'react-i18next';
import Button from '@mui/material/Button';
import Menu from '@mui/material/Menu';
import MenuItem from '@mui/material/MenuItem';
import ListItemIcon from '@mui/material/ListItemIcon';
import ListItemText from '@mui/material/ListItemText';
import Typography from '@mui/material/Typography';
import Divider from '@mui/material/Divider';
import CheckIcon from '@mui/icons-material/Check';
import GroupsIcon from '@mui/icons-material/Groups';
import { TOUCH_TARGET_MIN } from '@/theme/theme';
import PersonIcon from '@mui/icons-material/Person';
import AddIcon from '@mui/icons-material/Add';
import SettingsIcon from '@mui/icons-material/Settings';
import ArrowDropDownIcon from '@mui/icons-material/ArrowDropDown';
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAppDispatch, useAppSelector } from '@/store/hooks';
import { switchGarden } from '@/lib/switchGarden';

export default function TenantSwitcher() {
  const { t } = useTranslation();
  const dispatch = useAppDispatch();
  const navigate = useNavigate();
  const myTenants = useAppSelector((s) => s.tenants.myTenants);
  const activeTenant = useAppSelector((s) => s.tenants.activeTenant);

  const [anchorEl, setAnchorEl] = useState<null | HTMLElement>(null);

  if (myTenants.length === 0) return null;

  const handleOpen = (event: React.MouseEvent<HTMLElement>) => {
    setAnchorEl(event.currentTarget);
  };

  const handleClose = () => {
    setAnchorEl(null);
  };

  const handleSwitch = async (slug: string) => {
    if (slug === activeTenant?.slug) {
      handleClose();
      return;
    }
    handleClose();
    await switchGarden(dispatch, slug);
  };

  const handleCreateOrg = () => {
    handleClose();
    navigate('/tenants/create');
  };

  // #2166 — the garden settings list the gardens whose deletion is scheduled (they are missing
  // from this menu: such a garden resolves for nobody) and offer their management the cancellation.
  const handleGardenSettings = () => {
    handleClose();
    navigate('/tenants/settings');
  };

  return (
    <>
      <Button
        color="inherit"
        onClick={handleOpen}
        endIcon={<ArrowDropDownIcon />}
        // #3032 (#2815 follow-up): below sm the button gives up MUI's 64 px minimum width
        // for the touch-target floor and a smaller margin (20 px together), so the
        // full-mode app bar still fits 390 px while the offline indicators show. With the
        // 64 px minimum it overflowed by 18 px at 393 px (bar 411 px, nightly 44706366400,
        // TC-053-087/088). It never goes below the touch target: the theme holds only
        // icon buttons to it, so this small text button carries the floor itself.
        sx={{
          textTransform: 'none',
          mr: { xs: 0.5, sm: 1 },
          minWidth: { xs: TOUCH_TARGET_MIN, sm: 64 },
          minHeight: { xs: TOUCH_TARGET_MIN, sm: 'auto' },
        }}
        size="small"
      >
        {/* `data-tenant-selected` distinguishes the two things this label can
            say. Without it "the switcher has rendered a tenant name" and "the
            switcher is asking you to pick one" are the same observation from
            the outside — a reader waiting for non-empty text accepts the
            placeholder, and an assertion on the active tenant passes on
            "Garten wählen". The placeholder branch is reachable:
            `clearActiveTenant` (store.ts, stale-slug recovery) nulls the active
            tenant while deliberately keeping `myTenants`, so the button stays
            in the toolbar with nothing selected. */}
        <Typography
          variant="body2"
          noWrap
          sx={{ maxWidth: 150 }}
          data-testid="tenant-switcher-active-name"
          data-tenant-selected={activeTenant ? 'true' : 'false'}
        >
          {activeTenant?.name ?? t('pages.tenants.selectTenant')}
        </Typography>
      </Button>
      <Menu
        anchorEl={anchorEl}
        open={Boolean(anchorEl)}
        onClose={handleClose}
        transformOrigin={{ horizontal: 'right', vertical: 'top' }}
        anchorOrigin={{ horizontal: 'right', vertical: 'bottom' }}
        data-testid="tenant-switcher-menu"
      >
        {myTenants.map((tenant) => (
          <MenuItem
            key={tenant.key}
            selected={tenant.slug === activeTenant?.slug}
            onClick={() => void handleSwitch(tenant.slug)}
            data-testid={`tenant-switcher-item-${tenant.slug}`}
          >
            <ListItemIcon>
              {tenant.tenant_type === 'organization' ? (
                <GroupsIcon fontSize="small" />
              ) : (
                <PersonIcon fontSize="small" />
              )}
            </ListItemIcon>
            <ListItemText primary={tenant.name} />
            {tenant.slug === activeTenant?.slug && (
              <CheckIcon fontSize="small" sx={{ ml: 1 }} />
            )}
          </MenuItem>
        ))}
        <Divider />
        <MenuItem onClick={handleGardenSettings} data-testid="tenant-switcher-garden-settings">
          <ListItemIcon>
            <SettingsIcon fontSize="small" />
          </ListItemIcon>
          {t('pages.tenants.gardenSettings')}
        </MenuItem>
        <MenuItem onClick={handleCreateOrg} data-testid="tenant-switcher-create-organization">
          <ListItemIcon>
            <AddIcon fontSize="small" />
          </ListItemIcon>
          {t('pages.tenants.createOrganization')}
        </MenuItem>
      </Menu>
    </>
  );
}
