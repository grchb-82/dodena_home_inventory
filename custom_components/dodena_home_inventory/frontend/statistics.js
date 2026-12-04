/* Statistics are read-only; the server calculates quantities and financial totals. */
import {formatDateTime, formatMoney, formatQuantity} from './formatters.js?v=0114';

const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const api = 'dodena_home_inventory/statistics/list';

function dayOffset(day, offset) {
  const date = new Date(day + 'T00:00:00Z');
  date.setUTCDate(date.getUTCDate() + offset);
  return date.toISOString().slice(0, 10);
}

export function presetDates(preset, today) {
  if (preset === 'today') return {start: today, end: today};
  if (preset === 'week') {
    const weekday = new Date(today + 'T00:00:00Z').getUTCDay();
    return {start: dayOffset(today, -((weekday + 6) % 7)), end: today};
  }
  if (preset === 'month') return {start: today.slice(0, 7) + '-01', end: today};
  if (preset === 'year') return {start: today.slice(0, 4) + '-01-01', end: today};
  return {start: dayOffset(today, -29), end: today};
}

export async function loadStatistics(panel, filters = panel.statsFilters || {}) {
  if (!panel._hass || panel.statsLoading) return;
  panel.statsLoading = true;
  panel.statsError = '';
  panel.statsFilters = {...filters};
  if (panel.page === 'stats') panel.render();
  try {
    panel.stats = await panel._hass.callWS({type: api, ...filters});
    panel.statsFilters = {...filters, start: panel.stats.start, end: panel.stats.end};
    panel.statsToday = panel.stats.today;
  } catch (error) {
    panel.stats = null;
    panel.statsError = error.message || 'Statistiken nicht verfügbar.';
  } finally {
    panel.statsLoading = false;
    if (panel.page === 'stats') panel.render();
  }
}

function path(rows, id) {
  const labels = [], seen = new Set();
  while (id != null && !seen.has(id)) {
    seen.add(id);
    const row = rows.find(item => item.id === id);
    if (!row) break;
    labels.unshift(row.name);
    id = row.parent_id;
  }
  return labels.join(' / ');
}

function options(rows, selected, title, label) {
  return `<option value="">${esc(title)}</option>` + rows.map(row => `<option value="${esc(row.id)}" ${String(row.id) === String(selected ?? '') ? 'selected' : ''}>${esc(label(row))}</option>`).join('');
}

// A responsive SVG with no external library, network requests or executable markup.
// A missing historical balance is a gap, never an invented zero.
export function seriesChart(rows, field, label, hass, line = false, currency = false) {
  const values = rows.map(row => row[field] == null ? null : Number(row[field]));
  const present = values.filter(v => v !== null && Number.isFinite(v));
  if (!present.length) return '<p>Keine auswertbaren historischen Daten.</p>';
  const top = Math.max(1, ...present), bottom = Math.min(0, ...present);
  const width = 690, height = 172, left = 62, right = 18, upper = 10, lower = 37;
  const plotWidth = width-left-right, plotHeight = height-upper-lower;
  const y = v => upper+(top-v)/(top-bottom)*plotHeight;
  const step = plotWidth / Math.max(1, rows.length);
  const x = i => left + (i+0.5)*step;
  const format = v => currency ? formatMoney(v, hass) : formatQuantity(v, hass);
  let marks = '';
  if (line) {
    let segment = [];
    const flush = () => {
      if (segment.length > 1) marks += `<polyline points="${segment.join(' ')}" fill="none" stroke="var(--accent)" stroke-width="2.5"/>`;
      segment = [];
    };
    values.forEach((v, i) => {
      if (v === null || !Number.isFinite(v)) { flush(); return; }
      segment.push(`${x(i)},${y(v)}`);
      marks += `<circle cx="${x(i)}" cy="${y(v)}" r="${rows.length > 90 ? 1.4 : 2.6}" fill="var(--accent)"><title>${esc(formatDateTime(rows[i].date, hass) + ': ' + format(v))}</title></circle>`;
    });
    flush();
  } else {
    values.forEach((v, i) => {
      if (v === null || !Number.isFinite(v)) return;
      marks += `<rect x="${x(i)-step*0.36}" y="${Math.min(y(v), y(0))}" width="${step*0.72}" height="${Math.max(v === 0 ? 0 : 1, Math.abs(y(v)-y(0)))}" fill="var(--accent)"><title>${esc(formatDateTime(rows[i].date, hass) + ': ' + format(v))}</title></rect>`;
    });
  }
  const ticks = [...new Set([0, Math.floor((rows.length-1)/2), rows.length-1])];
  const grid = [bottom, (top+bottom)/2, top].map(v => `<line x1="${left}" x2="${width-right}" y1="${y(v)}" y2="${y(v)}" stroke="currentColor" opacity=".15"/><text x="${left-7}" y="${y(v)+4}" text-anchor="end" font-size="10" fill="currentColor">${esc(format(v))}</text>`).join('');
  return `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${esc(label)}" style="width:100%;height:auto;max-height:230px">${grid}${marks}${ticks.map(i=>`<text x="${x(i)}" y="${height-16}" text-anchor="${i===0?'start':i===rows.length-1?'end':'middle'}" font-size="10" fill="currentColor">${esc(formatDateTime(rows[i].date, hass))}</text>`).join('')}</svg>`;
}

