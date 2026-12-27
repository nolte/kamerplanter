import { useCallback, useState, useEffect, useRef, useMemo, useId } from 'react';
import { useCatalogue } from '@/hooks/useCatalogue';
import CatalogueLoadError from '@/components/common/CatalogueLoadError';
import { useTranslation } from 'react-i18next';
import FormDialog from '@/components/form/FormDialog';
import useMediaQuery from '@mui/material/useMediaQuery';
import { useTheme } from '@mui/material/styles';
import DialogTitle from '@mui/material/DialogTitle';
import DialogContent from '@mui/material/DialogContent';
import Divider from '@mui/material/Divider';
import Typography from '@mui/material/Typography';
import Box from '@mui/material/Box';
import Stack from '@mui/material/Stack';
import FormControlLabel from '@mui/material/FormControlLabel';
import Switch from '@mui/material/Switch';
import Tooltip from '@mui/material/Tooltip';
import InfoOutlinedIcon from '@mui/icons-material/InfoOutlined';
import Alert from '@mui/material/Alert';
import Link from '@mui/material/Link';
import { Link as RouterLink } from 'react-router-dom';
import { useWatch } from 'react-hook-form';
import { useDialogForm } from '@/hooks/useDialogForm';
import { useFormFieldViolations } from '@/hooks/useFieldViolations';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import Form from '@/components/form/Form';
import FormTextField from '@/components/form/FormTextField';
import FormSelectField from '@/components/form/FormSelectField';
import FormDateField from '@/components/form/FormDateField';
import FormActions from '@/components/form/FormActions';
import FormRow from '@/components/form/FormRow';
import SubstrateSelectField from '@/components/form/SubstrateSelectField';
import SpeciesAutocompleteField from '@/components/form/SpeciesAutocompleteField';
import LocationAssignmentSection from '@/components/form/LocationAssignmentSection';
import FavoriteToggle from '@/components/common/FavoriteToggle';
import { useNotification } from '@/hooks/useNotification';
import { useApiError } from '@/hooks/useApiError';
import OptionsLoadError from '@/components/common/OptionsLoadError';
import { useAsyncOptions } from '@/hooks/useAsyncOptions';
import { useSowingFavorites } from '@/hooks/useSowingFavorites';
import { useServerConsentGrant } from '@/hooks/useServerConsentGrant';
import { isLightMode } from '@/config/mode';
import * as plantApi from '@/api/endpoints/plantInstances';
import * as speciesApi from '@/api/endpoints/species';
import { uploadPlantPhoto } from '@/api/endpoints/plantPhotos';
import { contributeReferenceImage } from '@/api/endpoints/identification';
import * as phaseApi from '@/api/endpoints/phases';
import * as phaseSequenceApi from '@/api/endpoints/phaseSequences';
import * as sitesApi from '@/api/endpoints/sites';
import type { Cultivar, SubstrateType, Site, Slot } from '@/api/types';
import { generateInstanceId } from '@/utils/idGenerator';
import { captureHandledError } from '@/observability/errorTracking';
import { useAbortableLoad } from '@/hooks/useAbortableLoad';
import { isApiError } from '@/api/errors';
import { toLocalIsoDate } from '@/utils/calendarDay';
import { linearPath } from '@/utils/phaseSequenceMapper';

/** REQ-025 / #2174 — the consent the "use as reference" switch grants. */
const REFERENCE_CONSENT_PURPOSE = 'reference_contribution';

const schema = z.object({
  instance_id: z.string().min(1),
  species_key: z.string().min(1),
  cultivar_key: z.string().nullable(),
  plant_name: z.string().nullable(),
  planted_on: z.string().min(1),
  current_phase_key: z.string().nullable(),
  // ADR-006 E1 (#565) — per-instance cultivation cycle override; '' = same as the species.
  cultivation_cycle_type: z.enum(['', 'annual', 'biennial', 'perennial']),
  substrate_key: z.string().nullable(),
  site_key: z.string().nullable(),
  location_key: z.string().nullable(),
  slot_key: z.string().nullable(),
});

type FormData = z.infer<typeof schema>;

/**
 * A start-phase option normalized from either source (issue #626): a
 * PhaseSequence entry or a LifecycleConfig growth phase. `key` is the value the
 * backend validates against (`_valid_phase_keys`); `name`/`displayName` drive
 * the human-readable label (display name first, i18n phase-name fallback).
 */
