import { cleanup, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse, delay } from 'msw';
import i18n from 'i18next';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import type {
  PreviousDayRain,
  RunWaterBalance,
  SiteWaterBalanceResponse,
  WaterBalanceDay,
} from '@/api/types';
import SiteWaterBalanceSection from '@/pages/standorte/SiteWaterBalanceSection';
import { expectNoA11yViolations } from '../a11y/expectNoA11yViolations';
import { renderWithProviders } from '../helpers';
import { server } from '../mocks/server';
import { restoreViewport, stubViewport } from '../viewport';

/**
 * F-31 acceptance-2 to -5 — the "Wasserbilanz" widget over the HTTP answer of
 * `GET /sites/{key}/water-balance` (msw), i.e. through the real endpoint function and hook.
 */

const TODAY = '2026-07-06';

function day(overrides: Partial<WaterBalanceDay> = {}): WaterBalanceDay {
  return {
    demand_date: TODAY,
    is_lookahead: false,
    et0_mm: 4.8,
    etc_mm: 5.3,
    et_method: 'fao56_penman_monteith',
    quality: 'high',
    rain_inputs: [{ day: TODAY, amount_mm: 1.2, origin: 'measured', credited: true }],
    store_start_mm: 36.1,
    store_end_mm: 32,
    net_demand_mm: 0,
    recommended_volume_liters: 0,
    computed_at: '2026-07-06T06:40:00Z',
    ...overrides,
  };
}

/** A bed with a store: today and the three following days, the last one without a forecast. */
const storeRun: RunWaterBalance = {
  run_key: 'run-1',
  run_name: 'Tomaten 2026',
  run_status: 'active',
  location_key: 'loc-1',
  location_name: 'Beet Süd',
  balance_tier: 'soil_texture',
  fallback_reason: null,
  capacity_mm: 48,
  days: [
    day(),
    day({
      demand_date: '2026-07-07',
      is_lookahead: true,
      rain_inputs: [{ day: '2026-07-07', amount_mm: 2.5, origin: 'forecast', credited: true }],
      store_end_mm: 29.2,
    }),
    day({
      demand_date: '2026-07-08',
      is_lookahead: true,
      et_method: 'hargreaves',
      quality: 'medium',
      rain_inputs: [{ day: '2026-07-08', amount_mm: 0, origin: 'forecast', credited: true }],
      store_end_mm: 23.9,
      net_demand_mm: 24.1,
      recommended_volume_liters: 48.2,
    }),
    day({
      demand_date: '2026-07-09',
      is_lookahead: true,
      quality: 'low',
      rain_inputs: [{ day: '2026-07-09', amount_mm: 0, origin: 'gap', credited: true }],
      store_end_mm: 18.6,
      net_demand_mm: 29.4,
      recommended_volume_liters: 58.8,
    }),
  ],
};

/** A pot: today only, no store, both rain amounts of the record. */
function fallbackRun(overrides: Partial<RunWaterBalance> = {}, credited = true): RunWaterBalance {
  return {
    ...storeRun,
    run_key: 'run-pot',
    run_name: 'Zitrone',
    location_name: 'Terrasse',
    balance_tier: 'fallback',
    fallback_reason: 'vessel',
    capacity_mm: null,
    days: [
      day({
        store_start_mm: null,
        store_end_mm: null,
        net_demand_mm: 1.7,
        recommended_volume_liters: 3.4,
        rain_inputs: [
          { day: '2026-07-05', amount_mm: 3.1, origin: 'measured', credited },
          { day: TODAY, amount_mm: 0.5, origin: 'forecast', credited },
        ],
      }),
    ],
    ...overrides,
  };
}

const NO_RAIN_PAIR: PreviousDayRain = {
  day: '2026-07-05',
  measured_mm: null,
  measured_source: null,
  forecast_mm: null,
  forecast_source: null,
  forecast_fetched_at: null,
};

function pair(
  measured: number | null,
  forecast: number | null,
  fetchedAt = '2026-07-05T16:05:00Z',
): PreviousDayRain {
  return {
    day: '2026-07-05',
    measured_mm: measured,
    measured_source: measured == null ? null : 'ha_weather',
    forecast_mm: forecast,
    forecast_source: forecast == null ? null : 'open-meteo',
    forecast_fetched_at: forecast == null ? null : fetchedAt,
  };
}

