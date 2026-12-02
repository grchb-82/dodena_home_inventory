// Category view and editor, independent from purchasing and stock logic.
export function categoryPath(items, id) {
  const names = [], seen = new Set();
  while (id != null) {
    const key = Number(id);
    if (seen.has(key)) break;
    seen.add(key);
    const item = items.find(x => Number(x.id) === key);
    if (!item) break;
    names.unshift(item.name); id = item.parent_id;
  }
  return names.join(' / ');
}
export function categoryMatches(items, id, filter) {
  if (!filter) return true;
  if (filter === 'none') return id == null;
  const seen = new Set();
  while (id != null && !seen.has(Number(id))) {
    if (String(id) === String(filter)) return true;
    seen.add(Number(id));
    id = items.find(x => Number(x.id) === Number(id))?.parent_id;
  }
  return false;
}
export function sortedCategories(items) {
  return [...items].sort((a,b)=>categoryPath(items,a.id).localeCompare(categoryPath(items,b.id),'de') || Number(a.id)-Number(b.id));
}
export function categoryContent(panel, esc, icon) {
  const items = panel.refs.categories || [];
  return `<div class="toolbar"><button id="category-refresh">${icon('refresh')} Aktualisieren</button><button id="category-add" class="primary" ${panel.loaded?'':'disabled'}>${icon('plus')} Kategorie hinzufügen</button></div><div class="card"><p>Kategorien und Unterkategorien verwalten. Artikel können im Artikelstamm zugeordnet werden.</p>${!panel.loaded?'<p>Kategorien nicht geladen.</p>':sortedCategories(items).map(x=>`<div class="line"><ha-icon icon="${esc(x.icon||'mdi:folder-outline')}"></ha-icon><span style="flex:1"><strong>${esc(categoryPath(items,x.id))}</strong><br><small>${Number(x.article_count)||0} Artikel${x.description?' · '+esc(x.description):''}</small></span><button data-category-edit="${x.id}" aria-label="Kategorie bearbeiten">${icon('pencil-outline')}</button><button data-category-delete="${x.id}" aria-label="Kategorie löschen" ${x.article_count||items.some(y=>Number(y.parent_id)===Number(x.id))?'disabled':''}>${icon('delete-outline')}</button></div>`).join('')||'<p>Noch keine Kategorien vorhanden.</p>'}</div>`;
}
export function categoryEditor(panel, id, esc) {
  if (!panel.loaded) return;
  const items=panel.refs.categories||[], x=items.find(c=>Number(c.id)===id)||{};
  const d=panel.shadowRoot.querySelector('#editor');
  if(d.open) return;
  const candidates=sortedCategories(items).filter(c=>id===undefined||!categoryMatches(items,c.id,String(id)));
  d.innerHTML=`<form><h2>${id===undefined?'Kategorie hinzufügen':'Kategorie bearbeiten'}</h2><label>Name<input name="name" required maxlength="255" value="${esc(x.name||'')}"></label><label>Übergeordnete Kategorie<select name="parent_id"><option value="">Keine (Hauptkategorie)</option>${candidates.map(c=>`<option value="${c.id}" ${Number(x.parent_id)===Number(c.id)?'selected':''}>${esc(categoryPath(items,c.id))}</option>`).join('')}</select></label><label>MDI-Symbol (optional)<input name="icon" maxlength="100" placeholder="mdi:folder-outline" value="${esc(x.icon||'')}"></label><label>Beschreibung (optional)<textarea name="description" maxlength="2000" rows="3">${esc(x.description||'')}</textarea></label><div id="error" role="alert" class="warn"></div><div class="toolbar"><button type="submit" class="primary">Speichern</button><button type="button" id="cancel">Abbrechen</button></div></form>`;
  const f=d.querySelector('form');
  d.querySelector('#cancel').onclick=()=>d.close();
  f.onsubmit=async e=>{e.preventDefault();const data=Object.fromEntries(new FormData(f));data.parent_id=data.parent_id?Number(data.parent_id):null;if(id!==undefined)data.id=id;const buttons=f.querySelectorAll('button');buttons.forEach(b=>b.disabled=true);try{await panel._hass.callWS({type:'dodena_home_inventory/categories/save',data});d.close();panel.shopLoaded=false;panel.notice='Kategorie gespeichert.';await panel.loadArticles();}catch(err){d.querySelector('#error').textContent=err.message||'Speichern fehlgeschlagen.';buttons.forEach(b=>b.disabled=false);}};
  d.showModal();
}
export async function categoryDelete(panel,id) {
  if(!panel.loaded || !window.confirm('Kategorie wirklich löschen?')) return;
  try {await panel._hass.callWS({type:'dodena_home_inventory/categories/delete',category_id:id});panel.shopLoaded=false;panel.notice='Kategorie gelöscht.';await panel.loadArticles();} catch(err){panel.notice=err.message||'Löschen fehlgeschlagen.';panel.render();}
}
