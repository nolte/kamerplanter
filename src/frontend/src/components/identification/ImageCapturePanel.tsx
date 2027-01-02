import { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import Alert from '@mui/material/Alert';
import CircularProgress from '@mui/material/CircularProgress';
import Tooltip from '@mui/material/Tooltip';
import PhotoCameraIcon from '@mui/icons-material/PhotoCamera';
import CameraAltIcon from '@mui/icons-material/CameraAlt';
import UploadFileIcon from '@mui/icons-material/UploadFile';
import CloseIcon from '@mui/icons-material/Close';
import { visuallyHidden } from '@mui/utils';
import { useWebcamCapture } from '@/hooks/useWebcamCapture';
import { normalizeImage, type NormalizeImageOptions } from '@/utils/imageNormalization';
import type { ExperienceLevel } from '@/api/types';

interface ImageCapturePanelProps {
  /**
   * Called with the normalized (downscaled, EXIF-stripped JPEG) file and a
   * preview object URL once the user has captured/selected an image.
   */
  onImageReady: (file: File, previewUrl: string) => void;
  disabled?: boolean;
  /** Beginner gets a single prominent CTA; intermediate/expert see all paths. */
  level: ExperienceLevel;
  /**
   * Optional client-side normalization overrides. Defaults to the recognition
   * profile (max 1280px, q0.85). The gallery upload (REQ-034 §2.2) passes a
   * higher-resolution profile here.
   */
  normalizeOptions?: NormalizeImageOptions;
  /**
   * The beginner's photo tips are written for plant identification ("a single leaf or flower"); a caller whose photo
   * shows something else (a whole bed) turns them off. Default on.
   */
  photoTips?: boolean;
  /** A photo taken before the panel was there: it is prepared like one chosen here. */
  initialFile?: File;
}

/**
 * REQ-029 §4.1 / REQ-029-A §0.1.1 point 4 — three capture paths:
 *  (a) live webcam via getUserMedia (desktop/kiosk),
 *  (b) smartphone rear camera via <input capture="environment">,
 *  (c) file upload with drag & drop (desktop).
 *
 * All images are normalized client-side before they leave the component.
 *
 * Usability improvements over v1:
 * - Touch targets enforce minHeight 56px on mobile (UI-NFR-001 R-011)
 * - Photo-tips section helps casual users get better results
 * - aria-live region announces processing state to screen readers (UI-NFR-002 R-011)
 * - Dropzone hints include accepted formats (UI-NFR-008)
 * - Webcam cancel button has minimum touch target
 * - Webcam hint tooltip steers desktop vs. mobile usage
 */
export default function ImageCapturePanel({
  onImageReady,
  disabled = false,
  level,
  normalizeOptions,
  photoTips = true,
  initialFile,
}: ImageCapturePanelProps) {
  const { t } = useTranslation();
  const videoRef = useRef<HTMLVideoElement>(null);
  const webcam = useWebcamCapture(videoRef);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const cameraInputRef = useRef<HTMLInputElement>(null);
  const [processing, setProcessing] = useState(false);
  const [dragActive, setDragActive] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  /** The latest picture to be prepared: one that is replaced meanwhile, or ready after the panel is gone, counts no more. */
  const latest = useRef(0);
  const takenBefore = useRef<File | undefined>(undefined);
  useEffect(
    () => () => {
      latest.current += 1;
      // Mounted again (React.StrictMode), the panel has to prepare the picture it was given once more.
      takenBefore.current = undefined;
    },
    [],
  );
  const prepare = useCallback(
    async (take: () => Promise<File | null>, onPrepared?: () => void) => {
      latest.current += 1;
      const run = latest.current;
      setLocalError(null);
      setProcessing(true);
      try {
        const taken = await take();
        if (taken) {
          const { file, previewUrl } = await normalizeImage(taken, normalizeOptions);
          if (run !== latest.current) {
            URL.revokeObjectURL(previewUrl);
            return;
          }
          onPrepared?.();
          onImageReady(file, previewUrl);
        }
      } catch {
        if (run === latest.current) setLocalError(t('pages.plantIdentification.unsupportedFormat'));
      } finally {
        if (run === latest.current) setProcessing(false);
      }
    },
    [onImageReady, t, normalizeOptions],
  );
  const handleFile = useCallback(
    async (file: File | null | undefined) => {
      if (file) await prepare(() => Promise.resolve(file));
    },
    [prepare],
  );

  useEffect(() => {
    if (!initialFile || takenBefore.current === initialFile) return;
    takenBefore.current = initialFile;
    void handleFile(initialFile);
  }, [initialFile, handleFile]);

  const handleWebcamShot = useCallback(
    () => prepare(webcam.capture, webcam.stop),
    [prepare, webcam],
  );

  const handleDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      setDragActive(false);
      if (disabled) return;
      handleFile(e.dataTransfer.files?.[0]);
    },
    [disabled, handleFile],
  );

  // Stop the webcam if the panel is disabled mid-stream (e.g. dialog closing).
  useEffect(() => {
    if (disabled && webcam.isActive) webcam.stop();
  }, [disabled, webcam]);

  const webcamErrorKey = webcam.error
    ? `pages.plantIdentification.webcam.${webcam.error}`
    : null;

  return (
    <Box data-testid="image-capture-panel">
      {/* aria-live region: announces processing state to screen readers (UI-NFR-002 R-011).
          Uses MUI's visuallyHidden (real 1px values). NOTE: in the `sx` prop
          `width: 1` resolves to 100% (not 1px), so a hand-rolled visually-hidden
          box with `width: 1` would size to 100% and, being position:absolute,
          overflow its dialog and spawn spurious scroll bars. */}
      <Box aria-live="polite" aria-atomic="true" sx={visuallyHidden}>
        {processing ? t('pages.plantIdentification.processingImage') : ''}
      </Box>

      {/* Live webcam preview when active */}
      {webcam.isActive && (
        <Box sx={{ mb: 2 }}>
          {/* webcam-preview-hint is the visually hidden description for the video
              element — screen readers announce it via aria-describedby so the user
              understands what the live feed is showing (UI-NFR-002 R-012). */}
          <span id="webcam-preview-hint" style={visuallyHidden}>
            {t('pages.plantIdentification.webcam.livePreviewHint')}
          </span>
          <Box
            component="video"
            ref={videoRef}
            autoPlay
            playsInline
            muted
            aria-label={t('pages.plantIdentification.webcam.livePreview')}
            aria-describedby="webcam-preview-hint"
            sx={{
              width: '100%',
              maxHeight: 360,
              borderRadius: 1,
              bgcolor: 'common.black',
              objectFit: 'contain',
            }}
            data-testid="webcam-preview"
          />
          <Stack direction="row" spacing={1} sx={{ mt: 1 }}>
            <Button
              variant="contained"
              startIcon={<PhotoCameraIcon />}
              onClick={handleWebcamShot}
              disabled={disabled || processing}
              fullWidth
              data-testid="webcam-shoot"
              sx={{ minHeight: { xs: 56, sm: 44 } }}
            >
              {t('pages.plantIdentification.webcam.shoot')}
            </Button>
            <Button
              variant="outlined"
              color="inherit"
              startIcon={<CloseIcon />}
              onClick={webcam.stop}
              data-testid="webcam-cancel"
              aria-label={t('common.cancel')}
              sx={{ minHeight: { xs: 56, sm: 44 }, minWidth: { xs: 56, sm: 'auto' } }}
            >
              {t('common.cancel')}
            </Button>
          </Stack>
        </Box>
      )}

      {!webcam.isActive && (
        <>
          {/* Drop zone doubles as the primary file picker */}
          <Box
            onDragOver={(e) => {
              e.preventDefault();
              if (!disabled) setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={handleDrop}
            onClick={() => !disabled && fileInputRef.current?.click()}
            role="button"
            tabIndex={disabled ? -1 : 0}
            aria-label={t('pages.plantIdentification.uploadPhoto')}
            aria-disabled={disabled}
            onKeyDown={(e) => {
              if ((e.key === 'Enter' || e.key === ' ') && !disabled) {
                e.preventDefault();
                fileInputRef.current?.click();
              }
            }}
            data-testid="capture-dropzone"
            sx={{
              border: '2px dashed',
              borderColor: dragActive ? 'primary.main' : 'divider',
              borderRadius: 2,
              // Compact vertical padding on sm+ to reduce dialog height when
              // embedded inside a fixed-height Dialog (e.g. PestDetectionDialog).
              p: { xs: 3, sm: 3 },
              textAlign: 'center',
              cursor: disabled ? 'default' : 'pointer',
              bgcolor: dragActive ? 'action.hover' : 'transparent',
              transition: 'background-color 0.15s, border-color 0.15s',
              opacity: disabled ? 0.6 : 1,
              minHeight: { xs: 100, sm: 100 },
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            {processing ? (
              <CircularProgress size={28} data-testid="capture-processing" />
            ) : (
              <>
                <UploadFileIcon color="action" sx={{ fontSize: { xs: 40, sm: 36 }, mb: 1 }} />
                <Typography variant="body2" color="text.secondary">
                  {t('pages.plantIdentification.dropzoneHint')}
                </Typography>
                <Typography variant="caption" color="text.secondary" sx={{ mt: 0.5 }}>
                  {t('pages.plantIdentification.dropzoneHintFormats')}
                </Typography>
              </>
            )}
          </Box>

          {/* Photo tips (beginner only — keep advanced users uncluttered) */}
          {level === 'beginner' && photoTips && (
            <Box
              sx={{
                mt: 1.5,
                p: 1.5,
                borderRadius: 1,
                bgcolor: 'action.hover',
              }}
            >
              <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 600 }}>
                {t('pages.plantIdentification.photoTipTitle')}
              </Typography>
              <Box component="ul" sx={{ m: 0, mt: 0.5, pl: 2 }}>
                {(['photoTip1', 'photoTip2', 'photoTip3'] as const).map((key) => (
                  <Typography
                    key={key}
                    component="li"
                    variant="caption"
                    color="text.secondary"
                    sx={{ display: 'list-item' }}
                  >
                    {t(`pages.plantIdentification.${key}`)}
                  </Typography>
                ))}
              </Box>
            </Box>
          )}

          <Stack
            direction={{ xs: 'column', sm: 'row' }}
            spacing={1}
            useFlexGap
            sx={{ mt: 2 }}
          >
            {/* (b) Smartphone rear camera — always offered (mobile-first primary CTA).
                On xs: fullWidth (stacked). On sm+: flex:1 so all buttons share the
                row equally without each claiming 100% width (which would force them
                onto separate lines and inflate the dialog height). */}
            <Button
              component="label"
              variant={level === 'beginner' ? 'contained' : 'outlined'}
              startIcon={<PhotoCameraIcon />}
              disabled={disabled || processing}
              fullWidth
              data-testid="capture-mobile-camera"
              sx={{
                minHeight: { xs: 56, sm: 44 },
                flex: { sm: 1 },
                // fullWidth sets width:100%; override on sm+ so flex:1 can work
                width: { sm: 'auto' },
              }}
            >
              {t('pages.plantIdentification.takePhoto')}
              <input
                ref={cameraInputRef}
                type="file"
                accept="image/*"
                capture="environment"
                hidden
                onChange={(e) => handleFile(e.target.files?.[0])}
                data-testid="capture-camera-input"
              />
            </Button>

            {/* (a) Desktop webcam — only when supported; tooltip steers mobile users away */}
            {webcam.isSupported && (
              <Tooltip title={t('pages.plantIdentification.webcamHint')} placement="top">
                {/* span wrapper needed because Tooltip requires a single forwardRef
                    child; display:flex keeps the Button inside filling the span. */}
                <span style={{ display: 'flex', flex: 1 }}>
                  <Button
                    variant="outlined"
                    startIcon={<CameraAltIcon />}
                    onClick={webcam.start}
                    disabled={disabled || processing || webcam.isStarting}
                    fullWidth
                    data-testid="capture-webcam-start"
                    sx={{
                      minHeight: { xs: 56, sm: 44 },
                      flex: { sm: 1 },
                      width: { sm: 'auto' },
                    }}
                  >
                    {t('pages.plantIdentification.webcam.start')}
                  </Button>
                </span>
              </Tooltip>
            )}

            {/* (c) Explicit file upload button */}
            <Button
              component="label"
              variant="outlined"
              startIcon={<UploadFileIcon />}
              disabled={disabled || processing}
              fullWidth
              data-testid="capture-upload"
              sx={{
                minHeight: { xs: 56, sm: 44 },
                flex: { sm: 1 },
                width: { sm: 'auto' },
              }}
            >
              {t('pages.plantIdentification.uploadPhoto')}
              <input
                ref={fileInputRef}
                type="file"
                accept="image/jpeg,image/png,image/webp"
                hidden
                onChange={(e) => handleFile(e.target.files?.[0])}
                data-testid="capture-file-input"
              />
            </Button>
          </Stack>
        </>
      )}

      {webcamErrorKey && (
        <Alert severity="warning" sx={{ mt: 2 }} data-testid="webcam-error">
          {t(webcamErrorKey)}
        </Alert>
      )}
      {localError && (
        <Alert severity="error" sx={{ mt: 2 }} data-testid="capture-error">
          {localError}
        </Alert>
      )}
    </Box>
  );
}