function answer(overrides: Partial<SiteWaterBalanceResponse> = {}): void {
  const body: SiteWaterBalanceResponse = {
    site_key: 'site-1',
    timezone: 'Europe/Berlin',
    today: TODAY,
    runs: [storeRun],
    previous_day: NO_RAIN_PAIR,
    ...overrides,
  };
  server.use(
    http.get('/api/v1/t/:tenant/sites/site-1/water-balance', () => HttpResponse.json(body)),
  );
}

const renderWidget = () => renderWithProviders(<SiteWaterBalanceSection siteKey="site-1" />);

describe('SiteWaterBalanceSection', () => {
  beforeEach(async () => {
    await i18n.changeLanguage('de');
  });
  afterEach(async () => {
    cleanup(); // before the language reset, so no mounted consumer re-renders outside act()
    restoreViewport();
    await i18n.changeLanguage('en');
  });

  describe('today and the following days (acceptance-2)', () => {
    it('shows every value of each day of a location with a store', async () => {
      answer();
      renderWidget();

      const run = await screen.findByTestId('water-balance-run-run-1');
      expect(within(run).getByRole('heading', { name: 'Tomaten 2026' })).toBeInTheDocument();
      expect(run).toHaveTextContent('Beet Süd');
      expect(
        within(run)
          .getAllByRole('heading', { level: 4 })
          .map((h) => h.textContent),
      ).toEqual([
        expect.stringMatching(/^Heute, .*06\.07\./),
        expect.stringMatching(/07\.07\./),
        expect.stringMatching(/08\.07\./),
        expect.stringMatching(/09\.07\./),
      ]);

      const of = (date: string, value: string) =>
        screen.getByTestId(`water-balance-day-run-1-${date}-${value}`);
      expect(of(TODAY, 'et0')).toHaveTextContent('4,8 mm');
      expect(of(TODAY, 'etc')).toHaveTextContent('5,3 mm');
      expect(of(TODAY, `rain-${TODAY}`)).toHaveTextContent('1,2 mm');
      expect(of(TODAY, 'store')).toHaveTextContent('32,0 von 48,0 mm');
      expect(of(TODAY, 'net-demand')).toHaveTextContent('0,0 mm · 0,0 l');
      expect(of(TODAY, 'method')).toHaveTextContent('Penman-Monteith');
      expect(of(TODAY, 'method')).toHaveTextContent('Qualität hoch');
      expect(of('2026-07-08', 'net-demand')).toHaveTextContent('24,1 mm · 48,2 l');
      expect(of('2026-07-08', 'method')).toHaveTextContent('Hargreaves');
      expect(of('2026-07-08', 'method')).toHaveTextContent('Qualität mittel');
      expect(of('2026-07-09', 'store')).toHaveTextContent('18,6 von 48,0 mm');
      expect(screen.queryByTestId('water-balance-reason-run-1')).toBeNull();
      expect(screen.queryByText('nicht angerechnet')).toBeNull();
    });

    it.each([
      ['vessel', /Kübel, Töpfe und Zelte/],
      ['soilless', /erdloser Kultur/],
      ['no_capacity', /nicht bekannt, wie viel Wasser der Boden speichert/],
    ] as const)('shows today only and says why for the reason %s', async (reason, text) => {
      answer({ runs: [fallbackRun({ fallback_reason: reason })] });
      renderWidget();

      expect(await screen.findByTestId('water-balance-reason-run-pot')).toHaveTextContent(text);
      expect(screen.getAllByRole('heading', { level: 4 })).toHaveLength(1);
      expect(screen.queryByTestId(`water-balance-day-run-pot-${TODAY}-store`)).toBeNull();
    });

    it('shows both rain amounts of a location without a store apart, each with its day and origin', async () => {
      answer({ runs: [fallbackRun()] });
      renderWidget();

      const yesterday = await screen.findByTestId(
        `water-balance-day-run-pot-${TODAY}-rain-2026-07-05`,
      );
      expect(yesterday).toHaveTextContent('Niederschlag am 05.07.2026');
      expect(yesterday).toHaveTextContent('3,1 mm');
      expect(within(yesterday).getByText('Gemessen')).toBeInTheDocument();
      const current = screen.getByTestId(`water-balance-day-run-pot-${TODAY}-rain-${TODAY}`);
      expect(current).toHaveTextContent('Niederschlag am 06.07.2026');
      expect(current).toHaveTextContent('0,5 mm');
      expect(within(current).getByText('Vorhersage')).toBeInTheDocument();
    });

    it('marks rain as not credited where it does not count', async () => {
      answer({ runs: [fallbackRun({}, false), storeRun] });
      renderWidget();

      const underRoof = await screen.findByTestId('water-balance-run-run-pot');
      expect(within(underRoof).getAllByText('nicht angerechnet')).toHaveLength(2);
      expect(screen.getByTestId('water-balance-not-credited-run-pot')).toHaveTextContent(
        'unter Glas oder Dach',
      );
      const outside = screen.getByTestId('water-balance-run-run-1');
      expect(within(outside).queryByText('nicht angerechnet')).toBeNull();
    });

    it('keeps completed runs behind a button while there are current ones', async () => {
      const user = userEvent.setup();
      answer({ runs: [storeRun, fallbackRun({ run_status: 'completed' })] });
      renderWidget();

      const button = await screen.findByTestId('water-balance-completed-button');
      expect(button).toHaveAccessibleName('Abgeschlossene Durchläufe (1)');
      expect(button).toHaveAttribute('aria-expanded', 'false');
      expect(screen.queryByTestId('water-balance-run-run-pot')).toBeNull();
      await user.click(button);
      const completed = screen.getByTestId('water-balance-run-run-pot');
      expect(completed).toHaveTextContent('abgeschlossen');
      expect(button).toHaveAccessibleName('Abgeschlossene Durchläufe (1)');
      expect(button).toHaveAttribute('aria-expanded', 'true');
      expect(document.getElementById(button.getAttribute('aria-controls') ?? '')).toContainElement(
        completed,
      );
      // Between the current runs and the ones it reveals.
      const { DOCUMENT_POSITION_FOLLOWING: follows } = Node;
      const current = screen.getByTestId('water-balance-run-run-1');
      expect(current.compareDocumentPosition(button) & follows).toBeTruthy();
      expect(button.compareDocumentPosition(completed) & follows).toBeTruthy();
      await user.click(button);
      expect(screen.queryByTestId('water-balance-run-run-pot')).toBeNull();
    });

    it('shows completed runs at once when there are no others', async () => {
      answer({ runs: [fallbackRun({ run_status: 'completed' })] });
      renderWidget();

      expect(await screen.findByTestId('water-balance-run-run-pot')).toBeInTheDocument();
      expect(screen.queryByTestId('water-balance-completed-button')).toBeNull();
    });
  });

  it('keeps the visible text of the chips as their name, the hint only describes them', async () => {
    answer();
    renderWidget();
    await screen.findByTestId('water-balance-run-run-1');

    const quality = screen.getByText('Qualität mittel').closest('.MuiChip-root');
    expect(quality).not.toHaveAttribute('aria-label');
    const badge = screen.getByText('Gemessen').closest('.MuiChip-root');
    expect(badge).not.toHaveAttribute('aria-label');
  });

  describe('explanations as visible text', () => {
    it('explains ET₀ and ETc behind a button that works with the keyboard', async () => {
      const user = userEvent.setup();
      answer();
      renderWidget();

      const button = await screen.findByRole('button', { name: 'Was bedeuten die Werte?' });
      const help = screen.getByTestId('water-balance-help');
      expect(button).toHaveAttribute('aria-expanded', 'false');
      expect(button).toHaveAttribute('aria-controls', help.id);
      expect(help).not.toBeVisible();

      button.focus();
      await user.keyboard('{Enter}');
      expect(button).toHaveAttribute('aria-expanded', 'true');
      expect(help).toBeVisible();
      expect(help).toHaveTextContent('Verdunstung (ET₀): So viel Wasser verdunstet');
      expect(help).toHaveTextContent('Pflanzenbedarf (ETc): So viel Wasser braucht deine Pflanze');
    });

    it('says that the demand of the following days does not add up', async () => {
      answer();
      renderWidget();
      expect(await screen.findByTestId('water-balance-not-additive')).toHaveTextContent(
        'Zähl den Gießbedarf der Folgetage nicht zusammen',
      );
    });

    it('leaves that sentence out where only today is shown', async () => {
      answer({ runs: [fallbackRun()] });
      renderWidget();
      await screen.findByTestId('water-balance-run-run-pot');
      expect(screen.queryByTestId('water-balance-not-additive')).toBeNull();
    });
  });

  it('tells measured from forecast rain on every day (acceptance-3)', async () => {
    answer();
    renderWidget();
    await screen.findByTestId('water-balance-run-run-1');

    const rain = (date: string) =>
      screen.getByTestId(`water-balance-day-run-1-${date}-rain-${date}`);
    expect(within(rain(TODAY)).getByText('Gemessen')).toBeInTheDocument();
    expect(within(rain(TODAY)).queryByText('Vorhersage')).toBeNull();
    for (const date of ['2026-07-07', '2026-07-08']) {
      expect(within(rain(date)).getByText('Vorhersage')).toBeInTheDocument();
      expect(within(rain(date)).queryByText('Gemessen')).toBeNull();
    }
    // A day without any weather value is neither.
    expect(rain('2026-07-09')).toHaveTextContent('kein Wetterwert');
    expect(within(rain('2026-07-09')).queryByText(/Gemessen|Ist-Wert|Vorhersage/)).toBeNull();
  });

  describe('measured against forecast rain of yesterday (acceptance-4)', () => {
    it.each([
      [0, 20],
      [0, 10],
      [16.4, 6.4], // 9.999999999999998 in floating point: only the rounding makes it 10
      [25, 3.5],
    ])('points out %s mm measured against %s mm forecast', async (measured, forecast) => {
      answer({ previous_day: pair(measured, forecast) });
      renderWidget();

      const hint = await screen.findByTestId('water-balance-divergence');
      expect(hint).toHaveAttribute('role', 'status'); // information, it must not interrupt
      const mm = (value: number) => value.toFixed(1).replace('.', ',');
      expect(hint).toHaveTextContent(`Am 05.07.2026 wurden ${mm(measured)} mm Regen gemessen`);
      expect(hint).toHaveTextContent(`vorhergesagt waren ${mm(forecast)} mm`);
    });

    it.each([
      ['summer time', 'Europe/Berlin', '2026-07-05T16:05:00Z', '05.07.2026, 18:05'],
      [
        'a state overwritten after local midnight',
        'Europe/Berlin',
        '2026-07-05T22:30:00Z',
        '06.07.2026, 00:30',
      ],
      ['a zone west of UTC', 'America/New_York', '2026-07-05T16:05:00Z', '05.07.2026, 12:05'],
      ['an unusable zone', 'Nowhere/Land', '2026-07-05T16:05:00Z', '05.07.2026, 16:05'],
    ])(
      'names the fetch in the time zone of the site: %s',
      async (_case, timezone, fetchedAt, shown) => {
        answer({ timezone, previous_day: pair(0, 20, fetchedAt) });
        renderWidget();
        expect(await screen.findByTestId('water-balance-divergence')).toHaveTextContent(
          `abgerufen am ${shown}`,
        );
      },
    );

    it.each<[string, Partial<SiteWaterBalanceResponse>]>([
      ['the difference is below 10 mm', { previous_day: pair(0, 9.9) }],
      ['there is no measured value', { previous_day: pair(null, 20) }],
      ['there is no forecast value', { previous_day: pair(20, null) }],
      [
        'no location has rain credited',
        { previous_day: pair(0, 20), runs: [fallbackRun({}, false)] },
      ],
      ['the site has no demand record', { previous_day: pair(0, 20), runs: [] }],
      [
        // A forecast of 30 mm against 1.2 mm measured so far is no finding while the day is still running.
        'only the current day differs',
        {
          previous_day: pair(5, 5),
          runs: [
            {
              ...storeRun,
              days: [
                day({
                  rain_inputs: [{ day: TODAY, amount_mm: 30, origin: 'forecast', credited: true }],
                }),
              ],
            },
          ],
        },
      ],
    ])('says nothing when %s', async (_case, overrides) => {
      answer(overrides);
      renderWidget();
      await waitFor(() =>
        expect(screen.queryByTestId('water-balance-loading-skeleton')).toBeNull(),
      );
      expect(
        screen.queryByTestId('water-balance-empty') ??
          screen.getAllByRole('heading', { level: 3 })[0],
      ).toBeInTheDocument();
      expect(screen.queryByTestId('water-balance-divergence')).toBeNull();
    });
  });

  describe('states (acceptance-5)', () => {
    it('shows the empty state for a site without a demand record', async () => {
      answer({ runs: [] });
      renderWidget();
      expect(await screen.findByTestId('water-balance-empty')).toHaveTextContent(
        'Noch keine Wasserbilanz für heute',
      );
      expect(screen.queryByTestId('water-balance-error')).toBeNull();
    });

    it('shows a skeleton while loading', async () => {
      server.use(
        http.get('/api/v1/t/:tenant/sites/site-1/water-balance', async () => {
          await delay('infinite');
          return HttpResponse.json({});
        }),
      );
      renderWidget();
      const status = screen.getByRole('status', { name: 'Wasserbilanz wird geladen' });
      // A live region announces its content, not its name.
      expect(status).toHaveTextContent('Wasserbilanz wird geladen');
      expect(screen.getByTestId('water-balance-loading-skeleton')).toContainElement(status);
      expect(screen.queryByTestId('water-balance-empty')).toBeNull();
    });

    it('shows an error with a retry that loads the balance', async () => {
      const user = userEvent.setup();
      server.use(
        http.get(
          '/api/v1/t/:tenant/sites/site-1/water-balance',
          () => new HttpResponse(null, { status: 404 }),
        ),
      );
      renderWidget();

      const error = await screen.findByTestId('water-balance-error');
      expect(error).toHaveTextContent('konnte gerade nicht geladen werden');
      expect(error).toHaveAttribute('role', 'alert');
      expect(screen.queryByTestId('water-balance-empty')).toBeNull();

      answer();
      await user.click(screen.getByTestId('water-balance-retry-button'));
      expect(await screen.findByTestId('water-balance-run-run-1')).toBeInTheDocument();
      expect(screen.queryByTestId('water-balance-error')).toBeNull();
    });

    it('stacks the days on a phone and holds no table that would scroll sideways', async () => {
      stubViewport({ width: 360 });
      answer({ runs: [storeRun, fallbackRun()] });
      const { container } = renderWidget();
      await screen.findByTestId('water-balance-run-run-1');

      expect(container.querySelector('table')).toBeNull();
      const cell = screen.getByTestId(`water-balance-day-run-1-${TODAY}`).parentElement;
      // Every day takes the full twelve columns at `xs`, so the cards lie below each other.
      expect(cell?.className).toContain('MuiGrid-grid-xs-12');
    });

    it('speaks English', async () => {
      await i18n.changeLanguage('en');
      answer({ runs: [fallbackRun({}, false)] });
      renderWidget();
      expect(await screen.findByRole('heading', { name: 'Water balance' })).toBeInTheDocument();
      expect(await screen.findByText('Net irrigation demand')).toBeInTheDocument();
      expect(screen.getAllByText('not credited')).toHaveLength(2);
      const yesterday = screen.getByTestId(`water-balance-day-run-pot-${TODAY}-rain-2026-07-05`);
      expect(within(yesterday).getByText('Measured')).toBeInTheDocument();
      expect(within(yesterday).queryByText('Current')).toBeNull();
    });

    it('has no critical a11y violations', async () => {
      answer({ runs: [storeRun, fallbackRun()], previous_day: pair(0, 20) });
      const { container } = renderWidget();
      await screen.findByTestId('water-balance-run-run-1');
      await expectNoA11yViolations(container, { minElements: 60 });
    });
  });
});
