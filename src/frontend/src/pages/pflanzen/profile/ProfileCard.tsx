import { useCallback, useEffect, useId, useRef, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Chip from '@mui/material/Chip';
import Collapse from '@mui/material/Collapse';
import Divider from '@mui/material/Divider';
import Typography from '@mui/material/Typography';
import EditIcon from '@mui/icons-material/Edit';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import VisibilityOffIcon from '@mui/icons-material/VisibilityOff';
import ConfirmDialog from '@/components/common/ConfirmDialog';
import {
  setPlantIdentityStatus,
  setPlantIdentityVisibility,
  updatePlantIdentity,
} from '@/api/endpoints/plantIdentity';
import type { PlantIdentity, PlantIdentityFields } from '@/api/types';
import { useNotification } from '@/hooks/useNotification';
import { useStepUpResume } from '@/hooks/useStepUpReauth';
import { useTenantPermissions } from '@/hooks/useTenantPermissions';
import AddressDialog from './AddressDialog';
import DeleteProfileDialog, { DELETE_SURFACE } from './DeleteProfileDialog';
import LevelDialog from './LevelDialog';
import { restrictionTextKey } from './LevelChoice';
import { isProfileOutdated, isWriteConflict, profileErrorKey } from './profileErrors';
import ProfileEditDialog from './ProfileEditDialog';
import ProfileLink, { type LinkWish } from './ProfileLink';
import ProfilePreviewCard from './ProfilePreviewCard';
import { textFieldKey } from './TextHintsDialog';
import { isOutcomeUnknown } from './profileNotice';
import PreviewEvents from './PreviewEvents';
import ProfileExtras from './ProfileExtras';
import ServerButton from './ServerButton';
import ToldEvents from './ToldEvents';
import { useEventPolicy } from './useEventPolicy';
import { useProfilePreview } from './useProfilePreview';
import { useShareLink } from './useShareLink';
import { useTextHints } from './useTextHints';

const CARD = 'pages.plantIdentity';

type OpenDialog = 'level' | 'edit' | 'address' | 'delete' | 'hide' | 'renew' | 'archive';

interface ProfileCardProps {
  identity: PlantIdentity;
  /** The plant left the garden: its profile stays as an archive and can still be hidden or deleted. */
  plantRemoved: boolean;
  /** The heading takes the focus: this replaced what the person was on. */
  movesFocus: boolean;
  /** From the wizard: what to do with the link. */
  wish: LinkWish | null;
  /** The last change was not answered, and the profile could not be read since. */
  isLevelUnknown: boolean;
  onWishDone: () => void;
  onChanged: (identity: PlantIdentity) => void;
  onDeleted: () => void;
  /** What is stored differs from what is shown. */
  onOutdated: () => void;
  /** A change was not answered: reads and says what is stored, and if it was about the link, what that means for it. */
  onUncertain: (wasAboutLink?: boolean) => Promise<void>;
}

/** A plant's profile for its garden: who sees it, the link, what is on it, and the three ways to end it. */
export default function ProfileCard({
  identity,
  plantRemoved,
  movesFocus,
  wish,
  isLevelUnknown,
  onWishDone,
  onChanged,
  onDeleted,
  onOutdated,
  onUncertain,
}: ProfileCardProps) {
  const { t } = useTranslation();
  const notification = useNotification();
  const { canEdit, canDelete } = useTenantPermissions();
  const resumesDeletion = useStepUpResume(DELETE_SURFACE);
  const moreId = useId();
  const levelTitleId = useId();
  const [open, setOpen] = useState<OpenDialog | null>(resumesDeletion ? 'delete' : null);
  const [moreOpen, setMoreOpen] = useState(resumesDeletion);
  const [busy, setBusy] = useState(false);
  /** One switch at a time: each answer is the whole profile, and a late one would bring back what was before. */
  const [isSwitching, setIsSwitching] = useState(false);
  const switching = useRef(false);
  /** Why the texts are open: i18n key of what was not done because of them. */
  const [textsFor, setTextsFor] = useState<string | null>(null);
  const { askingAboutTexts, dialog: hintsDialog } = useTextHints();
  const { link, reload: reloadLink, renew: renewLink } = useShareLink(identity, canEdit);
  const headingRef = useRef<HTMLHeadingElement>(null);
  /** Counts the changes that took away the button they began with: each leads to the heading. */
  const [replaced, setReplaced] = useState(0);
  useEffect(() => {
    if (movesFocus || replaced > 0) headingRef.current?.focus();
  }, [movesFocus, replaced]);

  const { visibility, effective_visibility: effective, status } = identity;
  const key = identity.plant_instance_key;
  const isShared = visibility !== 'internal';
  // The server decides it from status, level, species and the operator's switch (PS-SEC-010); nothing is added here.
  const isSeen = effective !== 'internal' && !isLevelUnknown;
  const preview = useProfilePreview(key, isShared ? visibility : 'unlisted', {
    version: identity.updated_at,
  });
  const policyRefused = useCallback(
    (error: unknown) => {
      if (isProfileOutdated(error)) onOutdated();
      else if (isWriteConflict(error)) notification.error(t(`${CARD}.tells.changedMeanwhile`));
      else notification.error(t(profileErrorKey(error)));
    },
    [notification, onOutdated, t],
  );
  const policy = useEventPolicy(key, policyRefused);
  const nameOf = (level: PlantIdentity['visibility']) =>
    isLevelUnknown ? t(`${CARD}.notice.unknownLevel`) : t(`enums.identityVisibility.${level}`);
  const levelName = nameOf(visibility);

  const close = () => {
    setOpen(null);
    setTextsFor(null);
  };
  /** Somebody would rather change the texts: nothing was saved, and the texts are the next thing to see. */
  const changeTexts = (why: string) => {
    setTextsFor(why);
    setOpen('edit');
  };
  const changed = (next: PlantIdentity, message: string) => {
    close();
    notification.success(message);
    onChanged(next);
  };
  const replacedBy = (next: PlantIdentity, message: string) => {
    changed(next, message);
    setReplaced((count) => count + 1);
  };
  const reportFailure = async (error: unknown, wasAboutLink = false) => {
    close();
    if (isProfileOutdated(error)) onOutdated();
    else if (isOutcomeUnknown(error)) await onUncertain(wasAboutLink);
    else notification.error(t(profileErrorKey(error)));
  };
  const run = async (action: () => Promise<void>, isAboutLink = false) => {
    setBusy(true);
    try {
      await action();
    } catch (error) {
      await reportFailure(error, isAboutLink);
      // Reading again may have shown that it worked, and then its button is gone.
      if (isOutcomeUnknown(error)) setReplaced((count) => count + 1);
    } finally {
      setBusy(false);
    }
  };

  const hide = () =>
    run(async () =>
      replacedBy(await setPlantIdentityVisibility(key, 'internal', false), t(`${CARD}.hide.done`)),
    );
  const setStatus = (next: 'active' | 'archived', messageKey: string) =>
    run(async () => replacedBy(await setPlantIdentityStatus(key, next), t(messageKey)));
  const renew = () =>
    run(async () => {
      close();
      await renewLink();
      notification.success(t(`${CARD}.renew.${isSeen ? 'done' : 'doneUnseen'}`));
    }, true);
  const chooseAgain = () =>
    run(async () => {
      const next = await askingAboutTexts((confirmed) =>
        setPlantIdentityVisibility(key, visibility, identity.allow_indexing, confirmed),
      );
      if (next === null) changeTexts(`${CARD}.level.notChanged`);
      else replacedBy(next, t(`${CARD}.level.saved`, { level: levelName }));
    });
  const saveSwitch = async (fields: Partial<PlantIdentityFields>, notChangedKey: string) => {
    if (switching.current) return false;
    switching.current = true;
    setIsSwitching(true);
    try {
      const next = await askingAboutTexts((confirmed) =>
        updatePlantIdentity(key, fields, confirmed),
      );
      if (next === null) {
        changeTexts(notChangedKey);
        return false;
      }
      onChanged(next);
      return true;
    } catch (error) {
      await reportFailure(error);
      return false;
    } finally {
      switching.current = false;
      setIsSwitching(false);
    }
  };

  const again = (label: string, testId: string) =>
    canEdit ? (
      <ServerButton
        color="inherit"
        onClick={() => void chooseAgain()}
        disabled={busy}
        sx={{ minHeight: 44 }}
        data-testid={testId}
      >
        {t(label)}
      </ServerButton>
    ) : undefined;

  const restriction = identity.visibility_restriction;
  const blockedKey = restrictionTextKey(restriction);
  const withheld = preview.data?.withheld_names ?? [];
  const isBlocked = status === 'suspended';
  const wouldBeSeen = !isShared && restriction === null && preview.data?.profile !== null;
  const previewText = isSeen ? 'current' : wouldBeSeen ? 'would' : 'garden';

  return (
    <Box sx={{ maxWidth: 640, display: 'grid', gap: 3 }} data-testid="identity-card">
      <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 1 }}>
        <Typography
          ref={headingRef}
          tabIndex={-1}
          component="h2"
          variant="h5"
          sx={{ overflowWrap: 'anywhere', mr: 1, outline: 'none' }}
        >
          {identity.display_name}
        </Typography>
        <Chip label={nameOf(effective)} data-testid="identity-level-chip" />
        {(status === 'paused' || status === 'archived') && (
          <Chip
            label={t(`${CARD}.status.${status}`)}
            variant="outlined"
            data-testid="identity-status-chip"
          />
        )}
      </Box>

      <Notices>
        {isBlocked && (
          <Alert severity="error" data-testid="identity-suspended-banner">
            {t(`${CARD}.notice.suspended`)} {t(`${CARD}.notice.nothingNew`)}
          </Alert>
        )}
        {status === 'archived' && (
          <Alert severity="info" data-testid="identity-archive-banner">
            {identity.status_reason === 'plant_removed' || plantRemoved
              ? `${t(`${CARD}.notice.plantRemoved`, { name: identity.display_name })}${
                  isSeen ? ` ${t(`${CARD}.notice.linkStays`)}` : ''
                }`
              : t(`${CARD}.notice.${isSeen ? 'archived' : 'archivedInternal'}`)}{' '}
            {t(`${CARD}.notice.nothingNew`)}
          </Alert>
        )}
        {status === 'paused' && (
          <Alert
            severity="warning"
            action={
              canEdit &&
              !plantRemoved && (
                <ServerButton
                  color="inherit"
                  onClick={() => void setStatus('active', `${CARD}.paused.undone`)}
                  disabled={busy}
                  sx={{ minHeight: 44 }}
                  data-testid="identity-resume"
                >
                  {t(`${CARD}.notice.resume`)}
                </ServerButton>
              )
            }
            data-testid="identity-paused-banner"
          >
            {t(`${CARD}.notice.${isSeen ? 'paused' : 'pausedInternal'}`)}{' '}
            {t(`${CARD}.notice.nothingNew`)}
          </Alert>
        )}
        {isShared && !isLevelUnknown && blockedKey && (
          <Alert severity="warning" data-testid="identity-restricted">
            {t(`${CARD}.notice.disabled`, { level: levelName })} {t(blockedKey)}
          </Alert>
        )}
        {/* A blocked profile cannot be confirmed: the block comes first. */}
        {isShared && !isLevelUnknown && !isBlocked && restriction === 'not_confirmed' && (
          <Alert
            severity="warning"
            action={again(`${CARD}.notice.confirm`, 'identity-confirm-level')}
            data-testid="identity-not-confirmed"
          >
            {t(`${CARD}.notice.notConfirmed`, { level: levelName })}
          </Alert>
        )}
        {isSeen && withheld.length > 0 && (
          <Alert
            severity="warning"
            action={again(`${CARD}.notice.checkNames`, 'identity-check-names')}
            data-testid="identity-withheld-names"
          >
            {t(`${CARD}.notice.withheld`, {
              names: withheld.map((field) => t(textFieldKey(field))).join(', '),
            })}
          </Alert>
        )}
      </Notices>

      <Box component="section">
        <Typography component="h3" variant="subtitle1" sx={{ fontWeight: 600 }}>
          {t(`${CARD}.preview.title`)}
        </Typography>
        {!isLevelUnknown && (
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
            {t(`${CARD}.preview.${previewText}`)}
          </Typography>
        )}
        <ProfilePreviewCard
          preview={preview}
          language={identity.language}
          instead={{
            display_name: identity.display_name,
            bio: identity.bio,
            ambience_text: identity.ambience_text,
            origin_text: identity.origin_text,
            links: identity.links,
          }}
          events={
            <PreviewEvents
              plantInstanceKey={key}
              visibility={isShared ? visibility : 'unlisted'}
              language={identity.language}
              version={`${identity.updated_at} ${policy.version}`}
            />
          }
        />
        {canEdit && (
          <Button
            startIcon={<EditIcon />}
            onClick={() => setOpen('edit')}
            sx={{ mt: 1, minHeight: 44 }}
            data-testid="identity-edit"
          >
            {t(`${CARD}.card.edit`)}
          </Button>
        )}
      </Box>

      <Box component="section" aria-labelledby={levelTitleId}>
        <Typography id={levelTitleId} component="h3" variant="subtitle1" sx={{ fontWeight: 600 }}>
          {t(`${CARD}.level.title`)}
        </Typography>
        <Typography sx={{ mt: 0.5 }}>{levelName}</Typography>
        {!isLevelUnknown && (
          <Typography variant="body2" color="text.secondary">
            {t(`${CARD}.level.${isShared && !isSeen ? 'notInForce' : visibility}`)}
          </Typography>
        )}
        {canEdit && (
          <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, mt: 1 }}>
            <Button
              variant="outlined"
              onClick={() => setOpen('level')}
              sx={{ minHeight: 44 }}
              data-testid="identity-change-level"
            >
              {t(`${CARD}.level.change`)}
            </Button>
            {(isShared || isLevelUnknown) && (
              <Button
                variant="outlined"
                startIcon={<VisibilityOffIcon />}
                onClick={() => setOpen('hide')}
                sx={{ minHeight: 44 }}
                data-testid="identity-hide"
              >
                {t(`${CARD}.card.hide`)}
              </Button>
            )}
          </Box>
        )}
        {canEdit && (isShared || isLevelUnknown) && (
          <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
            {t(
              `${CARD}.card.${isShared && !isSeen && !isLevelUnknown ? 'hideHelpUnseen' : 'hideHelp'}`,
            )}
          </Typography>
        )}
      </Box>

      {/* Nobody knows whether the link still opens anything: none to pass on until that is clear. */}
      {canEdit && isShared && !isLevelUnknown && (
        <Box component="section">
          {isSeen && !(link.state === 'ready' && link.url === null) ? (
            <ProfileLink
              link={link}
              onRetry={reloadLink}
              messengers={visibility === 'unlisted' ? identity.og_preview_enabled : null}
              preview={preview.data}
              name={identity.display_name}
              wish={wish}
              onWishDone={onWishDone}
              isSwitching={isSwitching}
              onMessengers={(allowed) =>
                saveSwitch({ og_preview_enabled: allowed }, `${CARD}.messenger.notChanged`)
              }
            />
          ) : (
            <Typography variant="body2" data-testid="identity-no-link">
              {t(`${CARD}.link.none`)}
            </Typography>
          )}
        </Box>
      )}

      <ToldEvents
        plantInstanceKey={key}
        name={identity.display_name}
        state={policy}
        canEdit={canEdit}
      />

      <ProfileExtras
        identity={identity}
        isSeen={isSeen}
        version={`${identity.updated_at} ${policy.version}`}
        isSwitching={isSwitching}
        onSwitch={
          canEdit
            ? (which, isOn) => void saveSwitch({ [which]: isOn }, `${CARD}.extras.notChanged`)
            : null
        }
      />

      {canEdit && (
        <Box>
          <Divider />
          <Button
            onClick={() => setMoreOpen((shown) => !shown)}
            aria-expanded={moreOpen}
            aria-controls={moreId}
            endIcon={<ExpandMoreIcon sx={{ transform: moreOpen ? 'rotate(180deg)' : undefined }} />}
            sx={{ mt: 1, minHeight: 44 }}
            data-testid="identity-more"
          >
            {t(`${CARD}.card.more`)}
          </Button>
          <Collapse in={moreOpen} id={moreId} unmountOnExit>
            <Action
              help={t(`${CARD}.address.help`)}
              label={t(`${CARD}.address.action`)}
              onClick={() => setOpen('address')}
              data-testid="identity-change-address"
            >
              <Typography sx={{ overflowWrap: 'anywhere' }}>
                {t(`${CARD}.address.label`)}: {identity.public_slug}
              </Typography>
            </Action>
            {visibility === 'unlisted' && (
              <Action
                help={t(`${CARD}.renew.help`)}
                label={t(`${CARD}.renew.action`)}
                onClick={() => setOpen('renew')}
                data-testid="identity-link-rotate"
              />
            )}
            {(status === 'active' || status === 'paused') && (
              <Action
                help={t(`${CARD}.card.archiveHelp`)}
                label={t(`${CARD}.card.archive`)}
                onClick={() => setOpen('archive')}
                data-testid="identity-archive"
              />
            )}
            {status === 'archived' && !plantRemoved && (
              <Action
                label={t(`${CARD}.card.unarchive`)}
                onClick={() => void setStatus('active', `${CARD}.archive.undone`)}
                disabled={busy}
                needsServer
                data-testid="identity-unarchive"
              />
            )}
            <Action
              help={t(canDelete ? `${CARD}.card.deleteHelp` : `${CARD}.card.deleteLead`)}
              label={t(`${CARD}.card.delete`)}
              onClick={() => setOpen('delete')}
              disabled={!canDelete}
              color="error"
              data-testid="identity-delete"
            />
          </Collapse>
        </Box>
      )}

      {open === 'level' && (
        <LevelDialog
          identity={identity}
          showsOwnActions={policy.policy?.show_own_actions_immediately ?? null}
          onClose={close}
          onChangeTexts={() => changeTexts(`${CARD}.level.notChanged`)}
          onFailed={(error) => void reportFailure(error)}
          onSaved={(next) =>
            changed(
              next,
              t(`${CARD}.level.saved`, { level: t(`enums.identityVisibility.${next.visibility}`) }),
            )
          }
        />
      )}
      {open === 'edit' && (
        <ProfileEditDialog
          identity={identity}
          becauseKey={textsFor}
          onClose={close}
          onOutdated={onOutdated}
          onLeftUncertain={() => {
            close();
            void onUncertain();
          }}
          onSaved={(next) => changed(next, t(`${CARD}.edit.saved`))}
        />
      )}
      {open === 'address' && (
        <AddressDialog
          identity={identity}
          onClose={close}
          onFailed={(error) => void reportFailure(error, true)}
          onSaved={(next) => changed(next, t(`${CARD}.address.saved`))}
        />
      )}
      <ConfirmDialog
        open={open === 'hide'}
        title={t(`${CARD}.hide.title`)}
        message={t(`${CARD}.hide.message`)}
        confirmLabel={t(`${CARD}.card.hide`)}
        onConfirm={() => void hide()}
        onCancel={close}
        loading={busy}
        requiresConnectivity
      />
      <ConfirmDialog
        open={open === 'renew'}
        title={t(`${CARD}.renew.title`)}
        message={t(`${CARD}.renew.message`)}
        confirmLabel={t(`${CARD}.renew.action`)}
        onConfirm={() => void renew()}
        onCancel={close}
        loading={busy}
        requiresConnectivity
      />
      <ConfirmDialog
        open={open === 'archive'}
        title={t(`${CARD}.archive.title`)}
        message={t(`${CARD}.archive.message`)}
        confirmLabel={t(`${CARD}.card.archive`)}
        onConfirm={() => void setStatus('archived', `${CARD}.archive.done`)}
        onCancel={close}
        loading={busy}
        requiresConnectivity
      />
      {canDelete && (
        <DeleteProfileDialog
          identity={identity}
          open={open === 'delete'}
          onClose={close}
          onDeleted={() => {
            close();
            notification.success(t(`${CARD}.delete.done`));
            onDeleted();
          }}
          onOutdated={() => {
            close();
            onOutdated();
          }}
          onHideInstead={isShared ? () => setOpen('hide') : null}
        />
      )}
      {hintsDialog}
    </Box>
  );
}

