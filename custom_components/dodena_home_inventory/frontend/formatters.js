/* Display only: never use localized text for arithmetic or database writes. */
let preferences = {display_locale:'auto',date_format:'auto'};
export function setDisplayPreferences(data={}) {
  preferences = {display_locale:['de-DE','en-GB','en-US'].includes(data.display_locale)?data.display_locale:'auto',date_format:['dmy','ymd','mdy'].includes(data.date_format)?data.date_format:'auto'};
}
const language = hass => preferences.display_locale==='auto' ? (hass?.locale?.language || hass?.language || 'de-DE') : preferences.display_locale;

export function formatQuantity(value, hass, maximumFractionDigits = 3) {
  if (value === null || value === undefined || value === '' || !Number.isFinite(Number(value))) return '—';
  return new Intl.NumberFormat(language(hass), {maximumFractionDigits}).format(Number(value));
}

export function formatMoney(value, hass, currency = 'EUR') {
  if (value === null || value === undefined || value === '' || !Number.isFinite(Number(value))) return '—';
  return new Intl.NumberFormat(language(hass), {style: 'currency', currency}).format(Number(value));
}

export function formatDateTime(value, hass, epoch = null) {
  if (!value && epoch == null) return '—';
  // Older database records have no timezone offset. Preserve their wall-clock
  // time instead of guessing that they are UTC. An epoch takes precedence.
  const raw = String(value ?? '');
  const naive = /^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?)?$/.test(raw);
  const dateOnly = /^\d{4}-\d{2}-\d{2}$/.test(raw);
  const date = epoch != null ? new Date(Number(epoch) * 1000) : new Date(naive ? raw.replace(' ', 'T') + (dateOnly ? 'T00:00:00Z' : 'Z') : raw);
  if (!Number.isFinite(date.getTime())) return raw || '—';
  const zone = naive && epoch == null ? 'UTC' : hass?.config?.time_zone;
  const options = {day: '2-digit', month: '2-digit', year: 'numeric', ...(zone ? {timeZone: zone} : {})};
  const dateFormatter = new Intl.DateTimeFormat(language(hass), options);
  let day = dateFormatter.format(date);
  if(preferences.date_format!=='auto') {
    const parts=Object.fromEntries(dateFormatter.formatToParts(date).map(p=>[p.type,p.value]));
    day = preferences.date_format==='ymd' ? `${parts.year}-${parts.month}-${parts.day}` : preferences.date_format==='mdy' ? `${parts.month}/${parts.day}/${parts.year}` : `${parts.day}.${parts.month}.${parts.year}`;
  }
  if (dateOnly && epoch == null) return day;
  const time = new Intl.DateTimeFormat(language(hass), {hour: '2-digit', minute: '2-digit', second: '2-digit', ...(zone ? {timeZone: zone} : {})}).format(date);
  return `${day} ${time}`;
}

export function actorName(actor, names = {}) {
  if (!actor) return '—';
  if (actor === 'automation') return 'Automation';
  const label = Object.hasOwn(names, actor) ? names[actor] : null;
  if (actor.startsWith('rule:')) return label || 'Automatisierungsregel';
  return label || actor;
}

export function stockLimits(product, policies) {
  const local = policies.filter(row => Number(row.product_id) === Number(product.id));
  return {minimum: product.min_stock, target: product.target_stock, local};
}
