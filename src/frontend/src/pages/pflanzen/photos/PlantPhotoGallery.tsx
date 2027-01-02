import { useCallback, useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardActionArea from '@mui/material/CardActionArea';
import Chip from '@mui/material/Chip';
import Divider from '@mui/material/Divider';
import IconButton from '@mui/material/IconButton';
import Tooltip from '@mui/material/Tooltip';
import Typography from '@mui/material/Typography';
import { visuallyHidden } from '@mui/utils';
import AddPhotoAlternateIcon from '@mui/icons-material/AddPhotoAlternate';
import StarIcon from '@mui/icons-material/Star';
import StarBorderIcon from '@mui/icons-material/StarBorder';
import DeleteIcon from '@mui/icons-material/Delete';
import EditIcon from '@mui/icons-material/Edit';
import FactCheckIcon from '@mui/icons-material/FactCheck';
import { formatDate } from '@/utils/formatting';
import AuthImage from '@/components/common/AuthImage';
import EmptyState from '@/components/common/EmptyState';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import ErrorDisplay from '@/components/common/ErrorDisplay';
import ConfirmDialog from '@/components/common/ConfirmDialog';
import { isApiError, errorKey } from '@/api/errors';
import { useNotification } from '@/hooks/useNotification';
import { useApiError } from '@/hooks/useApiError';
import { useTenantPermissions } from '@/hooks/useTenantPermissions';
import { useSpeciesReferenceImages } from '@/hooks/useSpeciesReferenceImages';
import ReferenceImageGrid from '@/components/common/ReferenceImageGrid';
import {
  listPlantPhotos,
  setCoverPhoto,
  deletePlantPhoto,
  type PlantPhoto,
  type UploadedPlantPhoto,
} from '@/api/endpoints/plantPhotos';
import PlantPhotoUploadDialog from '@/components/photos/PlantPhotoUploadDialog';
import ProfilePhotoNotice from '../profile/ProfilePhotoNotice';
import { usePhotoOnProfile } from '../profile/usePhotoOnProfile';
import PlantPhotoLightbox from './PlantPhotoLightbox';
import PlantPhotoEditDialog from './PlantPhotoEditDialog';
import PlantPhotoAssessDialog from './PlantPhotoAssessDialog';
import QualityRatingBadge from './QualityRatingBadge';

interface PlantPhotoGalleryProps {
  plantInstanceKey: string;
  /** Disable write actions when the instance is removed/read-only. */
  readOnly?: boolean;
  /** Notify the parent page when the cover photo may have changed (info-tab preview). */
  onCoverChange?: () => void;
  /**
   * Species of this instance. When set, the external CC-BY/CC0 reference images
   * of that species are shown read-only in a separate section below the user's
   * own photos. No request is made when omitted.
   */
  speciesKey?: string | null;
  /** Scientific name of the species — used for reference-image alt/aria labels. */
  scientificName?: string;
}

/**
 * REQ-034 §2.3 — the "Photos" gallery tab of a plant instance.
 *
 * Renders a thumbnail grid from the medium (512px) renditions only (AC-02); the
 * original is loaded exclusively in the lightbox. Upload reuses the recognition
 * capture flow; each photo can be set as cover or deleted (with confirmation).
 * Write actions are hidden for viewers (AC-13) — the backend additionally
 * enforces a 403. Deleting is narrower still: it is offered to a `lead` only,
 * matching the backend's `Action.DELETE` grant (#1425).
 */
export default function PlantPhotoGallery({
  plantInstanceKey,
  readOnly = false,
  onCoverChange,
  speciesKey,
  scientificName,
}: PlantPhotoGalleryProps) {
  const { t } = useTranslation();
  const notification = useNotification();
  const { handleError } = useApiError();
  const { canEdit, canDelete } = useTenantPermissions();
  const canWrite = canEdit && !readOnly;
  // Deleting is *not* the same question as editing: the backend gates
  // `DELETE /photos/{id}` on `Action.DELETE`, granted to a `lead` alone — the
  // REQ-024 §1a.1 / REQ-049 §2.3 irreversibility boundary. Upload, cover, assess
  // and edit are `CREATE`/`UPDATE` and stay open to a grower. Deriving all five
  // controls from `canWrite` offered a grower a button that could only answer
  // 403 (#1425); the role rule itself stays in `useTenantPermissions`.
  const canDeletePhoto = canDelete && !readOnly;

  // External CC-BY/CC0 example images of the species (read-only, own section).
  // Only fetched when the instance has an assigned species; an empty result
  // (species without images / inference-service down) hides the section.
  const { images: referenceImages, loading: referenceImagesLoading } =
    useSpeciesReferenceImages(speciesKey);

  const [photos, setPhotos] = useState<PlantPhoto[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [lightboxPhoto, setLightboxPhoto] = useState<PlantPhoto | null>(null);
  const [editTarget, setEditTarget] = useState<PlantPhoto | null>(null);
  const [assessTarget, setAssessTarget] = useState<PlantPhoto | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<PlantPhoto | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await listPlantPhotos(plantInstanceKey);
      setPhotos(result.photos);
    } catch (err) {
      setError(errorKey(err, 'errors.loadFailed'));
    } finally {
      setLoading(false);
    }
  }, [plantInstanceKey]);

  useEffect(() => {
    load();
  }, [load]);

  const onProfile = usePhotoOnProfile(plantInstanceKey);
  const { report } = onProfile;
  const handleUploaded = useCallback(
    (photo?: UploadedPlantPhoto) => {
      load();
      onCoverChange?.();
      if (photo) void report(photo);
    },
    [load, onCoverChange, report],
  );

  const handleSetCover = useCallback(
    async (photo: PlantPhoto) => {
      setBusyId(photo.attachment_id);
      try {
        const result = await setCoverPhoto(plantInstanceKey, photo.attachment_id);
        setPhotos(result.photos);
        notification.success(t('pages.plantPhotos.coverSet'));
        onCoverChange?.();
      } catch (err) {
        handleError(err);
      } finally {
        setBusyId(null);
      }
    },
    [plantInstanceKey, notification, handleError, t, onCoverChange],
  );

  const handleMetadataSaved = useCallback(
    (updated: PlantPhoto) => {
      // Patch the edited photo in place — caption/taken_on do not affect order
      // or cover, so a full reload is unnecessary.
      setPhotos((prev) =>
        prev.map((p) => (p.attachment_id === updated.attachment_id ? { ...p, ...updated } : p)),
      );
      // Keep an open lightbox in sync with the freshly saved metadata.
      setLightboxPhoto((prev) =>
        prev && prev.attachment_id === updated.attachment_id ? { ...prev, ...updated } : prev,
      );
      notification.success(t('pages.plantPhotos.metadataSaved'));
    },
    [notification, t],
  );

  const handleAssessed = useCallback((updated: PlantPhoto) => {
    // Patch the assessed photo in place — the quality verdict does not affect
    // order or cover, so a full reload is unnecessary. Keep an open lightbox in
    // sync as well so the freshly persisted badge shows immediately.
    setPhotos((prev) =>
      prev.map((p) => (p.attachment_id === updated.attachment_id ? { ...p, ...updated } : p)),
    );
    setLightboxPhoto((prev) =>
      prev && prev.attachment_id === updated.attachment_id ? { ...prev, ...updated } : prev,
    );
    setAssessTarget((prev) =>
      prev && prev.attachment_id === updated.attachment_id ? { ...prev, ...updated } : prev,
    );
  }, []);

  const handleConfirmDelete = useCallback(async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await deletePlantPhoto(plantInstanceKey, deleteTarget.attachment_id);
      notification.success(t('pages.plantPhotos.deleted'));
      setDeleteTarget(null);
      await load();
      onCoverChange?.();
    } catch (err) {
      // Residual path: a stale client (or a role changed mid-session) can still
      // reach the refusal. Name the role that may delete instead of the generic
      // "no permission for this action" — the control is gone, the explanation
      // must say why it would have been refused.
      if (isApiError(err) && err.statusCode === 403) {
        notification.error(t('pages.plantPhotos.deleteForbidden'));
      } else {
        handleError(err);
      }
      // Close like every other delete-confirm flow in the app (e.g.
      // LocationDetailPage/SiteDetailPage/TaskDetailPage/PlantingRunDetailPage):
      // the error is already surfaced as a snackbar above, so leaving the modal
      // open adds a second, redundant "close" click on top of an action the
      // user cannot retry into success.
      setDeleteTarget(null);
    } finally {
      setDeleting(false);
    }
  }, [deleteTarget, plantInstanceKey, notification, handleError, t, load, onCoverChange]);

  // Stable computed value — useMemo obligation per FRONTEND.md hook conventions.
  const emptyDescription = useMemo(
    () =>
      canWrite
        ? t('pages.plantPhotos.emptyDescriptionWrite')
        : t('pages.plantPhotos.emptyDescriptionRead'),
    [canWrite, t],
  );

  // There before the gallery is read again after an upload: only then is it read out.
  const profileNotice = <ProfilePhotoNotice state={onProfile} />;
  if (loading || error)
    return (
      <>
        {profileNotice}
        {error ? <ErrorDisplay error={error} onRetry={load} /> : <LoadingSkeleton variant="card" />}
      </>
    );

  return (
    <>
    {profileNotice}
    <Box data-testid="plant-photo-gallery">
      {/* Section heading + intro (UI-NFR-008 R-038) */}
      <Box
        sx={{
          display: 'flex',
          alignItems: { xs: 'flex-start', sm: 'center' },
          justifyContent: 'space-between',
          gap: 2,
          mb: 2,
          flexWrap: 'wrap',
        }}
      >
        <Box>
          <Typography
            component="h2"
            variant="subtitle1"
            sx={{ fontWeight: 600 }}
            data-testid="own-photos-section-title"
          >
            {t('pages.plantPhotos.ownSectionTitle')}
          </Typography>
          <Typography variant="body2" color="text.secondary">
            {t('pages.plantPhotos.intro')}
          </Typography>
        </Box>
        {canWrite && (
          <Button
            variant="contained"
            startIcon={<AddPhotoAlternateIcon />}
            onClick={() => setUploadOpen(true)}
            data-testid="plant-photo-add-button"
            /* Minimum 44×44 touch target (UI-NFR-001 R-008) — contained Button
               height is 36px by default; sx padding compensates on mobile. */
            sx={{ minHeight: 44, px: { xs: 2.5, sm: 2 } }}
          >
            {t('pages.plantPhotos.addPhoto')}
          </Button>
        )}
      </Box>

      {photos.length === 0 ? (
        <EmptyState
          message={t('pages.plantPhotos.emptyTitle')}
          description={emptyDescription}
          actionLabel={canWrite ? t('pages.plantPhotos.addPhotoFirst') : undefined}
          onAction={canWrite ? () => setUploadOpen(true) : undefined}
        />
      ) : (
        <Box
          sx={{
            display: 'grid',
            // Mobile-first: 2 columns on xs, 3 on sm, 4 on md, 5 on lg (UI-NFR-001)
            gridTemplateColumns: {
              xs: 'repeat(2, 1fr)',
              sm: 'repeat(3, 1fr)',
              md: 'repeat(4, 1fr)',
              lg: 'repeat(5, 1fr)',
            },
            gap: { xs: 1, sm: 1.5, md: 2 },
          }}
        >
          {photos.map((photo) => {
            const thumb = photo.thumbnail_uris?.medium ?? photo.uri;
            const isBusy = busyId === photo.attachment_id;
            // Display date: explicit capture date, else the upload date (§2.1).
            const displayDate = formatDate(photo.taken_on ?? photo.created_at);
            return (
              <Card
                key={photo.attachment_id}
                sx={{ position: 'relative' }}
                data-testid="plant-photo-item"
              >
                <CardActionArea
                  onClick={() => setLightboxPhoto(photo)}
                  aria-label={t('pages.plantPhotos.openPhoto')}
                  data-testid="plant-photo-thumb"
                  /* Keyboard: Enter/Space activates — CardActionArea handles this. */
                >
                  {/* Authenticated blob fetch — a native <img src> cannot send the
                      JWT Bearer header the attachment endpoint requires (AC-02:
                      grid loads the medium rendition only, never the original). */}
                  <AuthImage
                    uri={thumb}
                    alt={t('pages.plantPhotos.thumbAlt')}
                    sx={{
                      width: '100%',
                      aspectRatio: '1 / 1',
                      bgcolor: 'action.hover',
                    }}
                    data-testid="plant-photo-image"
                  />
                </CardActionArea>

                {photo.is_cover && (
                  <Chip
                    icon={<StarIcon />}
                    label={t('pages.plantPhotos.cover')}
                    color="primary"
                    size="small"
                    sx={{
                      position: 'absolute',
                      top: 6,
                      left: 6,
                      // Ensure badge text never overflows narrow cards
                      maxWidth: 'calc(100% - 12px)',
                    }}
                    data-testid="plant-photo-cover-badge"
                  />
                )}

                {/* Persisted quality verdict (REQ-034 §4a.2) — visible to
                    everyone incl. viewers (icon-only to stay compact). */}
                {photo.quality_assessment && (
                  <Box
                    sx={{ position: 'absolute', top: 6, right: 6 }}
                    data-testid="plant-photo-quality-badge"
                  >
                    <QualityRatingBadge rating={photo.quality_assessment.rating} iconOnly />
                  </Box>
                )}

                {canWrite && (
                  <Box
                    sx={{
                      position: 'absolute',
                      bottom: 0,
                      right: 0,
                      left: 0,
                      display: 'flex',
                      justifyContent: 'flex-end',
                      gap: 0.25,
                      // Semi-transparent bar — always visible on touch devices,
                      // fades slightly on desktop hover for a cleaner look.
                      bgcolor: 'rgba(0, 0, 0, 0.50)',
                      borderBottomLeftRadius: 'inherit',
                      borderBottomRightRadius: 'inherit',
                      px: 0.5,
                      py: 0.25,
                    }}
                  >
                    {!photo.is_cover && (
                      <Tooltip title={t('pages.plantPhotos.setCover')}>
                        <span>
                          <IconButton
                            /* 40×40 effective touch target inside the 48px bar */
                            size="medium"
                            onClick={(e) => {
                              e.stopPropagation();
                              handleSetCover(photo);
                            }}
                            disabled={isBusy}
                            aria-label={t('pages.plantPhotos.setCover')}
                            sx={{ color: 'common.white', p: 0.75 }}
                            data-testid="plant-photo-set-cover"
                          >
                            <StarBorderIcon />
                          </IconButton>
                        </span>
                      </Tooltip>
                    )}
                    <Tooltip title={t('pages.plantPhotos.quality.checkQuality')}>
                      <span>
                        <IconButton
                          size="medium"
                          onClick={(e) => {
                            e.stopPropagation();
                            setAssessTarget(photo);
                          }}
                          disabled={isBusy}
                          aria-label={t('pages.plantPhotos.quality.checkQuality')}
                          sx={{ color: 'common.white', p: 0.75 }}
                          data-testid="plant-photo-assess"
                        >
                          <FactCheckIcon />
                        </IconButton>
                      </span>
                    </Tooltip>
                    <Tooltip title={t('pages.plantPhotos.editPhoto')}>
                      <span>
                        <IconButton
                          size="medium"
                          onClick={(e) => {
                            e.stopPropagation();
                            setEditTarget(photo);
                          }}
                          disabled={isBusy}
                          aria-label={t('pages.plantPhotos.editPhoto')}
                          sx={{ color: 'common.white', p: 0.75 }}
                          data-testid="plant-photo-edit"
                        >
                          <EditIcon />
                        </IconButton>
                      </span>
                    </Tooltip>
                    {/* Lead only — see `canDeletePhoto` above (#1425). */}
                    {canDeletePhoto && (
                      <Tooltip title={t('pages.plantPhotos.deletePhoto')}>
                        <span>
                          <IconButton
                            size="medium"
                            onClick={(e) => {
                              e.stopPropagation();
                              setDeleteTarget(photo);
                            }}
                            disabled={isBusy}
                            aria-label={t('pages.plantPhotos.deletePhoto')}
                            sx={{ color: 'common.white', p: 0.75 }}
                            data-testid="plant-photo-delete"
                          >
                            <DeleteIcon />
                          </IconButton>
                        </span>
                      </Tooltip>
                    )}
                  </Box>
                )}

                {/* Metadata under the thumbnail: capture date + 1-line caption
                    preview (§2.1). Always rendered (read-only for viewers). */}
                <Box sx={{ px: 1, py: 0.75 }} data-testid="plant-photo-meta">
                  <Typography
                    variant="caption"
                    color="text.secondary"
                    sx={{ display: 'block' }}
                    data-testid="plant-photo-date"
                  >
                    {displayDate}
                  </Typography>
                  {photo.caption && (
                    <Typography
                      variant="body2"
                      sx={{
                        // 1-line truncation — full text lives in the lightbox.
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                        whiteSpace: 'nowrap',
                      }}
                      title={photo.caption}
                      data-testid="plant-photo-caption"
                    >
                      {photo.caption}
                    </Typography>
                  )}
                </Box>
              </Card>
            );
          })}
        </Box>
      )}

      {/* aria-live region: the reference-images section below appears
          asynchronously after the (already-rendered) own-photos grid, so
          screen-reader users get no other cue that new content just showed up.
          Announce it once loading finishes and images are actually available
          (UI-NFR-002 R-011). Visually hidden — no layout impact. */}
      {!referenceImagesLoading && referenceImages.length > 0 && (
        <Box aria-live="polite" aria-atomic="true" sx={visuallyHidden}>
          {t('pages.plantPhotos.referenceSectionAnnounced')}
        </Box>
      )}

      {/* Reference images of the species (REQ-029-A) — read-only, clearly
          separated from the user's own photos. Hidden entirely when the species
          has no images or the inference-service is unreachable (empty list). */}
      {referenceImages.length > 0 && (
        <Box sx={{ mt: 4 }} data-testid="reference-images-section">
          <Divider sx={{ mb: 3 }} />
          <Typography
            component="h2"
            variant="subtitle1"
            sx={{ fontWeight: 600 }}
            data-testid="reference-images-section-title"
          >
            {t('pages.plantPhotos.referenceSectionTitle')}
          </Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            {t('pages.plantPhotos.referenceIntro')}
          </Typography>
          <ReferenceImageGrid
            images={referenceImages}
            scientificName={scientificName}
            ariaLabel={t('pages.plantPhotos.referenceSectionTitle')}
          />
        </Box>
      )}

      <PlantPhotoUploadDialog
        open={uploadOpen}
        plantInstanceKey={plantInstanceKey}
        onClose={() => setUploadOpen(false)}
        onUploaded={handleUploaded}
      />
      <PlantPhotoLightbox
        photo={lightboxPhoto}
        onClose={() => setLightboxPhoto(null)}
        canWrite={canWrite}
        canDelete={canDeletePhoto}
        onSetCover={handleSetCover}
        onEdit={(photo) => setEditTarget(photo)}
        onAssess={(photo) => setAssessTarget(photo)}
        onDelete={(photo) => setDeleteTarget(photo)}
      />
      <PlantPhotoEditDialog
        photo={editTarget}
        plantInstanceKey={plantInstanceKey}
        onClose={() => setEditTarget(null)}
        onSaved={handleMetadataSaved}
      />
      <PlantPhotoAssessDialog
        photo={assessTarget}
        plantInstanceKey={plantInstanceKey}
        onClose={() => setAssessTarget(null)}
        onAssessed={handleAssessed}
      />
      <ConfirmDialog
        open={deleteTarget !== null}
        title={t('pages.plantPhotos.deleteTitle')}
        message={t('pages.plantPhotos.deleteConfirm')}
        confirmLabel={t('common.delete')}
        destructive
        loading={deleting}
        onConfirm={handleConfirmDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </Box>
    </>
  );
}
