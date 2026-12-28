/**
 * "Add with dimensions" (REQ-053 GP-UX-046, WP 2.6): type, shape, size, position and rotation typed
 * in - the keyboard and touch alternative to drawing, and the place where a new area, bed or object gets
 * its type (the area since GP-UX-071, #2913: its non-pointer path). The result goes through the same live validation as a drawn shape; a refusal is
 * explained inside the dialog and nothing is created. A reference-object distance ("2 m from the
 * fence") is not part of this version.
 */
import { lazy, Suspense, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Dialog from '@mui/material/Dialog';
import DialogActions from '@mui/material/DialogActions';
import DialogContent from '@mui/material/DialogContent';
import DialogTitle from '@mui/material/DialogTitle';
import IconButton from '@mui/material/IconButton';
import MenuItem from '@mui/material/MenuItem';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import ToggleButton from '@mui/material/ToggleButton';
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup';
import useMediaQuery from '@mui/material/useMediaQuery';
import { useTheme } from '@mui/material/styles';
import DeleteOutlinedIcon from '@mui/icons-material/DeleteOutlined';
import type { LocationType } from '@/api/types';
import type { PlanModel } from '../model/planModel';
import type { StandardSize } from '../templates/standardSizes';
import type { GardenObjectType, PlanOperation, Point } from '../model/types';
import { formatDecimal } from '../model/units';
import type { RendererLabels } from '../renderer';
import type { SelectionRef } from '../state/gardenPlanSlice';
import { locationTypeName } from './NewTypeSelect';
import {
  addWithDimensions,
  DEFAULT_BED_SIZE_M,
  DIMENSION_SHAPES,
  freeBedPosition,
  SHAPE_FIELDS,
  type DimensionTarget,
  type DimensionValues,
} from './tools/addDimensions';
import type { DrawShape } from './tools/drawMachine';
import { BED_SPOT_TAKEN } from './tools/validation';
import { OBJECT_TYPES } from './tools/objectTypes';
import { parseDecimal } from './tools/panelFields';

const PREFIX = 'pages.gardenPlan.editor';

// The standard-size choice is its own chunk (GP-FR-045): the route budget does not carry the catalogue.
const StandardSizes = lazy(() => import('../templates/StandardSizes'));

interface AddWithDimensionsDialogProps {
  open: boolean;
  plan: PlanModel;
  labels: RendererLabels;
  bedTypes: LocationType[];
  /** The bed type the dialog starts with, like the draw tool: the plan's most common one (`commonBedTypeKey`). */
  fallbackBedTypeKey: string;
  /** The middle of the visible plan: the new shape starts there, or at the first free spot beside it. */
  defaultPosition: Point;
  /** "Beet 4" for a blank name. */
  suggestedName: string;
  /** The offered area types (`useAreaTypes`); empty while not loaded - then `fallbackAreaTypeKey` is used. */
  areaTypes?: LocationType[];
  fallbackAreaTypeKey?: string;
  /** "Bereich 2" for a blank area name; absent = `suggestedName`. */
  suggestedAreaName?: string;
  onAdd: (ops: PlanOperation[], selection: SelectionRef) => void;
  onClose: () => void;
  /** What the dialog starts with: the sub-menu of "Bed" or of "Garden object" it was opened from (GP-UX-046). */
  initialTarget?: DimensionTarget;
}

interface Draft {
  target: DimensionTarget;
  bedTypeKey: string;
  areaTypeKey: string;
  objectType: GardenObjectType;
  shape: DrawShape;
  name: string;
  x: string;
  y: string;
  width: string;
  length: string;
  radius: string;
  rotation: string;
  strokeWidth: string;
  /** Height of a bed in metres; empty = not stated. */
  height: string;
  points: { x: string; y: string }[];
}

/**
 * `key` while it is offered (or nothing is loaded yet), else the first offered bed type. Never simply the first entry:
 * the list also holds tent and shelf (`supports_layout`), and the seeded tent sorts before every bed.
 */
function offeredBedTypeKey(bedTypes: readonly LocationType[], key: string): string {
  if (bedTypes.length === 0 || bedTypes.some((type) => type.key === key)) return key;
  return (bedTypes.find((type) => type.is_bed) ?? bedTypes[0]).key;
}

const num = (text: string): number | null => parseDecimal(text);

function initialDraft(
  defaultPosition: Point,
  bedTypeKey: string,
  areaTypeKey: string,
  target: DimensionTarget,
  language: string,
): Draft {
  return {
    target,
    bedTypeKey,
    areaTypeKey,
    objectType: 'other',
    shape: 'rect',
    name: '',
    x: formatDecimal(defaultPosition[0], language),
    y: formatDecimal(defaultPosition[1], language),
    width: formatDecimal(DEFAULT_BED_SIZE_M[0], language),
    length: formatDecimal(DEFAULT_BED_SIZE_M[1], language),
    radius: '1',
    rotation: '0',
    strokeWidth: formatDecimal(0.3, language),
    height: '',
    points: [
      { x: '', y: '' },
      { x: '', y: '' },
      { x: '', y: '' },
    ],
  };
}

function valuesOf(draft: Draft): DimensionValues {
  return {
    target: draft.target,
    bedTypeKey: draft.bedTypeKey,
    areaTypeKey: draft.areaTypeKey,
    objectType: draft.objectType,
    name: draft.name,
    shape: draft.shape,
    x: num(draft.x),
    y: num(draft.y),
    width: num(draft.width),
    length: num(draft.length),
    radius: num(draft.radius),
    rotation: num(draft.rotation),
    strokeWidth: num(draft.strokeWidth),
    heightM: draft.target === 'bed' ? num(draft.height) : null,
    points: draft.points.map((p): Point | null => {
      const x = num(p.x);
      const y = num(p.y);
      return x === null || y === null ? null : [x, y];
    }),
  };
}

function DimensionsForm({
  plan,
  labels,
  bedTypes,
  fallbackBedTypeKey,
  defaultPosition,
  suggestedName,
  areaTypes = NO_TYPES,
  fallbackAreaTypeKey = 'garden',
  suggestedAreaName,
  onAdd,
  onClose,
  initialTarget = 'bed',
}: Omit<AddWithDimensionsDialogProps, 'open'>) {
  const { t, i18n } = useTranslation();
  const [draft, setDraft] = useState<Draft>(() => {
    const startBedTypeKey = offeredBedTypeKey(bedTypes, fallbackBedTypeKey);
    return initialDraft(
      // A free spot near the middle of the view: the second bed added in a row must not start on the first (V-05).
      freeBedPosition(
        plan,
        [Math.round(defaultPosition[0] * 100) / 100, Math.round(defaultPosition[1] * 100) / 100],
        startBedTypeKey,
        plan.settings?.default_grid_m ?? plan.defaultGridM ?? 0.1,
      ),
      startBedTypeKey,
      areaTypes[0]?.key ?? fallbackAreaTypeKey,
      initialTarget,
      i18n.language,
    );
  });
  const [error, setError] = useState<string | null>(null);
  const set = <K extends keyof Draft>(key: K, value: Draft[K]) => {
    setDraft((previous) => ({ ...previous, [key]: value }));
    setError(null);
  };
  const fields = SHAPE_FIELDS[draft.shape];
  const shapes = DIMENSION_SHAPES[draft.target];
  // The type list of a bed arrives with the request; until then the draft keeps the first known key.
  const bedKey = offeredBedTypeKey(bedTypes, draft.bedTypeKey);
  const areaKey = areaTypes.some((type) => type.key === draft.areaTypeKey)
    ? draft.areaTypeKey
    : (areaTypes[0]?.key ?? draft.areaTypeKey);
  const nameSuggestion = draft.target === 'area' ? (suggestedAreaName ?? suggestedName) : suggestedName;

  const numberField = (
    id: 'x' | 'y' | 'width' | 'length' | 'radius' | 'rotation' | 'strokeWidth',
    unit: string,
  ) =>
    fields.includes(id) ? (
      <TextField
        key={id}
        size="small"
        label={t(`${PREFIX}.addWithDimensions.fields.${id}`)}
        value={draft[id]}
        onChange={(event) => set(id, event.target.value)}
        required={id !== 'rotation' && id !== 'strokeWidth'}
        error={draft[id] !== '' && num(draft[id]) === null}
        helperText={
          draft[id] !== '' && num(draft[id]) === null
            ? t(`${PREFIX}.addWithDimensions.fieldInvalid`)
            : undefined
        }
        slotProps={{
          htmlInput: { inputMode: 'decimal', 'data-testid': `garden-plan-add-${id}` },
          input: { endAdornment: unit },
        }}
        sx={{ '& .MuiInputBase-root': { minHeight: 48 } }}
      />
    ) : null;

  const pickStandard = (size: StandardSize) => {
    setDraft((previous) => ({
      ...previous,
      target: 'bed',
      shape: size.shape,
      bedTypeKey: size.bedTypeKey,
      width: size.width === null ? previous.width : formatDecimal(size.width, i18n.language),
      length: size.length === null ? previous.length : formatDecimal(size.length, i18n.language),
      radius: size.radius === null ? previous.radius : formatDecimal(size.radius, i18n.language),
      rotation: '0',
      height: formatDecimal(size.heightM, i18n.language),
    }));
    setError(null);
  };

  const stepM = plan.settings?.default_grid_m ?? plan.defaultGridM ?? 0.1;
  /** `atFreePosition`: the offer after a refusal because a bed lies there - the same bed at the first free spot. */
  const submit = (atFreePosition = false) => {
    const outcome = addWithDimensions(
      plan,
      { ...valuesOf(draft), bedTypeKey: bedKey, areaTypeKey: areaKey },
      nameSuggestion,
      atFreePosition ? stepM : undefined,
    );
    if (!outcome.ok) {
      setError(outcome.code);
      return;
    }
    onAdd(outcome.ops, outcome.selection);
  };

  return (
    <Box
      component="form"
      noValidate
      onSubmit={(event: FormEvent) => {
        event.preventDefault(); // Enter in a field adds the shape, like the button
        submit();
      }}
      sx={{ display: 'flex', flexDirection: 'column', flex: '1 1 auto', minHeight: 0 }}
    >
      <DialogContent>
        <Stack spacing={2} sx={{ pt: 1 }}>
          <Typography variant="body2" color="text.secondary">
            {t(`${PREFIX}.addWithDimensions.intro`)}
          </Typography>
          <ToggleButtonGroup
            exclusive
            fullWidth
            size="small"
            value={draft.target}
            aria-label={t(`${PREFIX}.addWithDimensions.kind`)}
            onChange={(_event, next: DimensionTarget | null) => {
              if (!next) return;
              setDraft((previous) => ({
                ...previous,
                target: next,
                // A shape the new kind does not take falls back to the rectangle (§9.5).
                shape: DIMENSION_SHAPES[next].includes(previous.shape) ? previous.shape : 'rect',
              }));
              setError(null);
            }}
          >
            <ToggleButton value="area" sx={{ minHeight: 48 }} data-testid="garden-plan-add-kind-area">
              {t(`${PREFIX}.addWithDimensions.area`)}
            </ToggleButton>
            <ToggleButton value="bed" sx={{ minHeight: 48 }} data-testid="garden-plan-add-kind-bed">
              {t(`${PREFIX}.addWithDimensions.bed`)}
            </ToggleButton>
            <ToggleButton
              value="garden_object"
              sx={{ minHeight: 48 }}
              data-testid="garden-plan-add-kind-object"
            >
              {t(`${PREFIX}.addWithDimensions.object`)}
            </ToggleButton>
          </ToggleButtonGroup>

          {draft.target === 'bed' && (
            <Suspense fallback={null}>
              <StandardSizes onPick={pickStandard} />
            </Suspense>
          )}

          {draft.target === 'area' ? (
            <TextField
              select
              size="small"
              label={t(`${PREFIX}.area.type`)}
              value={areaKey}
              onChange={(event) => set('areaTypeKey', event.target.value)}
              helperText={t(`${PREFIX}.area.parentRule`)}
              slotProps={{ htmlInput: { 'data-testid': 'garden-plan-add-area-type' } }}
              sx={{ '& .MuiInputBase-root': { minHeight: 48 } }}
            >
              {(areaTypes.length > 0
                ? areaTypes
                : [{ key: areaKey, name: areaKey, name_en: null } as LocationType]
              ).map((type) => (
                <MenuItem key={type.key} value={type.key} sx={{ minHeight: 48 }}>
                  {locationTypeName(type, i18n.language)}
                </MenuItem>
              ))}
            </TextField>
          ) : draft.target === 'bed' ? (
            <TextField
              select
              size="small"
              label={t(`${PREFIX}.addWithDimensions.bedType`)}
              value={bedKey}
              onChange={(event) => set('bedTypeKey', event.target.value)}
              slotProps={{ htmlInput: { 'data-testid': 'garden-plan-add-bed-type' } }}
              sx={{ '& .MuiInputBase-root': { minHeight: 48 } }}
            >
              {(bedTypes.length > 0
                ? bedTypes
                : [{ key: bedKey, name: bedKey } as LocationType]
              ).map((type) => (
                <MenuItem key={type.key} value={type.key} sx={{ minHeight: 48 }}>
                  {type.name}
                </MenuItem>
              ))}
            </TextField>
          ) : (
            <TextField
              select
              size="small"
              label={t(`${PREFIX}.addWithDimensions.objectType`)}
              value={draft.objectType}
              onChange={(event) => set('objectType', event.target.value as GardenObjectType)}
              slotProps={{ htmlInput: { 'data-testid': 'garden-plan-add-object-type' } }}
              sx={{ '& .MuiInputBase-root': { minHeight: 48 } }}
            >
              {OBJECT_TYPES.map((type) => (
                <MenuItem key={type} value={type} sx={{ minHeight: 48 }}>
                  {labels.objectType(type)}
                </MenuItem>
              ))}
            </TextField>
          )}

          <TextField
            size="small"
            label={t(`${PREFIX}.addWithDimensions.name`)}
            value={draft.name}
            onChange={(event) => set('name', event.target.value)}
            placeholder={nameSuggestion}
            helperText={t(`${PREFIX}.addWithDimensions.nameHelper`)}
            slotProps={{ htmlInput: { 'data-testid': 'garden-plan-add-name' } }}
            sx={{ '& .MuiInputBase-root': { minHeight: 48 } }}
          />

          <ToggleButtonGroup
            exclusive
            size="small"
            value={draft.shape}
            aria-label={t(`${PREFIX}.toolbar.shapes`)}
            onChange={(_event, next: DrawShape | null) => next && set('shape', next)}
          >
            {shapes.map((shape) => (
              <ToggleButton
                key={shape}
                value={shape}
                sx={{ minHeight: 48, px: 1.5 }}
                data-testid={`garden-plan-add-shape-${shape}`}
              >
                {t(`${PREFIX}.shapes.${shape}.label`)}
              </ToggleButton>
            ))}
          </ToggleButtonGroup>

          {fields.includes('points') ? (
            <Typography variant="body2" color="text.secondary">
              {t(`${PREFIX}.addWithDimensions.pointsHint`)}
            </Typography>
          ) : (
            <Typography variant="body2" color="text.secondary">
              {t(`${PREFIX}.addWithDimensions.positionHint`)}
            </Typography>
          )}
          <Box sx={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 1.5 }}>
            {numberField('x', 'm')}
            {numberField('y', 'm')}
            {numberField('width', 'm')}
            {numberField('length', 'm')}
            {numberField('radius', 'm')}
            {numberField('rotation', '°')}
            {numberField('strokeWidth', 'm')}
            {draft.target === 'bed' && (
              <TextField
                size="small"
                label={t(`${PREFIX}.addWithDimensions.fields.height`)}
                value={draft.height}
                onChange={(event) => set('height', event.target.value)}
                error={draft.height !== '' && num(draft.height) === null}
                helperText={
                  draft.height !== '' && num(draft.height) === null
                    ? t(`${PREFIX}.addWithDimensions.fieldInvalid`)
                    : undefined
                }
                slotProps={{
                  htmlInput: { inputMode: 'decimal', 'data-testid': 'garden-plan-add-height' },
                  input: { endAdornment: 'm' },
                }}
                sx={{ '& .MuiInputBase-root': { minHeight: 48 } }}
              />
            )}
          </Box>

          {fields.includes('points') && (
            <Stack spacing={1} data-testid="garden-plan-add-points">
              {draft.points.map((point, index) => (
                <Box key={index} sx={{ display: 'flex', gap: 0.5, alignItems: 'center' }}>
                  {(['x', 'y'] as const).map((axis) => (
                    <TextField
                      key={axis}
                      size="small"
                      label={`${index + 1} · ${axis === 'x' ? 'x →' : 'y ↑'}`}
                      value={point[axis]}
                      onChange={(event) =>
                        set(
                          'points',
                          draft.points.map((p, i) =>
                            i === index ? { ...p, [axis]: event.target.value } : p,
                          ),
                        )
                      }
                      error={point[axis] !== '' && num(point[axis]) === null}
                      slotProps={{
                        htmlInput: {
                          inputMode: 'decimal',
                          'data-testid': `garden-plan-add-point-${index}-${axis}`,
                        },
                        input: { endAdornment: 'm' },
                      }}
                      sx={{ '& .MuiInputBase-root': { minHeight: 48 } }}
                    />
                  ))}
                  <IconButton
                    aria-label={t(`${PREFIX}.panel.deletePoint`, { n: index + 1 })}
                    disabled={draft.points.length <= (draft.shape === 'polygon' ? 3 : 2)}
                    onClick={() =>
                      set(
                        'points',
                        draft.points.filter((_, i) => i !== index),
                      )
                    }
                    sx={{ width: 48, height: 48 }}
                  >
                    <DeleteOutlinedIcon />
                  </IconButton>
                </Box>
              ))}
              <Button
                size="small"
                onClick={() => set('points', [...draft.points, { x: '', y: '' }])}
                disabled={draft.points.length >= 200}
                sx={{ minHeight: 48, alignSelf: 'flex-start' }}
                data-testid="garden-plan-add-point"
              >
                {t(`${PREFIX}.addWithDimensions.addPoint`)}
              </Button>
            </Stack>
          )}

          {error && (
            <Alert severity="error" data-testid="garden-plan-add-error">
              {t(`${PREFIX}.notice.${error}`, { defaultValue: t(`${PREFIX}.notice.generic`) })}
              {draft.target === 'bed' && BED_SPOT_TAKEN.includes(error) && (
                <Box sx={{ mt: 1 }}>
                  <Button
                    variant="outlined"
                    color="inherit"
                    onClick={() => submit(true)}
                    sx={{ minHeight: 48 }}
                    data-testid="garden-plan-add-at-free-position"
                  >
                    {t(`${PREFIX}.createAtFreePosition`)}
                  </Button>
                </Box>
              )}
            </Alert>
          )}
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} sx={{ minHeight: 48 }} data-testid="garden-plan-add-cancel">
          {t(`${PREFIX}.draw.cancel`)}
        </Button>
        <Button
          variant="contained"
          type="submit"
          sx={{ minHeight: 48 }}
          data-testid="garden-plan-add-submit"
        >
          {t(`${PREFIX}.addWithDimensions.submit`)}
        </Button>
      </DialogActions>
    </Box>
  );
}

const NO_TYPES: LocationType[] = [];

export function AddWithDimensionsDialog(props: AddWithDimensionsDialogProps) {
  const { t } = useTranslation();
  const theme = useTheme();
  const fullScreen = useMediaQuery(theme.breakpoints.down('sm'));
  const { open, ...rest } = props;
  return (
    <Dialog
      open={open}
      onClose={props.onClose}
      fullScreen={fullScreen}
      maxWidth="sm"
      fullWidth
      aria-labelledby="garden-plan-add-title"
      data-testid="garden-plan-add-dialog"
    >
      <DialogTitle id="garden-plan-add-title">{t(`${PREFIX}.addWithDimensions.title`)}</DialogTitle>
      {/* Mounted only while open: every opening starts from a fresh draft at the current view. */}
      {open && <DimensionsForm {...rest} />}
    </Dialog>
  );
}
