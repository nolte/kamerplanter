import { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Chip from '@mui/material/Chip';
import Typography from '@mui/material/Typography';
import ContentCopyIcon from '@mui/icons-material/ContentCopy';
import DeleteIcon from '@mui/icons-material/Delete';
import EditIcon from '@mui/icons-material/Edit';
import CatalogueEntryRenameDialog from '@/components/admin/CatalogueEntryRenameDialog';
import { entryName, fieldLabel, valueText } from '@/components/admin/catalogueEntryText';
import ConfirmDialog from '@/components/common/ConfirmDialog';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import OptionsLoadError from '@/components/common/OptionsLoadError';
import { listCatalogueDuplicates, removeCatalogueDuplicate } from '@/api/endpoints/catalogueDuplicates';
import { getGardenReferences, isCatalogueEntryResolved } from '@/api/errors';
import type { CatalogueDuplicateGroup, CatalogueDuplicateRow } from '@/api/types';
import { useApiError } from '@/hooks/useApiError';
import { useAsyncOptions } from '@/hooks/useAsyncOptions';
import { useNotification } from '@/hooks/useNotification';
import { catalogueEntryLabel } from '@/utils/catalogueName';
import { formatNumber } from '@/utils/formatting';

/** 48 px touch target on phones (UI-NFR-001 R-011). */
const TOUCH_SX = { minHeight: { xs: 48, sm: 36 } } as const;

interface Selected {
  group: CatalogueDuplicateGroup;
  row: CatalogueDuplicateRow;
  index: number;
}

/**
 * Platform admin: shared catalogue entries that carry one name (F-55, #3393).
 *
 * Entries from before the rule stay as they are until the platform admin decides: another name, or removal where the
 * entry has no name of its own and no garden refers to it. New ones cannot arise. The card shows an empty state rather
 * than hiding itself, so the admin can tell "nothing to do" from "not loaded".
 */
export default function CatalogueDuplicatesCard() {
  const { t, i18n } = useTranslation();
  const notify = useNotification();
  const { handleError } = useApiError();
  const { options: groups, loading, settled, error, reload } = useAsyncOptions(listCatalogueDuplicates);
  // Both kept after their dialog closes: its text must not change while it fades out.
  const [renaming, setRenaming] = useState<Selected | null>(null);
  const [renameOpen, setRenameOpen] = useState(false);
  const [removing, setRemoving] = useState<Selected | null>(null);
  const [removeOpen, setRemoveOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  // The button that opened a dialog is gone once its entry is resolved, so focus goes to the heading (WCAG 2.4.3) -
  // after the closing transition: until then the page is aria-hidden and the dialog gives focus back to that button.
  // A refusal reloads the list as well: the entry may be gone from it, or the list with it when the load fails.
  const cardRef = useRef<HTMLDivElement>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const leavesList = useRef(false);
  const listSettles = useRef(false);
  const settleFocus = useCallback(() => {
    const givenBack = cardRef.current?.contains(document.activeElement);
    if (leavesList.current || !givenBack) headingRef.current?.focus();
    leavesList.current = false;
    listSettles.current = loading;
  }, [loading]);
  useEffect(() => {
    if (loading || !listSettles.current) return;
    listSettles.current = false;
    // The focused button went with its entry; anywhere else the person has moved on.
    if (document.activeElement === document.body) headingRef.current?.focus();
  }, [loading, groups, error]);

  const close = useCallback(() => {
    leavesList.current = true;
    setRenameOpen(false);
    setRemoveOpen(false);
    reload();
  }, [reload]);
  const resolved = useCallback(
    (messageKey: string) => {
      notify.success(t(messageKey));
      close();
    },
    [close, notify, t],
  );
  const resolvedMeanwhile = useCallback(() => {
    notify.info(t('pages.catalogueDuplicates.resolvedMeanwhile'));
    close();
  }, [close, notify, t]);

  const labelOf = (group: CatalogueDuplicateGroup) => catalogueEntryLabel(group.label_parts, t, i18n);

  const confirmRemove = async () => {
    if (!removing) return;
    setBusy(true);
    try {
      await removeCatalogueDuplicate(removing.group.catalogue, removing.row.key);
      resolved('pages.catalogueDuplicates.remove.done');
    } catch (err) {
      if (isCatalogueEntryResolved(err)) {
        resolvedMeanwhile();
        return;
      }
      const references = getGardenReferences(err);
      if (references === null) handleError(err);
      else notify.error(t('pages.catalogueDuplicates.remove.inUse', { count: references }));
      setRemoveOpen(false);
      reload();
    }
  };

  // Known only once a load has ended well and no other one is under way.
  const empty = settled && !loading && !error && groups.length === 0;
  const waiting = groups.length === 0 && !empty && !error;

  return (
    <Card ref={cardRef} variant="outlined" data-testid="catalogue-duplicates-card">
      <CardContent>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5, mb: 1 }}>
          <ContentCopyIcon color="primary" aria-hidden />
          <Typography variant="h6" component="h2" ref={headingRef} tabIndex={-1} sx={{ outline: 'none' }}>
            {t('pages.catalogueDuplicates.title')}
          </Typography>
          {settled && !error && groups.length > 0 && (
            <Chip label={formatNumber(groups.length)} size="small" color="warning" />
          )}
        </Box>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          {t('pages.catalogueDuplicates.intro')}
        </Typography>

        {waiting && <LoadingSkeleton variant="card" />}
        {error && (
          <OptionsLoadError
            onRetry={reload}
            messageKey="errors.loadFailed"
            data-testid="catalogue-duplicates-error"
          />
        )}
        {empty && (
          <Typography variant="body2" role="status" data-testid="catalogue-duplicates-empty">
            {t('pages.catalogueDuplicates.empty')}
          </Typography>
        )}

        {!error && groups.length > 0 && (
          <Box component="ul" sx={{ listStyle: 'none', m: 0, p: 0, display: 'grid', gap: 2 }}>
            {groups.map((group) => (
              <Box
                component="li"
                key={`${group.catalogue}/${group.rows[0]?.key}`}
                sx={{ borderTop: 1, borderColor: 'divider', pt: 2 }}
                data-testid={`catalogue-duplicate-${group.catalogue}`}
              >
                <Typography variant="overline" color="text.secondary" component="p" sx={{ lineHeight: 1.5 }}>
                  {t(`enums.sharedCatalogue.${group.catalogue}`)}
                </Typography>
                <Typography variant="subtitle1" component="h3" sx={{ overflowWrap: 'anywhere', mb: 1 }}>
                  {labelOf(group)}
                </Typography>
                <Box
                  component="ul"
                  sx={{
                    listStyle: 'none',
                    m: 0,
                    p: 0,
                    display: 'grid',
                    gridTemplateColumns: { xs: '1fr', md: '1fr 1fr' },
                    gap: 2,
                  }}
                >
                  {group.rows.map((row, index) => {
                    const differences = Object.entries(row.differences);
                    return (
                      <Box
                        component="li"
                        key={row.key}
                        sx={{ bgcolor: 'action.hover', borderRadius: 1, p: 1.5, minWidth: 0 }}
                        data-testid={`catalogue-duplicate-row-${row.key}`}
                      >
                        <Typography variant="body2" sx={{ fontWeight: 'fontWeightMedium' }}>
                          {entryName(row, index, t)}
                        </Typography>
                        {row.dependents !== null && (
                          <Typography variant="body2" color="text.secondary">
                            {t(`pages.catalogueDuplicates.dependents.${group.catalogue}`, { count: row.dependents })}
                          </Typography>
                        )}
                        {differences.length === 0 ? (
                          <Typography variant="body2" color="text.secondary">
                            {t('pages.catalogueDuplicates.noDifferences')}
                          </Typography>
                        ) : (
                          <Box component="dl" sx={{ my: 1 }}>
                            {differences.map(([field, value]) => (
                              <Box key={field} sx={{ mb: 0.5 }}>
                                <Typography component="dt" variant="caption" color="text.secondary">
                                  {fieldLabel(field, t)}
                                </Typography>
                                <Typography component="dd" variant="body2" sx={{ m: 0, overflowWrap: 'anywhere' }}>
                                  {valueText(field, value, t)}
                                </Typography>
                              </Box>
                            ))}
                          </Box>
                        )}
                        {group.resolved_by === 'rename' ? (
                          <Button
                            size="small"
                            startIcon={<EditIcon />}
                            onClick={() => {
                              setRenaming({ group, row, index });
                              setRenameOpen(true);
                            }}
                            aria-label={t('pages.catalogueDuplicates.rename.action', {
                              label: labelOf(group),
                              number: index + 1,
                            })}
                            sx={TOUCH_SX}
                            data-testid={`catalogue-rename-${row.key}`}
                          >
                            {t('pages.catalogueDuplicates.rename.button')}
                          </Button>
                        ) : (
                          <Button
                            size="small"
                            color="error"
                            startIcon={<DeleteIcon />}
                            onClick={() => {
                              setRemoving({ group, row, index });
                              setRemoveOpen(true);
                            }}
                            aria-label={t('pages.catalogueDuplicates.remove.action', {
                              label: labelOf(group),
                              number: index + 1,
                            })}
                            sx={TOUCH_SX}
                            data-testid={`catalogue-remove-${row.key}`}
                          >
                            {t('pages.catalogueDuplicates.remove.button')}
                          </Button>
                        )}
                      </Box>
                    );
                  })}
                </Box>
              </Box>
            ))}
          </Box>
        )}
      </CardContent>

      {renaming && (
        <CatalogueEntryRenameDialog
          key={renaming.row.key}
          open={renameOpen}
          catalogue={renaming.group.catalogue}
          row={renaming.row}
          number={renaming.index + 1}
          onClose={() => setRenameOpen(false)}
          onRenamed={() => resolved('pages.catalogueDuplicates.rename.done')}
          onGone={resolvedMeanwhile}
          onTaken={reload}
          onExited={() => {
            setRenaming(null);
            settleFocus();
          }}
        />
      )}
      <ConfirmDialog
        open={removeOpen}
        title={t('pages.catalogueDuplicates.remove.title')}
        message={
          removing
            ? `${t(`pages.catalogueDuplicates.remove.message.${removing.group.catalogue}`, {
                label: labelOf(removing.group),
                entry: entryName(removing.row, removing.index, t),
              })} ${t('pages.catalogueDuplicates.remove.stays', { count: removing.group.rows.length - 1 })}`
            : ''
        }
        confirmLabel={t('pages.catalogueDuplicates.remove.button')}
        destructive
        loading={busy}
        onConfirm={() => void confirmRemove()}
        onCancel={() => setRemoveOpen(false)}
        onExited={() => {
          // Not before: the button would be ready for a second click while the dialog fades out.
          setBusy(false);
          settleFocus();
        }}
      />
    </Card>
  );
}