/** One live region for all of them: a state that changes is read out. */
function Notices({ children }: { children: ReactNode }) {
  return (
    <Box
      role="status"
      sx={{
        display: 'grid',
        gap: 1,
        '&:empty': { display: 'none' },
        // On a phone the button goes below the text instead of squeezing it.
        '& .MuiAlert-root': { flexWrap: 'wrap' },
        '& .MuiAlert-message': { flex: '1 1 240px' },
      }}
    >
      {children}
    </Box>
  );
}

function Action({
  label,
  help,
  onClick,
  disabled,
  color,
  needsServer = false,
  children,
  'data-testid': testId,
}: {
  label: string;
  help?: string;
  onClick: () => void;
  disabled?: boolean;
  color?: 'error';
  /** It acts at once instead of opening a dialog. */
  needsServer?: boolean;
  children?: ReactNode;
  'data-testid': string;
}) {
  const Trigger = needsServer ? ServerButton : Button;
  return (
    <Box sx={{ py: 1.5 }}>
      {children}
      <Trigger
        variant="outlined"
        color={color}
        onClick={onClick}
        disabled={disabled}
        sx={{ minHeight: 44 }}
        data-testid={testId}
      >
        {label}
      </Trigger>
      {help && (
        <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5 }}>
          {help}
        </Typography>
      )}
    </Box>
  );
}