interface PhaseOptionSource {
  key: string;
  displayName: string | null;
  /** German catalogue name of a phase definition (sequence path only; legacy growth phases have none). */
  displayNameDe?: string | null;
  name: string;
}

export interface PlantInstanceDuplicateData {
  species_key: string;
  cultivar_key: string | null;
  plant_name: string | null;
  substrate_key: string | null;
  substrate_type_override: SubstrateType | null;
  current_phase_key: string | null;
  slot_key: string | null;
}

interface Props {
  open: boolean;
  onClose: () => void;
  onCreated: (key: string) => void;
  initialSpeciesKey?: string;
  duplicateFrom?: PlantInstanceDuplicateData;
  /**
   * Photo captured during plant identification (issue #447). When present, the
   * dialog offers to reuse it: as the new instance's gallery cover (default on)
   * and — in DINOv2 mode — as a few-shot recognition reference (default off).
   */
  identificationPhoto?: File;
  /**
   * Whether the self-hosted DINOv2 recognition path is active. Gates the
   * "use as recognition reference" toggle; the external Pl@ntNet path has no
   * local reference index, so the toggle is hidden when this is false.
   *
   * The Light mode hides the toggle regardless (the route answers 409 there);
   * that is decided here, not by the callers, so no caller can forget it.
   */
  allowReferenceContribution?: boolean;
}

