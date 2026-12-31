import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import DialogContent from '@mui/material/DialogContent';
import DialogTitle from '@mui/material/DialogTitle';
import Typography from '@mui/material/Typography';
import useMediaQuery from '@mui/material/useMediaQuery';
import { useTheme } from '@mui/material/styles';
import Form from '@/components/form/Form';
import FormActions from '@/components/form/FormActions';
import FormDialog from '@/components/form/FormDialog';
import FormTextField from '@/components/form/FormTextField';
import UnsavedChangesGuard from '@/components/form/UnsavedChangesGuard';
import { isApiError, isCatalogueEntryResolved } from '@/api/errors';
import { renameCatalogueEntry } from '@/api/endpoints/catalogueDuplicates';
import type { CatalogueDuplicateRow, SharedCatalogue } from '@/api/types';
import { useApiError } from '@/hooks/useApiError';
import { useDialogForm } from '@/hooks/useDialogForm';
import { useFormFieldViolations } from '@/hooks/useFieldViolations';

/** The refusal names the stored field; a substrate's name is its German one. */
const VIOLATIONS = {
  messageKeys: { DUPLICATE_ENTRY: 'pages.catalogueDuplicates.rename.taken' },
  fieldMap: { name_de: 'name' },
} as const;

/** `PhaseSequence`, `NutrientPlan` and the task models take 200 characters. */
const NAME_MAX = 200;

interface FormData {
  name: string;
}

interface CatalogueEntryRenameDialogProps {
  open: boolean;
  catalogue: SharedCatalogue;
  row: CatalogueDuplicateRow;
  /** Its place in the list, which is how the list calls it: the name is what all of them share. */
  number: number;
  onClose: () => void;
  onRenamed: () => void;
  /** The entry is not there any more. */
  onGone: () => void;
  /** Another entry has the new name; the dialog stays open. */
  onTaken: () => void;
  onExited: () => void;
}

/** How the backend compares names (`comparison_key`). */
const compared = (name: string) => name.normalize('NFC').trim().toLowerCase();

/** Gives one shared catalogue entry another name and changes nothing else (F-55). */
export default function CatalogueEntryRenameDialog({
  open,
  catalogue,
  row,
  number,
  onClose,
  onRenamed,
  onGone,
  onTaken,
  onExited,
}: CatalogueEntryRenameDialogProps) {
  const { t } = useTranslation();
  const theme = useTheme();
  const fullScreen = useMediaQuery(theme.breakpoints.down('sm'));
  const { handleError } = useApiError();
  const [saving, setSaving] = useState(false);

  const schema = useMemo(
    () =>
      z.object({
        name: z
          .string()
          .trim()
          .min(1, t('validation.required'))
          .max(NAME_MAX, t('pages.catalogueDuplicates.rename.tooLong', { max: NAME_MAX }))
          .refine((name) => compared(name) !== compared(row.name ?? ''), t('pages.catalogueDuplicates.rename.unchanged')),
      }),
    [row.name, t],
  );
  const {
    control,
    handleSubmit,
    reset,
    formState: { isDirty },
  } = useDialogForm<FormData>({ resolver: zodResolver(schema), defaultValues: { name: row.name ?? '' } });
  const applyFieldViolation = useFormFieldViolations(control, VIOLATIONS);

  const onSubmit = async (data: FormData) => {
    setSaving(true);
    try {
      await renameCatalogueEntry(catalogue, row.key, data.name);
      reset(data);
      onRenamed();
    } catch (err) {
      if (isCatalogueEntryResolved(err)) {
        onGone();
        return;
      }
      handleError(err, applyFieldViolation);
      if (isApiError(err) && err.statusCode === 409) onTaken();
    } finally {
      setSaving(false);
    }
  };

  return (
    <FormDialog
      control={control}
      open={open}
      slotProps={{ transition: { onExited } }}
      onClose={saving ? undefined : onClose}
      fullScreen={fullScreen}
      maxWidth="sm"
      fullWidth
      aria-labelledby="catalogue-rename-title"
      data-testid="catalogue-rename-dialog"
    >
      <UnsavedChangesGuard dirty={isDirty} />
      <DialogTitle id="catalogue-rename-title">
        {t('pages.catalogueDuplicates.rename.title', { number })}
      </DialogTitle>
      <DialogContent>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          {t('pages.catalogueDuplicates.rename.intro')}
        </Typography>
        <Form onSubmit={handleSubmit(onSubmit)}>
          <FormTextField
            name="name"
            control={control}
            label={t('pages.catalogueDuplicates.rename.name')}
            helperText={t(`pages.catalogueDuplicates.rename.${catalogue === 'substrates' ? 'helperGerman' : 'helper'}`)}
            required
            autoFocus
            disabled={saving}
          />
          <FormActions onCancel={onClose} loading={saving} saveLabel={t('pages.catalogueDuplicates.rename.submit')} />
        </Form>
      </DialogContent>
    </FormDialog>
  );
}
