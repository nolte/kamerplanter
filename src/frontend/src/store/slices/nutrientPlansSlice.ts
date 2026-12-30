import * as api from '@/api/endpoints/nutrient-plans';
import { createListSlice } from '@/store/createListSlice';

// `fetchAllNutrientPlans` returns a plain array. The slice keeps its
// domain-named state fields (`plans`/`currentPlan`) so page selectors stay
// unchanged (FR-002 §B1).
//
// The slice holds the **complete** catalogue (#995): 40 plans are seeded against
// a single-page default of 50, so eleven plans of a tenant's own exceed one page.
const { reducer, fetchList, fetchOne, actions } = createListSlice({
  name: 'nutrientPlans',
  list: ({ isTemplate }: { isTemplate?: boolean } = {}) =>
    api.fetchAllNutrientPlans(
      undefined,
      isTemplate !== undefined ? { is_template: String(isTemplate) } : undefined,
    ),
  getOne: (key) => api.fetchNutrientPlan(key),
  itemsField: 'plans',
  currentField: 'currentPlan',
  paginated: false,
  singleFetchTogglesStatus: false,
});

export const fetchNutrientPlans = fetchList;
export const fetchNutrientPlan = fetchOne!;
export const clearCurrentPlan = actions.clearCurrent;
export const { clearError } = actions;
export default reducer;
