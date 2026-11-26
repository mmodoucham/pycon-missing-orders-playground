import { appMessages } from './appMessages';
import { componentsMessages } from './componentsMessages';
import { contentMessages } from './contentMessages';
import { stageMessages } from './stageMessages';

export type Locale = 'en' | 'fr';
export type Values = Readonly<Record<string, string | number>>;
export type Translator = (message: string, values?: Values) => string;

const french: Readonly<Record<string, string>> = {
  ...appMessages, ...componentsMessages, ...contentMessages, ...stageMessages,
};
const escapeRegex = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const templates = Object.entries(french).filter(([key]) => /\{\w+\}/.test(key)).map(([key, translated]) => {
  const names: string[] = [];
  const parts = key.split(/(\{\w+\})/).map((part) => {
    if (/^\{\w+\}$/.test(part)) { names.push(part.slice(1, -1)); return '(.+?)'; }
    return escapeRegex(part);
  });
  return { pattern: new RegExp(`^${parts.join('')}$`), names, translated };
});

function interpolate(message: string, values: Values): string {
  return message.replace(/\{(\w+)\}/g, (token: string, key: string) => String(values[key] ?? token));
}

/** Translate UI copy without changing the simulation's original trace or source code. */
export function translate(message: string, locale: Locale, values: Values = {}): string {
  if (locale === 'en') return interpolate(message, values);
  if (Object.hasOwn(french, message)) return interpolate(french[message], values);
  // Trace explanations arrive as rendered English from the shared Python runtime.
  for (const template of templates) {
    const match = template.pattern.exec(message);
    if (match) return interpolate(template.translated, Object.fromEntries(template.names.map((key, index) => [key, match[index + 1]])));
  }
  return interpolate(message, values);
}