export function statisticsContent(panel) {
  const data = panel.stats;
  const f = panel.statsFilters || {};
  const ref = data || panel.statsLastRefs || {products: [], categories: [], locations: []};
  if (data) panel.statsLastRefs = {products:data.products,categories:data.categories,locations:data.locations};
  const disabled = panel.statsLoading ? 'disabled' : '';
  const toolbar = `<div class="card"><form id="stats-filter"><div class="toolbar"><label>Zeitraum<select id="stats-preset" ${disabled}><option value="custom">Individuell</option>${[['today','Heute'],['week','Diese Woche'],['month','Dieser Monat'],['year','Dieses Jahr'],['last30','Letzte 30 Tage']].map(([value,label])=>`<option value="${value}">${label}</option>`).join('')}</select></label><label>Von<input type="date" name="start" required value="${esc(f.start)}" ${disabled}></label><label>Bis<input type="date" name="end" required value="${esc(f.end)}" max="${esc(data?.today || '')}" ${disabled}></label></div><div class="toolbar"><label>Artikel<select name="product_id" ${disabled}>${options(ref.products, f.product_id, 'Alle Artikel', p=>`${p.article_number} – ${p.name}`)}</select></label><label>Kategorie<select name="category_id" ${disabled}>${options(ref.categories, f.category_id, 'Alle Kategorien', c=>path(ref.categories,c.id))}</select></label><label>Lagerbereich<select name="location_id" ${disabled}>${options(ref.locations, f.location_id, 'Alle Lagerorte', l=>path(ref.locations,l.id))}</select></label><button type="submit" class="primary" ${disabled}>Auswerten</button></div></form></div>`;
  if (panel.statsLoading) return toolbar + '<div class="card">Statistiken werden geladen …</div>';
  if (!data) return toolbar + `<div class="card"><p role="alert">${esc(panel.statsError || 'Noch keine Statistik geladen.')}</p><button id="stats-retry">Aktualisieren</button></div>`;
  const hass = panel._hass;
  const q = value => esc(formatQuantity(value, hass));
  const average = value => esc(formatQuantity(value, hass, 6));
  const money = value => esc(formatMoney(value, hass));
  const s = data.summary, c = data.costs;
  const cards = [['Aktive Artikel',s.active],['Ohne Bestand',s.empty],['Am / unter Mindestbestand',s.below_minimum],['Nachbestellbedarf',s.reorder],['MHD abgelaufen',s.expired],['MHD in '+(data.preferences?.expiry_days??30)+' Tagen',s.expiring],['Ohne Verbrauch im Zeitraum',s.no_consumption]];
  const metrics = `<div class="grid">${cards.map(([label,value])=>`<div class="card"><div class="metric">${q(value)}</div>${esc(label)}</div>`).join('')}<div class="card"><div class="metric">${money(s.estimated_value)}</div>Geschätzter Lagerwert (bekannter Teil)<br><small>${q(s.unknown_value_articles)} Artikel ohne Preis</small></div></div>`;
  const articles = `<div class="card"><h2>Verbrauch &amp; Reichweite</h2><p>Verbrauch im gewählten Zeitraum, Vergleich mit dem gleich langen Vorzeitraum. Prognose aus höchstens ${data.preferences?.forecast_days??30} abgeschlossenen Tagen; mindestens ${data.preferences?.minimum_days??7} beobachtete Tage und 2 Verbrauchstage nötig. Keine Garantie für zukünftigen Bedarf.</p><div class="scroll"><table><thead><tr><th>Artikel</th><th>Verbrauch</th><th>Vorzeitraum</th><th>Verbrauchstage</th><th>Ø / Tag (Zeitraum)</th><th>Istbestand</th><th>Prognose Ø / Tag</th><th>Restreichweite</th><th>Bis Min.</th></tr></thead><tbody>${data.articles.map(a=>`<tr><td>${esc(a.name)}<br><small>${esc(a.article_number)}${a.active?'':' · Archiviert'}</small><br><button data-stats-product="${esc(a.id)}">Verlauf</button></td><td>${q(a.consumption)} ${esc(a.unit)}</td><td>${q(a.previous_consumption)}</td><td>${q(a.consumption_days)}</td><td>${average(a.daily_average)}</td><td>${q(a.stock)}${a.below_minimum?' <small class="warn">Min. erreicht</small>':''}</td><td>${a.forecast?average(a.forecast.daily_average):'—'}</td><td>${a.forecast?q(a.forecast.days_remaining)+' Tage':'—'}</td><td>${a.forecast?.days_to_minimum!=null?q(a.forecast.days_to_minimum)+' Tage':'—'}</td></tr>`).join('') || '<tr><td colspan="9">Keine Artikel im Filter.</td></tr>'}</tbody></table></div><small>„—“ bedeutet fehlende Datengrundlage oder keine passende Bestandsvorgabe. Aktuelle Bestände und MHD sind Stichtagswerte, keine Werte zum Ende des gewählten Zeitraums.</small></div>`;
  const history = data.series.length ? `<div class="card"><h2>Verbrauchsverlauf</h2>${seriesChart(data.series,'consumption','Tagesverbrauch',hass)}<h2>Bestandsverlauf (rekonstruiert)</h2>${seriesChart(data.series,'stock','Bestand am Tagesende',hass,true)}<small>Aus dem aktuellen Bestand und protokollierten Bewegungen rückwärts berechnet. Nicht aufgezeichnete Bewegungen können nicht berücksichtigt werden.</small></div>` : '<div class="card">Für einen Verbrauchs- und Bestandsverlauf einen Artikel auswählen. Unterschiedliche Mengeneinheiten werden nicht addiert.</div>';
  const selectedArticle = data.articles.find(a => String(a.id) === String(f.product_id));
  const projection = selectedArticle?.forecast?.series?.length ? `<div class="card"><h2>Bestandsprognose · nächste 30 Tage</h2>${seriesChart(selectedArticle.forecast.series,'stock','Voraussichtlicher Bestand',hass,true)}<p>Rechnerischer Verlauf ohne zukünftige Wareneingänge; Basis: ${q(selectedArticle.forecast.observed_days)} beobachtete Tage. ${selectedArticle.forecast.estimated_empty_on?'Rechnerisch leer am '+esc(formatDateTime(selectedArticle.forecast.estimated_empty_on,hass))+'.':''}</p></div>` : '';
  const costs = `<div class="card"><h2>Einkauf &amp; Kosten</h2><div class="grid"><div><div class="metric">${money(c.known_total)}</div>Bekannter Warenwert der Bestellungen</div><div><div class="metric">${money(c.previous_known_total)}</div>Vorzeitraum (bekannter Teil)<br><small>${q(c.previous_unknown_positions??0)} Positionen ohne Preis</small></div><div><div class="metric">${q(c.unknown_positions)}</div>Positionen ohne Preis</div></div><p>Historische Packungspreise, ohne Versand und nicht als tatsächlich bezahlte Ausgaben zu verstehen. Stornierte Restmengen zählen nicht; bereits erhaltene Teilmengen werden anteilig bewertet.</p>${seriesChart(c.series,'value','Bestellwarenwert pro Tag',hass,false,true)}<h3>Nach Händler</h3>${c.suppliers.map(row=>`<div class="line"><span>${esc(row.name)}</span><strong>${money(row.value)}</strong></div>`).join('') || '<p>Keine bepreisten Bestellungen.</p>'}<h3>Nach Artikel</h3>${(c.products||[]).map(row=>`<div class="line"><span>${esc(row.name)}${row.unknown?` <small>(${q(row.unknown)} ohne Preis)</small>`:''}</span><strong>${money(row.value)}</strong></div>`).join('') || '<p>Keine Bestellpositionen.</p>'}</div>`;
  return toolbar + metrics + articles + history + projection + costs;
}

export function bindStatistics(panel) {
  const form = panel.shadowRoot.querySelector('#stats-filter');
  if (!form) return;
  const preset = form.querySelector('#stats-preset');
  preset.onchange = () => {
    if (preset.value === 'custom') return;
    const today = panel.stats?.today || panel.statsToday;
    if (!today) return;
    const dates = presetDates(preset.value, today);
    form.elements.start.value = dates.start;
    form.elements.end.value = dates.end;
  };
  form.onsubmit = event => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(form));
    const filters = {start:data.start, end:data.end};
    for (const key of ['product_id','category_id','location_id']) if (data[key]) filters[key] = Number(data[key]);
    loadStatistics(panel, filters);
  };
}

export function statisticsButton(panel, button) {
  if (button.id === 'stats-retry') { loadStatistics(panel, panel.statsFilters); return true; }
  if (button.dataset.statsProduct !== undefined) {
    loadStatistics(panel, {...panel.statsFilters, product_id:Number(button.dataset.statsProduct)});
    return true;
  }
  return false;
}
