// Replenishment is a suggestion, never a purchase or a reservation.
export function alreadySelected(panel, pid) {
  return panel.shoppingRows().some(r => Number(r.offer?.product_id) === Number(pid));
}
export function usableOptions(panel, item) {
  return item.options.filter(o => {
    const offer = panel.offers.find(x => Number(x.id) === Number(o.id));
    return offer?.active && panel.validOffer(offer) && Number(offer.product_id) === Number(item.product_id)
      && (o.supplier_id == null || Number(offer.supplier_id) === Number(o.supplier_id))
      && (o.sku ?? '') === (offer.sku ?? '')
      && (o.pack_size == null || Number(o.pack_size) === Number(offer.pack_size))
      && (o.price == null ? offer.price == null : offer.price != null && Number(o.price) === Number(offer.price));
  });
}
export function defaultOption(options) {
  // Only preselect a single source or the cheapest when all prices are known.
  return options.length === 1 || (options.length && options.every(o=>o.total_price!==null)) ? options[0].id : null;
}
export function addSuggestions(panel, choices, items) {
  let added = 0;
  for (const [pid, id] of choices) {
    const item = items.find(x => Number(x.product_id) === Number(pid));
    if (!item || item.blocked || alreadySelected(panel, pid)) continue;
    const option = usableOptions(panel, item).find(x => Number(x.id) === Number(id));
    if (!option || !Number.isInteger(option.packs) || option.packs < 1 || option.packs > 99) continue;
    panel.cartSelection.set(Number(id), String(option.packs));
    added++;
  }
  return added;
}
export function demandLines(panel, items, esc, locations) {
  const path = id => {
    const names = [], seen = new Set();
    while (id != null && !seen.has(id)) {
      seen.add(id);
      const loc = locations.find(x => Number(x.id) === Number(id));
      if (!loc) break;
      names.unshift(loc.name); id = loc.parent_id;
    }
    return names.join(' / ') || 'Lagerbereich #' + id;
  };
  return items.map(x => `<div class="line"><div><strong>${esc(x.name)}</strong><br><small>${esc(x.article_number)} · Bestand ${panel.formatQty(x.stock)} ${esc(panel.unitLabel(x.unit))} · offen ${panel.formatQty(x.pending)}</small>${x.scopes.filter(s=>Number(s.need)>0).map(s=>`<br><small>${esc(s.location_id==null?'Gesamtbestand':path(s.location_id))}: Ist ${panel.formatQty(s.stock)}, Min. ${panel.formatQty(s.min_stock)}, Soll ${panel.formatQty(s.target_stock)}, zusätzlicher Bedarf ${panel.formatQty(s.need)}</small>`).join('')}${x.blocked?'<br><small class="warn">Offene Bestellung ohne Lagerzuordnung – manuell prüfen.</small>':''}</div><strong class="warn">${panel.formatQty(x.need)} ${esc(panel.unitLabel(x.unit))}</strong></div>`).join('');
}
export function planningEditor(panel, esc) {
  if (!panel.shopLoaded || panel.cartBusy || panel.planItems === null) return;
  const dialog = panel.shadowRoot.querySelector('#editor');
  if (dialog.open) return;
  const items = panel.planItems;
  const eligible = x => !x.blocked && !alreadySelected(panel,x.product_id) && usableOptions(panel,x).length;
  dialog.classList.add('shop-dialog');
  dialog.innerHTML = `<h2>Nachbestellvorschläge</h2><p>Vorschläge prüfen und in die Einkaufsliste übernehmen. Kein Kauf und keine Reservierung. Bereits ausgewählte Artikel bleiben unverändert.</p><p class="muted">Bei einer einzigen Bezugsquelle oder vollständig bekannten Preisen ist eine Quelle vorbelegt (günstigster Warenwert). Preise sind hinterlegte Packungspreise ohne Versand. Lagerbereichsbedarf wird zusammengefasst; bei E-Mail-Bestellungen gilt weiterhin die im Bestelldialog gewählte Lieferadresse. Verteilung auf Lagerorte manuell prüfen.</p>${items.map(x=>`<section class="card">${demandLines(panel,[x],esc,panel.refs.locations||[])}${eligible(x)?`<label>Bezugsquelle<select data-plan-product="${x.product_id}"><option value="">Nicht übernehmen</option>${usableOptions(panel,x).map(o=>{const offer=panel.offers.find(v=>Number(v.id)===Number(o.id));return `<option value="${o.id}" ${o.id===defaultOption(usableOptions(panel,x))?'selected':''}>${panel.shopName(offer.shop)} · ${o.packs} Pkg. · ${panel.formatQty(o.quantity)} ${esc(panel.unitLabel(x.unit))} · ${o.total_price===null?'Preis unbekannt':Number(o.total_price).toLocaleString('de-DE',{style:'currency',currency:'EUR'})}</option>`;}).join('')}</select></label>`:`<p class="muted">${x.blocked?'Offene Menge nicht einem Lagerort zugeordnet.':alreadySelected(panel,x.product_id)?'Artikel bereits in der Einkaufsliste.':'Keine gültige Bezugsquelle für bis zu 99 Packungen.'}</p>`}</section>`).join('')||'<p>Kein Nachbestellbedarf.</p>'}<div class="toolbar"><button id="plan-apply" class="primary" ${items.some(eligible)?'':'disabled'}>Auswahl übernehmen</button><button id="plan-close">Schließen</button></div><p id="plan-error" role="alert" class="warn"></p>`;
  dialog.querySelector('#plan-close').onclick=()=>dialog.close();
  dialog.querySelector('#plan-apply').onclick=async()=>{
    const choices=[...dialog.querySelectorAll('[data-plan-product]')].filter(s=>s.value).map(s=>[Number(s.dataset.planProduct),Number(s.value)]);
    if (!choices.length) {dialog.querySelector('#plan-error').textContent='Bitte mindestens eine Bezugsquelle auswählen.';return;}
    const button=dialog.querySelector('#plan-apply');button.disabled=true;
    try {
      const fresh=await panel._hass.callWS({type:'dodena_home_inventory/replenishment/list'});
      if (!dialog.open || !dialog.isConnected) return;
      // Do not silently change quantities/prices after the user has reviewed them.
      const signature=(rows,pid,id)=>{const x=rows.find(v=>Number(v.product_id)===pid);return JSON.stringify(x?{need:x.need,blocked:x.blocked,scopes:x.scopes,option:x.options.find(o=>Number(o.id)===id)}:null);};
      if (choices.some(([pid,id])=>signature(items,pid,id)!==signature(fresh,pid,id))) throw Error('Bedarf oder Bezugsquelle inzwischen geändert. Dialog schließen und Einkauf aktualisieren.');
      if (choices.some(([pid,id])=>{const x=fresh.find(v=>Number(v.product_id)===pid);return !x || x.blocked || alreadySelected(panel,pid) || !usableOptions(panel,x).some(o=>Number(o.id)===id);})) throw Error('Auswahl oder Bezugsquelle inzwischen geändert. Bitte Einkauf aktualisieren.');
      const added=addSuggestions(panel,choices,fresh);
      panel.planItems=fresh;dialog.close();panel.notice=`${added} Nachbestellposition(en) übernommen. Bitte vor Bestellung prüfen.`;panel.render();
    } catch(e) {if(dialog.isConnected){dialog.querySelector('#plan-error').textContent=e.message||'Bedarf nicht verfügbar.';button.disabled=false;}}
  };
  dialog.addEventListener('close',()=>dialog.classList.remove('shop-dialog'),{once:true});
  dialog.showModal();
}