export default function PlantInstanceCreateDialog({
  open,
  onClose,
  onCreated,
  initialSpeciesKey,
  duplicateFrom,
  identificationPhoto,
  allowReferenceContribution = false,
}: Props) {
  const theme = useTheme();
  const fullScreen = useMediaQuery(theme.breakpoints.down('sm'));
  const { t, i18n } = useTranslation();
  const notification = useNotification();
  const { handleError } = useApiError();
  const { isFavorite, toggleFavorite } = useSowingFavorites();
  const [saving, setSaving] = useState(false);
  // Both catalogues come from the shared reader (#1560). Each was read as one
  // explicit page of 200 — live truncation at 207 seeded species — and both
  // selects filter client-side, so the rows that never arrived were unpickable
  // rather than merely off-screen.
  const speciesCatalogue = useCatalogue('species', { enabled: open });
  const [cultivarList, setCultivarList] = useState<Cultivar[]>([]);
  const [cultivarsLoading, setCultivarsLoading] = useState(false);
  const substrateCatalogue = useCatalogue('substrates', { enabled: open });
  const speciesFieldId = useId();
  const substrateFieldId = useId();
  // Normalized start-phase options for the "Current Phase" select. The source
  // (PhaseSequence entries vs LifecycleConfig growth phases) is resolved the
  // same way the backend validates (issue #626), so the stored keys are always
  // members of the backend's `_valid_phase_keys` set.
  const [phaseOptionSources, setPhaseOptionSources] = useState<PhaseOptionSource[]>([]);
  // Failed option reads are shown with a retry, never as empty pickers (#3037).
  const loadSites = useCallback((): Promise<Site[]> => sitesApi.listAllSites(), []);
  const sitesLoad = useAsyncOptions(loadSites, { enabled: open });
  const sitesList = sitesLoad.options;
  const [slotsList, setSlotsList] = useState<Slot[]>([]);
  const [slotsLoadError, setSlotsLoadError] = useState<string | null>(null);
  const [cultivarsLoadError, setCultivarsLoadError] = useState(false);
  const [phaseSourcesLoadError, setPhaseSourcesLoadError] = useState(false);

  // ── Identification photo carry-over (issue #447) ─────────────────────
  const [saveAsGalleryPhoto, setSaveAsGalleryPhoto] = useState(true);
  const [useAsReference, setUseAsReference] = useState(false);
  const [referenceConsentError, setReferenceConsentError] = useState<string | null>(null);
  const [photoPreviewUrl, setPhotoPreviewUrl] = useState<string | null>(null);
  // The switch IS the consent (operator decision 2026-10-09): switching it on and
  // saving grants `reference_contribution` on the server, before the photo is
  // contributed. Hidden in the Light mode, which refuses the contribution (409)
  // and has no server-side consent records.
  const referenceToggleAvailable = allowReferenceContribution && !isLightMode;
  const referenceConsent = useServerConsentGrant(REFERENCE_CONSENT_PURPOSE);
  const referenceNoticeId = useId();
  const referenceErrorRef = useRef<HTMLDivElement>(null);
  // The failed grant is reported next to the switch, which on a phone (320 px)
  // sits far above the submit button the user just pressed — bring it into view.
  useEffect(() => {
    if (referenceConsentError) {
      referenceErrorRef.current?.scrollIntoView?.({ block: 'nearest', behavior: 'smooth' });
    }
  }, [referenceConsentError]);

  // Build (and revoke) a preview URL for the carried-over photo. The File is
  // owned by the caller; we only manage the object URL created here. This is a
  // genuine external-system sync (Object-URL lifecycle), so the setState is
  // intentional.
  useEffect(() => {
    if (!identificationPhoto) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setPhotoPreviewUrl(null);
      return;
    }
    const url = URL.createObjectURL(identificationPhoto);
    setPhotoPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [identificationPhoto]);

  // Reset the toggles to their defaults each time the dialog (re)opens, mirroring
  // the form reset above.
  useEffect(() => {
    if (open) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setSaveAsGalleryPhoto(true);
      setUseAsReference(false);
      setReferenceConsentError(null);
      referenceConsent.reset();
    }
  }, [open, referenceConsent]);

  const { control, handleSubmit, reset, setValue, getValues } = useDialogForm<FormData>({
    resolver: zodResolver(schema),
    defaultValues: {
      instance_id: '',
      species_key: '',
      cultivar_key: null,
      plant_name: null,
      planted_on: toLocalIsoDate(),
      current_phase_key: null,
      cultivation_cycle_type: '',
      substrate_key: null,
      site_key: null,
      location_key: null,
      slot_key: null,
    },
  });
  const applyFieldViolation = useFormFieldViolations(control);

  const speciesKey = useWatch({ control, name: 'species_key' });
  const siteKey = useWatch({ control, name: 'site_key' });
  const locationKey = useWatch({ control, name: 'location_key' });

  // ADR-006 E6 (#615): only species that are genuinely facultative (can be grown
  // annual OR perennial) may offer the per-instance cultivation-cycle choice. For
  // any other species the cycle follows the species default, so the select is
  // hidden and an informative caption explains that.
  const selectedSpecies = useMemo(
    () => speciesCatalogue.items.find((s) => s.key === speciesKey) ?? null,
    [speciesCatalogue.items, speciesKey],
  );
  const cultivationFlexible = selectedSpecies?.cultivation_flexible ?? false;

  const effectiveSpeciesKey = duplicateFrom?.species_key ?? initialSpeciesKey ?? '';

  useEffect(() => {
    if (open) {
      const substrateVal = duplicateFrom?.substrate_key
        ? duplicateFrom.substrate_key
        : duplicateFrom?.substrate_type_override
          ? `_type_${duplicateFrom.substrate_type_override}`
          : null;
      reset({
        instance_id: generateInstanceId(''),
        species_key: effectiveSpeciesKey,
        cultivar_key: duplicateFrom?.cultivar_key ?? null,
        plant_name: duplicateFrom?.plant_name
          ? i18n.t('pages.plantInstances.copyName', { name: duplicateFrom.plant_name })
          : null,
        planted_on: toLocalIsoDate(),
        current_phase_key: duplicateFrom?.current_phase_key ?? null,
        cultivation_cycle_type: '',
        substrate_key: substrateVal,
        site_key: null,
        location_key: null,
        slot_key: null,
      });
      // Resolve slot → location → site for duplicate
      if (duplicateFrom?.slot_key) {
        sitesApi.getSlot(duplicateFrom.slot_key).then(async (slot) => {
          const loc = await sitesApi.getLocation(slot.location_key);
          // Load slots for the location so the dropdown is populated
          let slots: Slot[] = [];
          try {
            slots = await sitesApi.listSlots(loc.key);
          } catch (err) {
            captureHandledError(err, { source: 'PlantInstanceCreateDialog.duplicateSlots' });
            setSlotsLoadError(loc.key);
          }
          setSlotsList(slots);
          // Set values without triggering cascade resets
          skipLocationReset.current = true;
          skipSlotReset.current = true;
          setValue('site_key', loc.site_key);
          setValue('location_key', loc.key);
          setValue('slot_key', slot.key);
        }).catch((err: unknown) => {
          // Duplicate pre-fill only: the user picks site, location and slot by hand instead.
          captureHandledError(err, { source: 'PlantInstanceCreateDialog.duplicateSlot' });
        });
      }
    }
  }, [open, reset, effectiveSpeciesKey, setValue, duplicateFrom, i18n]);

  // The instance-id prefix for a preselected species used to be derived inside
  // the species request's `.then`. It is not derived here at all now: the effect
  // below already keys off `speciesKey` — which `reset()` has just set to the
  // preselected species — and off the loaded rows, so it fires exactly once the
  // catalogue arrives. It also carries the `PLANT-` guard the inline version
  // lacked, so a prefix the user typed over is no longer overwritten when the
  // rows change. Adding a second effect for the same field would have raced it.
  useEffect(() => {
    if (speciesKey) {
      const currentId = getValues('instance_id');
      if (currentId.startsWith('PLANT-')) {
        const species = speciesCatalogue.items.find((s) => s.key === speciesKey);
        if (species) {
          setValue('instance_id', generateInstanceId(species.scientific_name));
        }
      }
    }
  }, [speciesKey, speciesCatalogue.items, getValues, setValue]);

  const [initialLoadDone, setInitialLoadDone] = useState(false);

  useEffect(() => {
    if (!open) {
      setInitialLoadDone(false);
    }
  }, [open]);

  const fetchCultivars = useCallback((key: string) => {
    setCultivarsLoading(true);
    setCultivarsLoadError(false);
    speciesApi
      .listCultivars(key)
      .then((cultivars) => setCultivarList(cultivars))
      .catch((err: unknown) => {
        captureHandledError(err, { source: 'PlantInstanceCreateDialog.cultivars' });
        setCultivarList([]);
        setCultivarsLoadError(true);
      })
      .finally(() => setCultivarsLoading(false));
  }, []);

  // The start-phase options of a species. Its own latest-wins run, so the retry
  // re-reads only the phases — not the cultivars and not the chosen values (#3037).
  const beginPhaseSourcesLoad = useAbortableLoad();
  const loadPhaseSources = useCallback((forSpeciesKey: string, keepCarriedPhase: boolean) => {
    // Resolve the start-phase options the SAME way the backend validates them
    // (issue #626): a species' PhaseSequence entry keys are authoritative; only a
    // species without a sequence falls back to the LifecycleConfig growth phases.
    // This guarantees the auto-selected default `current_phase_key` is always a
    // member of the backend's `_valid_phase_keys` set, so an unchanged form no
    // longer 422s with PHASE_NOT_IN_SEQUENCE.
    const ticket = beginPhaseSourcesLoad();
    setPhaseSourcesLoadError(false);
    phaseSequenceApi
      .getSpeciesPhaseSequence(forSpeciesKey)
      .then(async (seq): Promise<PhaseOptionSource[]> => {
        if (seq && seq.entries.length > 0) {
          // A plant cannot start off the linear path (premature bolting, REQ-003 E6): the backend answers 422.
          return linearPath(seq.entries).map((entry) => ({
            key: entry.key,
            displayName: entry.phase_definition?.display_name || null,
            displayNameDe: entry.phase_definition?.display_name_de || null,
            name: entry.phase_definition?.name ?? entry.key,
          }));
        }
        // No PhaseSequence → fall back to the LifecycleConfig growth phases
        // (unchanged behaviour for LifecycleConfig-only species).
        const lifecycle = await phaseApi.getLifecycleConfig(forSpeciesKey);
        const phases = await phaseApi.listGrowthPhases(lifecycle.key);
        return [...phases]
          .sort((a, b) => a.sequence_order - b.sequence_order)
          .map((gp) => ({
            key: gp.key,
            displayName: gp.display_name || null,
            name: gp.name,
          }));
      })
      .then((sources) => {
        if (!ticket.isCurrent()) return;
        setPhaseOptionSources(sources);
        // Auto-select the first phase unless the caller carried one over (the duplicate path
        // preserves its explicit `current_phase_key`). A carried phase no plant can start in,
        // such as the bolting phase of the original, is not among the sources and gives way too.
        const carried = keepCarriedPhase ? getValues('current_phase_key') : null;
        if (sources.length > 0 && !sources.some((source) => source.key === carried)) {
          setValue('current_phase_key', sources[0].key);
        }
        setInitialLoadDone(true);
      })
      .catch((err: unknown) => {
        if (!ticket.isCurrent()) return;
        setPhaseOptionSources([]);
        // A species without a lifecycle answers 404: no start phases to offer, not a failure.
        if (isApiError(err) && err.statusCode === 404) {
          setInitialLoadDone(true);
          return;
        }
        // Otherwise shown with a retry, never as "this species has no phases" (#3037). The
        // initial load stays open, so the retry still keeps a duplicate's carried phase.
        captureHandledError(err, { source: 'PlantInstanceCreateDialog.phaseSources' });
        setPhaseSourcesLoadError(true);
      });
  }, [beginPhaseSourcesLoad, getValues, setValue]);

  useEffect(() => {
    if (!speciesKey) {
      setCultivarList([]);
      setPhaseOptionSources([]);
      setPhaseSourcesLoadError(false);
      return;
    }
    const isInitialDuplicate = duplicateFrom && !initialLoadDone;
    if (!isInitialDuplicate) {
      setValue('cultivar_key', null);
      setValue('current_phase_key', null);
    }
    fetchCultivars(speciesKey);

    loadPhaseSources(speciesKey, Boolean(isInitialDuplicate));
  }, [speciesKey, setValue, duplicateFrom, initialLoadDone, open, fetchCultivars, loadPhaseSources]);

  // Human-readable, i18n-aware option list for the "Current Phase" select. Both
  // sources are normalized to `{ value, label }` so the dropdown renders
  // identically regardless of the resolved phase source (issue #626).
  const phaseOptions = useMemo(
    () =>
      phaseOptionSources.map((src) => ({
        value: src.key,
        // German UI: the catalogue's German name first (#2889 class sweep), else the enum translation of the
        // internal name, which a legacy English `display_name` must not mask.
        label: i18n.language.startsWith('de')
          ? src.displayNameDe ||
            t(`enums.phaseName.${src.name}`, { defaultValue: '' }) ||
            src.displayName ||
            src.name
          : src.displayName || t(`enums.phaseName.${src.name}`, { defaultValue: src.name }),
      })),
    [phaseOptionSources, t, i18n.language],
  );

  // Keep the per-instance cultivation-cycle override consistent with the gate: a
  // non-facultative species has no cycle choice, so any value carried over from a
  // previously-selected facultative species is reset to "same as the species".
  useEffect(() => {
    if (speciesKey && !cultivationFlexible) {
      setValue('cultivation_cycle_type', '');
    }
  }, [speciesKey, cultivationFlexible, setValue]);

  // Cascade: site → load locations (via LocationTreeSelect), location → load slots
  const skipLocationReset = useRef(false);
  const skipSlotReset = useRef(false);

  useEffect(() => {
    if (skipLocationReset.current) {
      skipLocationReset.current = false;
      return;
    }
    setValue('location_key', null);
    setSlotsList([]);
    setValue('slot_key', null);
  }, [siteKey, setValue]);

  const fetchSlots = useCallback((key: string) => {
    setSlotsLoadError(null);
    sitesApi.listSlots(key).then(setSlotsList).catch((err: unknown) => {
      captureHandledError(err, { source: 'PlantInstanceCreateDialog.slots' });
      setSlotsList([]);
      setSlotsLoadError(key);
    });
  }, []);

  useEffect(() => {
    if (skipSlotReset.current) {
      skipSlotReset.current = false;
      return;
    }
    setSlotsList([]);
    setSlotsLoadError(null);
    setValue('slot_key', null);
    if (locationKey) fetchSlots(locationKey);
  }, [locationKey, setValue, fetchSlots]);

  const onSubmit = async (data: FormData) => {
    const contributeReference = !!identificationPhoto && referenceToggleAvailable && useAsReference;
    if (contributeReference) {
      // Granted BEFORE anything is created: a failed grant stops the whole save
      // with a visible error instead of creating the plant and silently skipping
      // the contribution. The user can retry or switch the reference off.
      setSaving(true);
      setReferenceConsentError(null);
      try {
        await referenceConsent.ensureGranted();
      } catch {
        const message = t('pages.plantInstances.identificationPhoto.referenceConsentFailed');
        setReferenceConsentError(message);
        notification.error(message);
        setSaving(false);
        return;
      }
    }
    try {
      setSaving(true);
      // eslint-disable-next-line @typescript-eslint/no-unused-vars
      const { substrate_key: rawSubstrateKey, site_key: _siteKey, cultivation_cycle_type: cycle, ...rest } = data;
      // Type-only fallback keys start with '_type_' — don't send as substrate_key
      const isTypeOnly = rawSubstrateKey?.startsWith('_type_');
      const substrateKey = isTypeOnly ? null : (rawSubstrateKey || null);
      const selectedSubstrate = substrateKey
        ? substrateCatalogue.items.find((s) => s.key === substrateKey)
        : null;
      const typeOverride = isTypeOnly
        ? rawSubstrateKey!.replace('_type_', '') as SubstrateType
        : (selectedSubstrate?.type ?? null);
      const result = await plantApi.createPlantInstance({
        ...rest,
        // See PlantInstanceDetailPage: the "—" option is value '', and '' is not
        // a key — the API refuses it with 422. null is how this API says "none".
        cultivar_key: rest.cultivar_key || null,
        location_key: rest.location_key || null,
        slot_key: rest.slot_key || null,
        substrate_key: substrateKey,
        substrate_type_override: typeOverride,
        // ADR-006 E1 (#565): '' = "same as the species" → send null (inherit default).
        cultivation_cycle_type: cycle || null,
      });
      notification.success(t('common.create'));

      // Carry the identification photo over (issue #447). Both actions are
      // best-effort: the plant is already created, so a failed photo upload or
      // reference indexing must not surface as a create failure — we warn
      // instead and still complete the flow.
      if (identificationPhoto && saveAsGalleryPhoto) {
        try {
          await uploadPlantPhoto(result.key, identificationPhoto);
        } catch {
          notification.warning(t('pages.plantInstances.identificationPhoto.uploadFailed'));
        }
      }
      if (identificationPhoto && contributeReference) {
        try {
          const species = speciesCatalogue.items.find((s) => s.key === data.species_key);
          await contributeReferenceImage(
            data.species_key,
            species?.scientific_name ?? '',
            identificationPhoto,
          );
        } catch {
          notification.warning(t('pages.plantInstances.identificationPhoto.referenceFailed'));
        }
      }

      reset();
      onCreated(result.key);
    } catch (err) {
      handleError(err, applyFieldViolation);
    } finally {
      setSaving(false);
    }
  };

  return (
    <FormDialog control={control} fullScreen={fullScreen} open={open} onClose={onClose} maxWidth="sm" fullWidth aria-labelledby="plant-instance-create-dialog-title" data-testid="plant-instance-create-dialog">
      <DialogTitle id="plant-instance-create-dialog-title">{duplicateFrom ? t('pages.plantInstances.duplicateTitle') : t('pages.plantInstances.create')}</DialogTitle>
      <DialogContent>
        <Form onSubmit={handleSubmit(onSubmit)}>
          {/* Identification */}
          <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: 1 }}>
            <Box sx={{ flexGrow: 1, minWidth: 0 }}>
              <SpeciesAutocompleteField
                id={speciesFieldId}
                name="species_key"
                control={control}
                label={t('entities.species')}
                required
                autoFocus
                disabled={
                  !!initialSpeciesKey || !!duplicateFrom || speciesCatalogue.status !== 'ready'
                }
                species={speciesCatalogue.items}
              />
            </Box>
            {/* Mark the selected species as a favorite right here — reuses the
                backend-persisted favorites feature (issue #546). Only actionable
                once a species is picked, so it is disabled while empty. Aligned
                to the input row (mt) rather than the field box, which includes
                helper text. */}
            <Box sx={{ mt: 1, flexShrink: 0 }}>
              <FavoriteToggle
                favorited={!!speciesKey && isFavorite(speciesKey)}
                onToggle={() => {
                  if (speciesKey) {
                    toggleFavorite(speciesKey);
                  }
                }}
                disabled={!speciesKey}
                testId="species"
              />
            </Box>
          </Box>
          {/*
            A failed load is its own state, not an empty mandatory picker
            (#1628). With a preset species the field is locked, so the failure
            only costs the species' display name — no picker to return focus
            to in that case.
          */}
          <CatalogueLoadError
            reader={speciesCatalogue}
            impact={initialSpeciesKey || duplicateFrom ? 'lookup' : 'picker'}
            focusTargetId={initialSpeciesKey || duplicateFrom ? undefined : speciesFieldId}
          />
          <FormRow>
            <FormSelectField
              name="cultivar_key"
              control={control}
              label={t('pages.plantInstances.cultivarKey')}
              helperText={t('pages.plantInstances.cultivarKeyHelper')}
              disabled={!speciesKey || cultivarsLoading}
              options={[
                { value: '', label: '—' },
                ...cultivarList.map((c) => ({ value: c.key, label: c.name })),
              ]}
            />
            {speciesKey && cultivarsLoadError && (
              <OptionsLoadError
                onRetry={() => fetchCultivars(speciesKey)}
                data-testid="plant-create-cultivars-load-error"
              />
            )}
            <FormTextField
              name="plant_name"
              control={control}
              label={t('pages.plantInstances.plantName')}
              helperText={t('pages.plantInstances.plantNameHelper')}
            />
          </FormRow>

          {/* Identification photo carry-over (issue #447). Only shown when the
              plant was reached via the "identify by photo" flow. */}
          {identificationPhoto && (
            <>
              <Divider sx={{ my: 2 }} />
              <Typography variant="subtitle2" color="text.secondary" sx={{ mb: 1 }}>
                {t('pages.plantInstances.identificationPhoto.sectionTitle')}
              </Typography>
              <Stack
                direction={{ xs: 'column', sm: 'row' }}
                spacing={2}
                sx={{ alignItems: { xs: 'stretch', sm: 'flex-start' } }}
                data-testid="identification-photo-section"
              >
                {photoPreviewUrl && (
                  <Box
                    component="img"
                    src={photoPreviewUrl}
                    alt={t('pages.plantInstances.identificationPhoto.previewAlt')}
                    sx={{
                      width: { xs: '100%', sm: 96 },
                      height: { xs: 160, sm: 96 },
                      objectFit: 'cover',
                      borderRadius: 1,
                      bgcolor: 'action.hover',
                      flexShrink: 0,
                    }}
                    data-testid="identification-photo-preview"
                  />
                )}
                <Box sx={{ flexGrow: 1 }}>
                  <FormControlLabel
                    control={
                      <Switch
                        checked={saveAsGalleryPhoto}
                        onChange={(e) => setSaveAsGalleryPhoto(e.target.checked)}
                        slotProps={{
                          input: {
                            'aria-label': t('pages.plantInstances.identificationPhoto.saveToGallery'),
                          },
                        }}
                        data-testid="toggle-save-gallery-photo"
                      />
                    }
                    label={t('pages.plantInstances.identificationPhoto.saveToGallery')}
                    sx={{ minHeight: 48, ml: 0 }}
                  />
                  <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mb: 1 }}>
                    {t('pages.plantInstances.identificationPhoto.saveToGalleryHelper')}
                  </Typography>

                  {/* DINOv2-only, Full mode only: reuse as a few-shot recognition
                      reference. Switching it on is the `reference_contribution` consent. */}
                  {referenceToggleAvailable && (
                    <>
                      <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5 }}>
                        <FormControlLabel
                          control={
                            <Switch
                              checked={useAsReference}
                              onChange={(e) => {
                                setUseAsReference(e.target.checked);
                                setReferenceConsentError(null);
                              }}
                              slotProps={{
                                input: {
                                  'aria-label': t(
                                    'pages.plantInstances.identificationPhoto.useAsReference',
                                  ),
                                  // The notice is what the consent is given to; read
                                  // it together with the switch.
                                  'aria-describedby': useAsReference
                                    ? referenceNoticeId
                                    : undefined,
                                },
                              }}
                              data-testid="toggle-use-as-reference"
                            />
                          }
                          label={t('pages.plantInstances.identificationPhoto.useAsReference')}
                          sx={{ minHeight: 48, ml: 0 }}
                        />
                        <Tooltip
                          title={t('pages.plantInstances.identificationPhoto.useAsReferenceHint')}
                          placement="top"
                          arrow
                        >
                          {/* Boxed trigger (not the bare 16px icon) so the tap target reaches
                              the WCAG 2.5.8 / UI-NFR-001 R-011 minimum — mirrors the shared
                              HelpTooltip's iconOnly trigger for consistency. */}
                          <Box
                            component="span"
                            tabIndex={0}
                            aria-label={t('pages.plantInstances.identificationPhoto.useAsReferenceHint')}
                            sx={{
                              display: 'inline-flex',
                              alignItems: 'center',
                              justifyContent: 'center',
                              minWidth: 24,
                              minHeight: 24,
                              p: '4px',
                              cursor: 'help',
                            }}
                          >
                            <InfoOutlinedIcon sx={{ fontSize: 18, color: 'text.secondary' }} />
                          </Box>
                        </Tooltip>
                      </Box>
                      <Typography variant="caption" color="text.secondary" sx={{ display: 'block' }}>
                        {t('pages.plantInstances.identificationPhoto.useAsReferenceHelper')}
                      </Typography>
                      {useAsReference && (
                        <Alert
                          id={referenceNoticeId}
                          severity="info"
                          role="status"
                          sx={{ mt: 1 }}
                          data-testid="reference-consent-notice"
                        >
                          {t('pages.plantInstances.identificationPhoto.referenceConsentNotice')}{' '}
                          {t('pages.plantInstances.identificationPhoto.referenceConsentRevoke')}{' '}
                          <Link component={RouterLink} to="/privacy">
                            {t(
                              'pages.plantInstances.identificationPhoto.referenceConsentPrivacyLink',
                            )}
                          </Link>
                        </Alert>
                      )}
                      {referenceConsentError && (
                        <Alert
                          ref={referenceErrorRef}
                          severity="error"
                          sx={{ mt: 1 }}
                          data-testid="reference-consent-error"
                        >
                          {referenceConsentError}
                        </Alert>
                      )}
                    </>
                  )}
                </Box>
              </Stack>
            </>
          )}

          <Divider sx={{ my: 2 }} />
          <Typography variant="subtitle2" color="text.secondary" sx={{ mb: 1 }}>
            {t('pages.plantInstances.sectionSetup')}
          </Typography>

          <FormRow>
            <FormDateField name="planted_on" control={control} label={t('pages.plantInstances.plantedOn')} required />
            <FormSelectField
              name="current_phase_key"
              control={control}
              label={t('pages.plantInstances.currentPhase')}
              helperText={t('pages.plantInstances.currentPhaseHelper')}
              disabled={phaseOptions.length === 0}
              options={phaseOptions}
            />
          </FormRow>
          {phaseSourcesLoadError && speciesKey && (
            <OptionsLoadError
              onRetry={() => loadPhaseSources(speciesKey, Boolean(duplicateFrom) && !initialLoadDone)}
              data-testid="plant-create-phases-load-error"
            />
          )}
          {/* ADR-006 E1 (#565) — per-instance cultivation cycle. Optional: leaving it
              on "same as the species" keeps the existing species-driven behaviour, so
              the flow is unchanged when the grower does not decide per plant.
              ADR-006 E6 (#615): only offered for facultative species (can be grown
              annual OR perennial). For any other species the cycle follows the
              species default and an informative caption explains that instead. */}
          {cultivationFlexible ? (
            <FormSelectField
              name="cultivation_cycle_type"
              control={control}
              label={t('pages.plantInstances.cultivationCycle')}
              helperText={t('pages.plantInstances.cultivationCycleHelper')}
              options={[
                { value: '', label: t('pages.plantInstances.cultivationCycleDefault') },
                { value: 'annual', label: t('enums.cycleType.annual') },
                { value: 'biennial', label: t('enums.cycleType.biennial') },
                { value: 'perennial', label: t('enums.cycleType.perennial') },
              ]}
            />
          ) : speciesKey ? (
            <Typography
              variant="caption"
              color="text.secondary"
              sx={{ display: 'block', mb: 1 }}
              data-testid="cultivation-cycle-fixed-note"
            >
              {t('pages.plantInstances.cultivationCycleFixed')}
            </Typography>
          ) : null}
          <FormTextField name="instance_id" control={control} label={t('pages.plantInstances.instanceId')} required helperText={t('pages.plantInstances.instanceIdHelper')} />
          <SubstrateSelectField
            id={substrateFieldId}
            name="substrate_key"
            control={control}
            label={t('pages.plantInstances.substrate')}
            helperText={t('pages.plantInstances.substrateHelper')}
            substrates={substrateCatalogue.items}
            disabled={substrateCatalogue.status !== 'ready'}
          />
          <CatalogueLoadError
            reader={substrateCatalogue}
            focusTargetId={substrateFieldId}
          />

          <LocationAssignmentSection
            control={control}
            sites={sitesList}
            slots={slotsList}
            variant="inline"
          />
          {sitesLoad.error && (
            <OptionsLoadError onRetry={sitesLoad.reload} data-testid="plant-create-sites-load-error" />
          )}
          {slotsLoadError && (
            <OptionsLoadError
              onRetry={() => fetchSlots(slotsLoadError)}
              data-testid="plant-create-slots-load-error"
            />
          )}
          <FormActions onCancel={onClose} loading={saving} saveLabel={t('common.create')} />
        </Form>
      </DialogContent>
    </FormDialog>
  );
}
