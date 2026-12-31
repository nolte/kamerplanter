import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { useForm, useWatch } from 'react-hook-form';
import PlantInstanceAutocompleteField from '@/components/form/PlantInstanceAutocompleteField';
import type { PlantInstance } from '@/api/types';
import { renderWithProviders } from '../helpers';

const plant = (key: string, plant_name: string) =>
  ({ key, instance_id: key, plant_name, species: null }) as unknown as PlantInstance;
const PLANTS = [plant('k-a', 'Anna'), plant('k-m', 'Mara'), plant('k-z', 'Zoe')];

function Harness({ initial = [] }: { initial?: string[] }) {
  const { control } = useForm<{ plants: string[] }>({ defaultValues: { plants: initial } });
  const plants = useWatch({ control, name: 'plants' });
  return (
    <>
      <PlantInstanceAutocompleteField name="plants" control={control} label="Plants" instances={PLANTS} multiple />
      <output data-testid="value">{plants.join(',')}</output>
    </>
  );
}

const chips = () => [...document.querySelectorAll('.MuiChip-label')].map((chip) => chip.textContent);

/** The order is data: for a seed the first source plant is the mother (#3468). */
describe('PlantInstanceAutocompleteField (multiple)', () => {
  it('keeps the order the plants were picked in, also when one is removed', async () => {
    const user = userEvent.setup();
    renderWithProviders(<Harness />);
    for (const name of ['Zoe', 'Anna', 'Mara']) {
      await user.click(screen.getByRole('combobox'));
      await user.click(await screen.findByRole('option', { name: new RegExp(name) }));
    }
    await waitFor(() => expect(screen.getByTestId('value')).toHaveTextContent('k-z,k-a,k-m'));

    await user.keyboard('{Escape}{Backspace}');

    await waitFor(() => expect(screen.getByTestId('value').textContent).toBe('k-z,k-a'));
  });

  it('shows the chips in the order of the value', () => {
    renderWithProviders(<Harness initial={['k-z', 'k-a', 'k-m']} />);
    expect(chips()).toEqual(['Zoe', 'Anna', 'Mara']);
  });
});
