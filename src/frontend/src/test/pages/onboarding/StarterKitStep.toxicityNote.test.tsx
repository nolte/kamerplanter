import { screen } from '@testing-library/react';
import { describe, it, expect, beforeEach } from 'vitest';
import i18n from 'i18next';
import StarterKitStep from '@/pages/onboarding/steps/StarterKitStep';
import { renderWithProviders } from '../../helpers';

describe('StarterKitStep — a missing toxicity label is no all-clear (#3456)', () => {
  beforeEach(() => i18n.changeLanguage('de'));

  it('says so below the kits', () => {
    renderWithProviders(<StarterKitStep kits={[]} selectedKitId={null} onSelect={() => {}} />);
    expect(screen.getByTestId('kit-toxicity-note')).toHaveTextContent('keine Entwarnung');
  });
});
