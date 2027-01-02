import { useCallback, useEffect, useId, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Typography from '@mui/material/Typography';
import AddAPhotoIcon from '@mui/icons-material/AddAPhoto';
import { visuallyHidden } from '@mui/utils';
import { getPlantIdentity, previewPlantIdentity } from '@/api/endpoints/plantIdentity';
import { uploadPlantPhoto, type UploadedPlantPhoto } from '@/api/endpoints/plantPhotos';
import type { PlantIdentity } from '@/api/types';
import PlantPhotoUploadDialog from '@/components/photos/PlantPhotoUploadDialog';
import { canBuffer, sendOrBuffer } from '@/features/gardenPlanner/offline/bufferedWrite';
import {
  isQueueFull,
  preloadWriteQueue,
  QUEUE_CAPACITY,
} from '@/features/gardenPlanner/offline/queue';
import {
  photoAsSent,
  photoForQueue,
  withGenericName,
} from '@/features/gardenPlanner/offline/queuedPhoto';
import { PHOTO_SEND_TIMEOUT_MS } from '@/features/gardenPlanner/offline/sync';
import { useCacheScope } from '@/features/gardenPlanner/offline/useCacheScope';
import { useNotification } from '@/hooks/useNotification';
import { useOnlineStatus } from '@/hooks/useOnlineStatus';
import ProfilePhotoNotice from './ProfilePhotoNotice';
import { usePhotoOnProfile } from './usePhotoOnProfile';
import { useProfilePart } from './useProfilePart';

const TEXTS = 'pages.plantIdentity.photo';

interface PhotoToProfileProps {
  plantInstanceKey: string;
  /** The gallery and the cover have a new photo. */
  onUploaded: () => void;
}

/**
 * PS-UX-031 (F-45) — „Foto zum Profil“: camera, a look at the photo, „Zeigen“. Only for a plant that has a profile.
 *
 * Without a connection the photo waits on the device like one of the garden plan (REQ-052 §8.2). What is then sent is
 * the photo alone: whether it appears is up to the settings of the profile.
 */
export default function PhotoToProfile({ plantInstanceKey, onUploaded }: PhotoToProfileProps) {
  const readIdentity = useCallback(
    (signal: AbortSignal) => getPlantIdentity(plantInstanceKey, signal),
    [plantInstanceKey],
  );
  const { data: identity } = useProfilePart(readIdentity);
  return identity ? <Capture identity={identity} onUploaded={onUploaded} /> : null;
}

function Capture({ identity, onUploaded }: { identity: PlantIdentity; onUploaded: () => void }) {
  const { t } = useTranslation();
  const notification = useNotification();
  const online = useOnlineStatus();
  const scope = useCacheScope();
  const hintId = useId();
  const plantInstanceKey = identity.plant_instance_key;
  const name = identity.display_name;
  const seenBy = identity.status === 'active' ? identity.effective_visibility : 'resting';
  const cameraRef = useRef<HTMLInputElement>(null);
  const [photo, setPhoto] = useState<File | null>(null);
  const sent = useRef<UploadedPlantPhoto | null>(null);
  const onProfile = usePhotoOnProfile(plantInstanceKey);

  // Offline, a part of the app that was never loaded cannot be fetched any more.
  const buffers = canBuffer(scope);
  useEffect(() => {
    if (buffers && online) void preloadWriteQueue();
  }, [buffers, online]);

  const readAltText = useCallback(
    async (signal: AbortSignal) => {
      const { photo_alt_text } = await previewPlantIdentity(
        plantInstanceKey,
        'unlisted',
        undefined,
        signal,
      );
      return photo_alt_text;
    },
    [plantInstanceKey],
  );
  const { data: altText } = useProfilePart(readAltText, { enabled: photo !== null });

  const upload = async (file: File) => {
    const named = withGenericName(file);
    const outcome = await sendOrBuffer(
      // No bed: the plant is what the photo belongs to, and what the list of waiting entries names.
      { scope, online, bedKey: '', bedName: name },
      async (wasSent) => ({
        kind: 'plantPhoto',
        plantKey: plantInstanceKey,
        plantName: name,
        photo: await (wasSent ? photoAsSent(named) : photoForQueue(file)),
      }),
      (id) => uploadPlantPhoto(plantInstanceKey, named, id, { timeout: PHOTO_SEND_TIMEOUT_MS }),
    );
    sent.current = outcome.status === 'sent' ? outcome.result : null;
  };
  const finish = () => {
    if (sent.current === null) {
      notification.info(t(`${TEXTS}.queued`));
      return;
    }
    onUploaded();
    void onProfile.report(sent.current, { release: true });
  };

  return (
    <Box sx={{ mb: 2 }}>
      <Button
        variant="outlined"
        startIcon={<AddAPhotoIcon />}
        onClick={() => cameraRef.current?.click()}
        aria-describedby={hintId}
        sx={{ minHeight: 48 }}
        data-testid="photo-to-profile"
      >
        {t(`${TEXTS}.action`)}
      </Button>
      <Typography id={hintId} variant="body2" color="text.secondary" sx={{ mt: 0.5, mb: 1 }}>
        {t(`${TEXTS}.actionHelp`, { name })}
      </Typography>
      <Box
        component="input"
        ref={cameraRef}
        type="file"
        accept="image/*"
        capture="environment"
        tabIndex={-1}
        aria-hidden
        onChange={(event) => {
          setPhoto(event.target.files?.[0] ?? null);
          // The same picture can be chosen once more.
          event.target.value = '';
        }}
        sx={visuallyHidden}
        data-testid="photo-to-profile-camera"
      />
      <ProfilePhotoNotice state={onProfile} />
      <PlantPhotoUploadDialog
        open={photo !== null}
        initialFile={photo ?? undefined}
        upload={upload}
        title={t(`${TEXTS}.action`)}
        confirmLabel={t(`${TEXTS}.show`)}
        photoTips={false}
        errorMessage={(error) =>
          isQueueFull(error)
            ? t('pages.gardenPlan.field.buffer.full', { max: QUEUE_CAPACITY })
            : null
        }
        onClose={() => setPhoto(null)}
        onUploaded={finish}
      >
        <Typography variant="body2" data-testid="photo-seen-by">
          {t(`${TEXTS}.before.${seenBy}`)}
          {seenBy !== 'resting' && ` ${t(`${TEXTS}.before.check`)}`}
        </Typography>
        {altText && (
          <Typography
            variant="body2"
            color="text.secondary"
            sx={{ mt: 1 }}
            data-testid="photo-alt-text"
          >
            {t(`${TEXTS}.altText`, { text: altText })}
          </Typography>
        )}
      </PlantPhotoUploadDialog>
    </Box>
  );
}
