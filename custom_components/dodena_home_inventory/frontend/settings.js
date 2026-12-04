/* Persistent, administrator-managed inventory preferences. No credentials. */
import {setDisplayPreferences} from './formatters.js?v=0114';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
const ws=(p,name,args={})=>p._hass.callWS({type:'dodena_home_inventory/'+name,...args});
const opt=(v,n,current)=>`<option value="${esc(v)}" ${String(v)===String(current??'')?'selected':''}>${esc(n)}</option>`;

export async function loadSettings(panel,full=false){
  if(panel.settingsLoading||!panel._hass)return;
  panel.settingsLoading=true;
  try {
    panel.inventorySettings=await ws(panel,'settings/get');
    setDisplayPreferences(panel.inventorySettings);
    if(full||panel.page==='settings'){
      const [refs, suppliers]=await Promise.all([ws(panel,'articles/list'),ws(panel,'email/suppliers/list')]);
      panel.settingsLocations=refs.locations||[];
      panel.settingsSuppliers=suppliers||[];
    }
    panel.settingsError='';
  } catch { panel.settingsError='Einstellungen oder Auswahllisten nicht verfügbar.'; }
  finally {panel.settingsLoading=false;if(panel.page==='settings'&&!panel.shadowRoot.querySelector('#editor')?.open)panel.render();}
}
function path(rows,id){const names=[],seen=new Set();while(id!=null&&!seen.has(id)){seen.add(id);const r=rows.find(x=>Number(x.id)===Number(id));if(!r)break;names.unshift(r.name);id=r.parent_id;}return names.join(' / ');}
export function settingsContent(panel){
 const s=panel.inventorySettings;
 if(!s||!Number.isInteger(s.forecast_days))return `<div class="card">${esc(panel.settingsError||'Einstellungen werden geladen …')} <button id="settings-refresh">Aktualisieren</button></div>`;
 const locations=(panel.settingsLocations||[]).filter(l=>!['building','floor'].includes(l.kind));
 const suppliers=[['','Nicht vorgeben'],['amazon','Amazon'],['kaufland','Kaufland'],['dm','dm'],...(panel.settingsSuppliers||[]).map(x=>['email:'+x.id,x.name])];
 const locale=[['auto','Home Assistant'],['de-DE','Deutsch (Deutschland)'],['en-GB','Englisch (Großbritannien)'],['en-US','Englisch (USA)']];
 const dates=[['auto','Automatisch'],['dmy','TT.MM.JJJJ'],['ymd','JJJJ-MM-TT'],['mdy','MM/TT/JJJJ']];
 return `<div class="card"><h2>Allgemein</h2><p>Oberflächentexte auf Deutsch. Zeitzone aus Home Assistant; Einkaufswährung EUR.</p>
 <label>Sprache für Zahlen und Datum<select id="setting-locale">${locale.map(([v,n])=>opt(v,n,s.display_locale||'auto')).join('')}</select></label>
 <label>Datumsformat<select id="setting-date">${dates.map(([v,n])=>opt(v,n,s.date_format||'auto')).join('')}</select></label>
 <label>Standardmengeneinheit<select id="setting-unit">${['pcs','g','kg','ml','l','m','m2'].map(u=>opt(u,panel.unitLabel(u),s.default_unit)).join('')}</select></label>
 <label>Standardlagerort<select id="setting-location">${opt('','Nicht vorgeben',s.default_location_id)}${locations.map(l=>opt(l.id,path(panel.settingsLocations,l.id),s.default_location_id)).join('')}${s.default_location_id&&!locations.some(l=>Number(l.id)===Number(s.default_location_id))?opt(s.default_location_id,'Nicht mehr verfügbar: #'+s.default_location_id,s.default_location_id):''}</select></label>
 <label>Standardhändler<select id="setting-shop">${suppliers.map(([v,n])=>opt(v,n,s.default_shop)).join('')}${s.default_shop&&!suppliers.some(([v])=>v===s.default_shop)?opt(s.default_shop,'Nicht mehr verfügbar',s.default_shop):''}</select></label>
 <h2>Statistik und MHD</h2>${[['forecast_days','Prognosezeitraum (Tage)',7,90],['minimum_days','Mindestbeobachtung (Tage)',7,90],['expiry_days','MHD-Warnzeitraum (Tage)',1,365]].map(([k,label,min,max])=>`<label>${label}<input id="setting-${k}" type="number" min="${min}" max="${max}" value="${esc(s[k])}"></label>`).join('')}
 <h2>dm</h2><label>Bevorzugte Filiale (Kennung aus Filialsuche)<input id="setting-store" readonly value="${esc(s.dm_store_id)}"></label><div class="toolbar"><button id="settings-store-search">dm-Markt suchen</button><button id="settings-store-clear">Auswahl entfernen</button></div>
 <div class="toolbar"><button id="settings-save" class="primary">Einstellungen speichern</button><button id="settings-refresh">Neu laden</button></div><p id="settings-result" role="status">${esc(panel.settingsError||'')}</p></div>
 <div class="card"><h2>Benachrichtigungen</h2><p>Die HA-Ereignisse für Bestandsänderungen, Mindestbestand und Nachbestellbedarf bleiben aktiv. Eigene Benachrichtigungen über HA-Automationen konfigurieren.</p></div>
 <div class="card"><h2>Support und Sicherheit</h2><p>Support: <a href="mailto:support@dodena.de">support@dodena.de</a></p><p>MIT · ZXing (Apache-2.0) und weitere Hinweise: <a href="https://github.com/grchb-82/dodena_home_inventory/blob/main/THIRD_PARTY_NOTICES.md" target="_blank" rel="noopener noreferrer">THIRD_PARTY_NOTICES.md</a>. Die Datenbankverbindung und Berechtigungen werden im HA-Integrationsdialog verwaltet.</p></div>`;
}
export function settingsButton(panel,b){
 if(b.id==='settings-refresh'){loadSettings(panel,true);return true;}
 if(b.id==='settings-store-clear'){panel.shadowRoot.querySelector('#setting-store').value='';return true;}
 if(b.id==='settings-store-search'){
  const city=prompt('Ort oder Postleitzahl (keine private Adresse)');if(!city)return true;
  const result=panel.shadowRoot.querySelector('#settings-result');b.disabled=true;
  ws(panel,'dm/stores',{location:city}).then(rows=>{if(!b.isConnected)return;if(!rows.length){result.textContent='Kein Markt gefunden.';return;}const message=rows.map(r=>`${r.storeId}: ${r.city}, ${r.street}`).join('\n');const id=prompt(message+'\nFilial-ID wählen:');if(rows.some(r=>r.storeId===id))panel.shadowRoot.querySelector('#setting-store').value=id;}).catch(e=>{result.textContent=e.message;}).finally(()=>{b.disabled=false;});return true;
 }
 if(b.id!=='settings-save')return false;
 const root=panel.shadowRoot,get=k=>root.querySelector('#setting-'+k).value;
 const data={forecast_days:Number(get('forecast_days')),minimum_days:Number(get('minimum_days')),expiry_days:Number(get('expiry_days')),default_unit:get('unit'),default_location_id:get('location')?Number(get('location')):null,dm_store_id:get('store').trim(),default_shop:get('shop'),display_locale:get('locale'),date_format:get('date')};
 b.disabled=true;const result=root.querySelector('#settings-result');
 ws(panel,'settings/save',{data}).then(s=>{panel.inventorySettings=s;setDisplayPreferences(s);result.textContent='Einstellungen gespeichert.';}).catch(e=>{result.textContent=e.message||'Speichern fehlgeschlagen.';}).finally(()=>{b.disabled=false;});return true;
}
