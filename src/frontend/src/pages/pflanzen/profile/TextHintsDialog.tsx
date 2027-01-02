import { useId, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Dialog from '@mui/material/Dialog';
import DialogActions from '@mui/material/DialogActions';
import DialogContent from '@mui/material/DialogContent';
import DialogContentText from '@mui/material/DialogContentText';
import DialogTitle from '@mui/material/DialogTitle';
import type { ConfirmedTextHint } from '@/api/types';

interface TextHintsDialogProps {
  hints: ConfirmedTextHint[] | null;
  onKeep: () => void;
  onChange: () => void;
}

const KNOWN_FIELDS = new Set([
  'display_name',
  'bio',
  'ambience_text',
  'origin_text',
  'location_label',
  'scientific_name',
  'common_name',
  'cultivar',
  // Of an event in the timeline.
  'title',
  'caption',
  'pest_name',
  'label',
]);

/** i18n key of a field the server names; links are numbered (`links.0.label`). */
export function textFieldKey(field: string): string {
  const name = field.startsWith('links') ? 'links' : KNOWN_FIELDS.has(field) ? field : 'text';
  return `pages.plantIdentity.fields.${name}`;
}

/** All findings at once, so that nobody is asked five times (PS-SOC-072). */
export default function TextHintsDialog({ hints, onKeep, onChange }: TextHintsDialogProps) {
  const { t } = useTranslation();
  const titleId = useId();
  const textId = useId();
  // The closing dialog still shows what it asked about.
  const [shown, setShown] = useState<ConfirmedTextHint[]>([]);
  if (hints !== null && hints !== shown) setShown(hints);

  return (
    <Dialog
      open={hints !== null}
      onClose={onChange}
      maxWidth="sm"
      fullWidth
      aria-labelledby={titleId}
      aria-describedby={textId}
      data-testid="identity-hints-dialog"
    >
      <DialogTitle id={titleId}>{t('pages.plantIdentity.hints.title')}</DialogTitle>
      <DialogContent id={textId}>
        <DialogContentText>{t('pages.plantIdentity.hints.intro')}</DialogContentText>
        <Box component="ul" sx={{ pl: 3, mb: 0 }}>
          {shown.map((finding) => (
            <li key={`${finding.field} ${finding.hint}`}>
              {t('pages.plantIdentity.hints.entry', {
                field: t(textFieldKey(finding.field)),
                hint: t(`pages.plantIdentity.hints.${finding.hint}`),
              })}
            </li>
          ))}
        </Box>
      </DialogContent>
      <DialogActions sx={{ flexWrap: 'wrap', gap: 1 }}>
        <Button onClick={onKeep} sx={{ minHeight: 44 }} data-testid="identity-hints-keep">
          {t('pages.plantIdentity.hints.keep')}
        </Button>
        <Button
          variant="contained"
          onClick={onChange}
          autoFocus
          sx={{ minHeight: 44 }}
          data-testid="identity-hints-change"
        >
          {t('pages.plantIdentity.hints.change')}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
