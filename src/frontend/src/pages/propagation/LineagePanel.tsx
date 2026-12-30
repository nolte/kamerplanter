import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useCatalogue } from '@/hooks/useCatalogue';
import CatalogueLoadError from '@/components/common/CatalogueLoadError';
import type { ReactElement } from 'react';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Grid from '@mui/material/Grid';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Stack from '@mui/material/Stack';
import Button from '@mui/material/Button';
import CircularProgress from '@mui/material/CircularProgress';
import Typography from '@mui/material/Typography';
import Chip from '@mui/material/Chip';
import type { ChipProps } from '@mui/material/Chip';
import Alert from '@mui/material/Alert';
import Divider from '@mui/material/Divider';
import AccountTreeIcon from '@mui/icons-material/AccountTree';
import CompareArrowsIcon from '@mui/icons-material/CompareArrows';
import CheckCircleIcon from '@mui/icons-material/CheckCircle';
import HighlightOffIcon from '@mui/icons-material/HighlightOff';
import HelpTooltip from '@/components/common/HelpTooltip';
import PlantInstancePicker from '@/components/form/PlantInstancePicker';
import { useApiError } from '@/hooks/useApiError';
import { useNotification } from '@/hooks/useNotification';
import { usePlantInstanceOptions } from '@/hooks/usePlantInstanceOptions';
import OptionsLoadError from '@/components/common/OptionsLoadError';
import * as api from '@/api/endpoints/propagation';
import type {
  DescendantsResponse,
  GraftCompatibilityLevel,
  GraftCompatibilityResponse,
  LineageResponse,
} from '@/api/types';
import { getSpeciesOptionLabel } from '@/utils/plantDisplay';

const levelColor: Record<GraftCompatibilityLevel, ChipProps['color']> = {
  compatible: 'success',
  possibly_compatible: 'warning',
  incompatible: 'error',
};

const alertSeverity: Record<GraftCompatibilityLevel, 'success' | 'warning' | 'error'> = {
  compatible: 'success',
  possibly_compatible: 'warning',
  incompatible: 'error',
};

interface LineagePanelProps {
  /** Changes whenever a propagation was recorded: a lineage already on screen is read again. */
  refreshKey?: number;
}

/**
 * REQ-017 lineage explorer: trace a plant's ancestor chains / descendants and
 * run the taxonomy-based graft-compatibility check between two plants.
 */
