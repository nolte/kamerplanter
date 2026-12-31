import { widgetDefinition, type WidgetConfigRule } from '@/config/dashboardWidgetCatalog';

/** Why a configuration value breaks its rule: an i18n key and its values. Same rules as the server (REQ-045 §3.3a). */
export interface ConfigError {
  messageKey: string;
  values?: Record<string, number>;
}

export function configValueError(rule: WidgetConfigRule, value: unknown): ConfigError | null {
  if (rule.type === 'string') {
    if (typeof value !== 'string') return { messageKey: 'dashboard.config.errors.text' };
    if (rule.max_length !== undefined && value.length > rule.max_length) {
      return { messageKey: 'dashboard.config.errors.maxLength', values: { max: rule.max_length } };
    }
    return choiceError(rule, value);
  }
  if (rule.type === 'boolean') {
    return typeof value === 'boolean' ? null : { messageKey: 'dashboard.config.errors.choice' };
  }
  const min = rule.minimum ?? Number.MIN_SAFE_INTEGER;
  const max = rule.maximum ?? Number.MAX_SAFE_INTEGER;
  if (typeof value !== 'number' || !Number.isInteger(value) || value < min || value > max) {
    return { messageKey: 'dashboard.config.errors.integer', values: { min, max } };
  }
  return choiceError(rule, value);
}

function choiceError(rule: WidgetConfigRule, value: string | number): ConfigError | null {
  return !rule.choices || rule.choices.includes(value) ? null : { messageKey: 'dashboard.config.errors.choice' };
}

/** `config` without the values the widget's schema refuses; the configuration of an unknown widget stays as it is. */
export function validWidgetConfig(widgetKey: string, config: Record<string, unknown>): Record<string, unknown> {
  const definition = widgetDefinition(widgetKey);
  if (!definition) return config;
  return Object.fromEntries(
    Object.entries(definition.configSchema)
      .filter(([name, rule]) => name in config && configValueError(rule, config[name]) === null)
      .map(([name]) => [name, config[name]]),
  );
}

/** The settings that apply to a widget: what is stored and allowed, and the schema's defaults for the rest. */
export function effectiveWidgetConfig(widgetKey: string, config: Record<string, unknown> = {}): Record<string, unknown> {
  const defaults = Object.entries(widgetDefinition(widgetKey)?.configSchema ?? {}).flatMap(([name, rule]) =>
    rule.default === undefined ? [] : [[name, rule.default] as const],
  );
  return { ...Object.fromEntries(defaults), ...validWidgetConfig(widgetKey, config) };
}
