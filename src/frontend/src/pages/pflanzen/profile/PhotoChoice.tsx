import { useId, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import ButtonBase from '@mui/material/ButtonBase';
import Typography from '@mui/material/Typography';
import HideImageOutlinedIcon from '@mui/icons-material/HideImageOutlined';
import AuthImage from '@/components/common/AuthImage';
import { attachmentUri } from '@/api/endpoints/attachments';

interface PhotoChoiceProps {
  label: string;
  help: string;
  /** Attachment ids. One that is chosen but not among them, from the diary for example, is offered too. */
  photos: string[];
  value: string | null;
  onChange: (attachmentId: string | null) => void;
  'data-testid': string;
}

/** One picture of the plant, or none. */
export default function PhotoChoice({
  label,
  help,
  photos,
  value,
  onChange,
  'data-testid': testId,
}: PhotoChoiceProps) {
  const { t } = useTranslation();
  const labelId = useId();
  const helpId = useId();
  const offered = value !== null && !photos.includes(value) ? [value, ...photos] : photos;

  const option = (id: string | null, name: string, picture: ReactNode) => (
    <ButtonBase
      key={id ?? 'none'}
      aria-pressed={value === id}
      aria-label={name}
      onClick={() => onChange(id)}
      sx={{
        width: 72,
        height: 72,
        flexShrink: 0,
        borderRadius: 1,
        overflow: 'hidden',
        bgcolor: 'action.hover',
        outline: value === id ? 3 : 0,
        outlineStyle: 'solid',
        outlineColor: 'primary.main',
        outlineOffset: 2,
        '&.Mui-focusVisible': { outline: 3, outlineStyle: 'dashed', outlineColor: 'text.primary' },
      }}
      data-testid={`${testId}-option`}
    >
      {picture}
    </ButtonBase>
  );

  return (
    <Box
      role="group"
      aria-labelledby={labelId}
      aria-describedby={helpId}
      sx={{ mb: 2 }}
      data-testid={testId}
    >
      <Typography id={labelId} sx={{ fontWeight: 600 }}>
        {label}
      </Typography>
      <Typography id={helpId} variant="body2" color="text.secondary">
        {help}
      </Typography>
      <Box
        sx={{
          display: 'flex',
          flexWrap: 'wrap',
          gap: 1.5,
          p: 0.75,
          maxHeight: 190,
          overflowY: 'auto',
        }}
      >
        {option(
          null,
          t('pages.plantIdentity.edit.noPicture'),
          <HideImageOutlinedIcon aria-hidden />,
        )}
        {offered.map((id, index) =>
          option(
            id,
            t('pages.plantIdentity.edit.pictureOption', { number: index + 1 }),
            <AuthImage uri={attachmentUri(id, 128)} alt="" width={72} height={72} />,
          ),
        )}
      </Box>
    </Box>
  );
}
