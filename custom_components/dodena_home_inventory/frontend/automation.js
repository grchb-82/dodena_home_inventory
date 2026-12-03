/* Reference for native Home Assistant actions; used alongside graphical rules. */
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
export function automationContent(p){
  const actions=[['consume','Verbrauch'],['restock','Wareneingang'],['set_stock','Bestand setzen'],['transfer','Umbuchung'],['dispose','Entsorgung'],['get_stock','Bestand abfragen']];
  return `<div class="card"><h2>Native HA-Aktionen</h2><p>Unter Einstellungen → Automationen und Szenen → Aktion hinzufügen nach DODENA Home Inventory suchen. Alternativ YAML verwenden. Artikelnummer und Menge angeben; ohne Lagerort-ID wird bei Buchungen der Standardlagerort verwendet.</p>${actions.map(([key,label])=>`<div class="line"><span>${label}</span><code>dodena_home_inventory.${key}</code></div>`).join('')}<h3>Beispiel: Verbrauch</h3><pre style="white-space:pre-wrap">action: dodena_home_inventory.consume
data:
  article_number: ART-000001
  quantity: 1</pre><p>Bei der Abfrage ohne Lagerort-ID werden alle Lagerorte summiert. Eine feste Lagerort-ID bezeichnet genau diesen Lagerort, nicht seine Unterbereiche. MHD und Charge beim Wareneingang angeben, falls der Artikel diese führt.</p></div><div class="card"><h2>Artikelnummern</h2>${!p.loaded?'Artikel werden geladen …':p.real.filter(a=>a.active).map(a=>`<div class="line"><span>${esc(a.name)}</span><code>${esc(a.article_number)}</code></div>`).join('')||'Keine aktiven Artikel.'}</div><div class="card"><h2>Lagerort-IDs</h2>${!p.loaded?'Lagerorte werden geladen …':p.refs.locations.map(l=>`<div class="line"><span>${esc(p.locationPath(l.id))}</span><code>${esc(l.id)}</code></div>`).join('')||'Keine Lagerorte.'}</div>`;
}