export default function LineagePanel({ refreshKey = 0 }: LineagePanelProps): ReactElement {
  const { t, i18n } = useTranslation();
  const { handleError } = useApiError();
  const notification = useNotification();
  const { instances, loading: instancesLoading, error: instancesError, reload: reloadInstances } =
    usePlantInstanceOptions();

  // Species reference data resolves raw `*_species_key` values (e.g. in the
  // graft result) to human-readable names so no raw key ever reaches the user.
  // The complete species catalogue through the shared reader (#1560). This site
  // asked for one page of 200 against 207 seeded species, so seven of them were
  // absent — and because the lookup below is client-side, absent reads as
  // "unknown species", not as "still loading".
  const speciesCatalogue = useCatalogue('species');

  const speciesNameByKey = useMemo(() => {
    const map = new Map<string, string>();
    for (const s of speciesCatalogue.items) {
      map.set(s.key, getSpeciesOptionLabel(s, i18n.language));
    }
    return map;
  }, [speciesCatalogue.items, i18n.language]);

  const resolveSpeciesName = useCallback(
    (key: string | null | undefined): string =>
      (key && speciesNameByKey.get(key)) || t('pages.propagation.lineage.unknownSpecies'),
    [speciesNameByKey, t],
  );

  const [plantKey, setPlantKey] = useState('');
  const [lineage, setLineage] = useState<LineageResponse | null>(null);
  const [descendants, setDescendants] = useState<DescendantsResponse | null>(null);
  const [lineageLoading, setLineageLoading] = useState(false);

  const [scionKey, setScionKey] = useState('');
  const [rootstockKey, setRootstockKey] = useState('');
  const [graft, setGraft] = useState<GraftCompatibilityResponse | null>(null);
  const [graftLoading, setGraftLoading] = useState(false);

  // The plant whose lineage is on screen; the picker may already name another one.
  const tracedKeyRef = useRef('');

  const trace = useCallback(async (key: string) => {
    setLineageLoading(true);
    try {
      const [lin, desc] = await Promise.all([
        api.getLineage(key),
        api.getDescendants(key),
      ]);
      tracedKeyRef.current = key;
      setLineage(lin);
      setDescendants(desc);
    } catch (error) {
      handleError(error);
    } finally {
      setLineageLoading(false);
    }
  }, [handleError]);

  const handleTrace = () => {
    const key = plantKey.trim();
    if (key) void trace(key);
  };

  useEffect(() => {
    if (tracedKeyRef.current) void trace(tracedKeyRef.current);
  }, [refreshKey, trace]);

  const handleGraftCheck = useCallback(async () => {
    const scion = scionKey.trim();
    const rootstock = rootstockKey.trim();
    if (!scion || !rootstock) return;
    // Guard the self-graft case client-side so the backend VALIDATION_ERROR
    // (English, HTTP 422) is never triggered and the user sees a localised hint.
    if (scion === rootstock) {
      notification.warning(t('pages.propagation.graft.samePlant'));
      return;
    }
    setGraftLoading(true);
    try {
      setGraft(await api.checkGraftCompatibility(scion, rootstock));
    } catch (error) {
      handleError(error);
    } finally {
      setGraftLoading(false);
    }
  }, [scionKey, rootstockKey, handleError, notification, t]);

  return (
    <Grid container spacing={3}>
      {/*
        Lookup only: a failed load would otherwise render every species in the
        lineage and graft results as "unknown species" (#1628).
      */}
      {speciesCatalogue.status === 'failed' && (
        <Grid size={12}>
          <CatalogueLoadError reader={speciesCatalogue} impact="lookup" />
        </Grid>
      )}
      {/* Ancestry / descendants */}
      <Grid size={{ xs: 12, md: 6 }}>
        <Card variant="outlined">
          <CardContent>
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5, mb: 0.5 }}>
              <AccountTreeIcon fontSize="small" color="action" />
              <Typography variant="h6" component="h2">
                {t('pages.propagation.lineage.title')}
              </Typography>
              <HelpTooltip term="abstammung" iconOnly />
            </Box>
            <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
              {t('pages.propagation.lineage.intro')}
            </Typography>
            {instancesError && (
              <OptionsLoadError onRetry={reloadInstances} data-testid="lineage-plants-load-error" />
            )}
            <Stack
              direction={{ xs: 'column', sm: 'row' }}
              spacing={1}
              sx={{ mb: 0.5, alignItems: { xs: 'stretch', sm: 'flex-start' } }}
            >
              <PlantInstancePicker
                label={t('pages.propagation.lineage.plantKey')}
                helperText={t('pages.propagation.lineage.plantKeyHelper')}
                instances={instances}
                loading={instancesLoading}
                value={plantKey}
                onChange={setPlantKey}
                testId="lineage-plant-key"
              />
              <Button
                variant="contained"
                onClick={handleTrace}
                disabled={!plantKey.trim() || lineageLoading}
                startIcon={lineageLoading ? <CircularProgress size={16} color="inherit" /> : undefined}
                data-testid="trace-button"
                sx={{ minHeight: 48, flexShrink: 0 }}
              >
                {t('pages.propagation.lineage.trace')}
              </Button>
            </Stack>

            {!lineage && (
              <Typography variant="body2" color="text.secondary" sx={{ mt: 2 }}>
                {t('pages.propagation.lineage.hint')}
              </Typography>
            )}

            {lineage && (
              <Box data-testid="lineage-result" sx={{ mt: 2 }}>
                <Typography variant="subtitle2">
                  {t('pages.propagation.lineage.ancestors')}
                </Typography>
                {lineage.ancestors.length === 0 ? (
                  <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
                    {t('pages.propagation.lineage.noAncestors')}
                  </Typography>
                ) : (
                  <Stack direction="row" sx={{ flexWrap: 'wrap', gap: 1, mb: 1 }}>
                    {lineage.ancestors.map((a) => (
                      <Chip
                        key={a.key}
                        size="small"
                        label={
                          a.plant_name ||
                          a.instance_id ||
                          t('pages.propagation.lineage.unknownPlant')
                        }
                      />
                    ))}
                  </Stack>
                )}
                <Divider sx={{ my: 1.5 }} />
                <Typography variant="subtitle2">
                  {t('pages.propagation.lineage.descendants')}
                </Typography>
                {descendants && descendants.descendants.length === 0 ? (
                  <Typography variant="body2" color="text.secondary">
                    {t('pages.propagation.lineage.noDescendants')}
                  </Typography>
                ) : (
                  <Stack direction="row" sx={{ flexWrap: 'wrap', gap: 1 }}>
                    {descendants?.descendants.map((d) => (
                      <Chip
                        key={d.key}
                        size="small"
                        variant="outlined"
                        label={
                          d.plant_name ||
                          d.instance_id ||
                          t('pages.propagation.lineage.unknownPlant')
                        }
                      />
                    ))}
                  </Stack>
                )}
              </Box>
            )}
          </CardContent>
        </Card>
      </Grid>

      {/* Graft compatibility */}
      <Grid size={{ xs: 12, md: 6 }}>
        <Card variant="outlined">
          <CardContent>
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5, mb: 0.5 }}>
              <CompareArrowsIcon fontSize="small" color="action" />
              <Typography variant="h6" component="h2">
                {t('pages.propagation.graft.title')}
              </Typography>
              <HelpTooltip term="veredelung" iconOnly />
            </Box>
            <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
              {t('pages.propagation.graft.intro')}
            </Typography>
            {instancesError && (
              <OptionsLoadError onRetry={reloadInstances} data-testid="graft-plants-load-error" />
            )}
            <Stack spacing={1.5} sx={{ mb: 0.5 }}>
              <PlantInstancePicker
                label={t('pages.propagation.graft.scionKey')}
                helperText={t('pages.propagation.graft.scionKeyHelper')}
                instances={instances}
                loading={instancesLoading}
                value={scionKey}
                onChange={setScionKey}
                testId="graft-scion-key"
              />
              <PlantInstancePicker
                label={t('pages.propagation.graft.rootstockKey')}
                helperText={t('pages.propagation.graft.rootstockKeyHelper')}
                instances={instances}
                loading={instancesLoading}
                value={rootstockKey}
                onChange={setRootstockKey}
                testId="graft-rootstock-key"
              />
              <Button
                variant="contained"
                onClick={handleGraftCheck}
                disabled={!scionKey.trim() || !rootstockKey.trim() || graftLoading}
                startIcon={graftLoading ? <CircularProgress size={16} color="inherit" /> : undefined}
                data-testid="graft-check-button"
                sx={{ minHeight: 48, alignSelf: 'flex-start' }}
              >
                {t('pages.propagation.graft.check')}
              </Button>
            </Stack>

            {!graft && (
              <Typography variant="body2" color="text.secondary" sx={{ mt: 2 }}>
                {t('pages.propagation.graft.hint')}
              </Typography>
            )}

            {graft && (
              <Box data-testid="graft-result" sx={{ mt: 2 }}>
                <Chip
                  label={t(`enums.graftCompatibilityLevel.${graft.level}`)}
                  color={levelColor[graft.level]}
                  sx={{ mb: 1 }}
                />
                <Alert severity={alertSeverity[graft.level]} sx={{ mb: 1.5 }}>
                  {graft.message}
                </Alert>
                <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
                  {t('pages.propagation.graft.speciesLine', {
                    scion: resolveSpeciesName(graft.scion_species_key),
                    rootstock: resolveSpeciesName(graft.rootstock_species_key),
                  })}
                </Typography>
                <Stack direction="row" sx={{ flexWrap: 'wrap', gap: 1 }}>
                  <Chip
                    size="small"
                    variant="outlined"
                    icon={
                      graft.same_genus ? (
                        <CheckCircleIcon />
                      ) : (
                        <HighlightOffIcon />
                      )
                    }
                    color={graft.same_genus ? 'success' : 'default'}
                    label={
                      graft.same_genus
                        ? t('pages.propagation.graft.sameGenus')
                        : t('pages.propagation.graft.differentGenus')
                    }
                  />
                  <Chip
                    size="small"
                    variant="outlined"
                    icon={
                      graft.same_family ? (
                        <CheckCircleIcon />
                      ) : (
                        <HighlightOffIcon />
                      )
                    }
                    color={graft.same_family ? 'success' : 'default'}
                    label={
                      graft.same_family
                        ? t('pages.propagation.graft.sameFamily')
                        : t('pages.propagation.graft.differentFamily')
                    }
                  />
                  <HelpTooltip term="gattung_familie" iconOnly />
                </Stack>
              </Box>
            )}
          </CardContent>
        </Card>
      </Grid>
    </Grid>
  );
}
