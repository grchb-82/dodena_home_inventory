/* Explicit dm catalogue actions. External data is always treated as text. */
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
const ws=(p,op,args)=>p._hass.callWS({type:'dodena_home_inventory/dm/'+op,...args});
const sameGtin=(a,b)=>a&&b&&String(a).padStart(14,'0')===String(b).padStart(14,'0');

export function lookupKey(raw){
 const value=raw.trim(); if(!/^https?:/i.test(value))return value;
 const u=new URL(value);if(u.protocol!=='https:'||!['www.dm.de','dm.de'].includes(u.hostname)||u.username||u.password||u.port)throw Error('Bitte eine dm.de-Produktadresse verwenden.');
 const dan=u.pathname.match(/^\/(?:applink\/p\/d|product\/grid)\/(\d{7})(?:\/[^/]+)?\/?$/);if(dan)return dan[1];
 const gtin=u.pathname.match(/-p(\d{8,14})\.html$/);if(gtin)return gtin[1];throw Error('Produktkennung nicht im Link gefunden.');
}
export function packageHint(name){
 const match=String(name).match(/,\s*(\d{1,9}(?:[.,]\d{1,3})?)\s*(St(?:ück)?\.?|g|kg|ml|l)\s*$/i);
 if(!match||Number(match[1].replace(',','.'))<=0)return null;
 const u=match[2].toLowerCase();return {size:match[1].replace(',','.'),unit:u.startsWith('st')?'pcs':u};
}
function pick(rows){
 if(!Array.isArray(rows)||!rows.length)throw Error('Kein passender Artikel gefunden.');
 if(rows.length===1)return rows[0];
 const answer=prompt(rows.map((r,i)=>`${i+1}: ${r.name} · ${r.dan} · ${r.price??'Preis unbekannt'}`).join('\n')+'\nNummer des Artikels auswählen:');
 if(answer===null)return null;const idx=Number(answer)-1;if(!Number.isInteger(idx)||!rows[idx])throw Error('Ungültige Auswahl.');return rows[idx];
}
function markPrice(form,row){
 delete form.dataset.dmVerifiedDan; delete form.dataset.dmVerifiedPrice;
 if(row.price!=null&&row.price_checked_at){form.dataset.dmVerifiedDan=row.dan;form.dataset.dmVerifiedPrice=String(row.price);}
}
export function verifiedSelection(form){
 try{return lookupKey(form.elements.asin.value)===form.dataset.dmVerifiedDan&&form.elements.price.value.trim()!==''&&Number(form.elements.price.value.replace(',','.'))===Number(form.dataset.dmVerifiedPrice);}catch{return false;}
}
export async function dmOfferLookup(panel,dialog){
 const form=dialog.querySelector('form'),error=dialog.querySelector('#error'),button=dialog.querySelector('#dm-lookup');
 const value=form.elements.asin.value||prompt('dm-DAN, GTIN oder Produktname (keine Kundendaten)');if(!value)return false;
 button.disabled=true;
 try{
  const row=pick(await ws(panel,'lookup',{query:lookupKey(value)}));if(!row||!dialog.open||!form.isConnected||form.elements.shop.value!=='dm')return false;
  if(!confirm(`${row.name}\nDAN ${row.dan}\nGTIN ${row.gtin}\nPreis: ${row.price??'unbekannt'}\nProduktkennung und verfügbaren Preis übernehmen?`))return false;
  let oldDan;try{oldDan=lookupKey(form.elements.asin.value);}catch{}
  // Unknown price for a newly chosen product must not inherit a different product's price.
  if(row.price!=null)form.elements.price.value=row.price;
  else if(oldDan!==row.dan)form.elements.price.value='';
  form.elements.asin.value=row.dan;markPrice(form,row);
  error.textContent=(row.price==null?'Kein eindeutig zugeordneter Preis. Preis bitte prüfen.':'Preis übernommen; zum Speichern bestätigen.')+(row.purchasable==null?'':row.purchasable?' · laut Produktsuche kaufbar.':' · laut Produktsuche nicht kaufbar.');
  return true;
 }catch(e){error.textContent=e.message||'dm-Abfrage fehlgeschlagen.';return false;}finally{button.disabled=false;}
}

function reviewImport(panel,dialog,result,exact){
 const known=panel.real.find(p=>sameGtin(p.barcode,exact.gtin));
 const hint=packageHint(exact.name);
 if(known){
  result.replaceChildren();const info=document.createElement('p');info.textContent=`Artikel ${known.article_number} ist bereits vorhanden. Stammdaten bleiben unverändert.`;result.append(info);
  const add=document.createElement('button');add.type='button';add.textContent='dm-Bezugsquelle vorbereiten';add.onclick=()=>{dialog.close();panel.offerEditor(undefined,{shop:'dm',product_id:known.id,sku:exact.dan,price:exact.price,verified:exact,pack_size:hint&&hint.unit===known.unit?hint.size:'1'});};result.append(add);return;
 }
 result.innerHTML=`<h3>Importvorschlag prüfen</h3><p>${esc(exact.name)} · DAN ${esc(exact.dan)} · GTIN ${esc(exact.gtin)}</p>`;
 const choices=[['name','Artikelname',exact.name],['brand','Marke',exact.brand],['barcode','Barcode',exact.gtin],['description','Beschreibung',exact.description],['image_url','Produktbild (URL)',exact.image]];
 const checks=[];
 for(const [key,label,value] of choices){if(!value)continue;const line=document.createElement('label');line.className='check';const input=document.createElement('input');input.type='checkbox';input.checked=true;if(key==='name')input.disabled=true;const text=document.createElement('span');text.textContent=label+': '+String(value).slice(0,160);line.append(input,text);result.append(line);checks.push([key,value,input]);}
 const pack=document.createElement('label');pack.className='check';const packCheck=document.createElement('input');packCheck.type='checkbox';packCheck.checked=false;packCheck.disabled=!hint;pack.append(packCheck,document.createTextNode(hint?`Verpackungsinhalt als Vorschlag übernehmen: ${hint.size} ${panel.unitLabel(hint.unit)}`:'Verpackungsgröße nicht eindeutig erkannt; manuell festlegen.'));result.append(pack);
 const source=document.createElement('label');source.className='check';const sourceCheck=document.createElement('input');sourceCheck.type='checkbox';sourceCheck.checked=true;source.append(sourceCheck,document.createTextNode(`Nach Artikelspeicherung dm-Bezugsquelle vorbereiten (${exact.price==null?'Preis unbekannt':exact.price+' €'}).`));result.append(source);
 const next=document.createElement('button');next.type='button';next.textContent='Artikelentwurf öffnen';next.onclick=()=>{
  const fields=Object.fromEntries(checks.filter(([, ,input])=>input.checked).map(([key,value])=>[key,value]));
  if(packCheck.checked&&hint)fields.unit=hint.unit;
  const offer=sourceCheck.checked?{shop:'dm',sku:exact.dan,price:exact.price,verified:exact,pack_size:packCheck.checked&&hint?hint.size:'1',hint_unit:packCheck.checked?hint?.unit:null}:null;
  dialog.close();panel.articleEditor(undefined,fields,offer);
 };result.append(next);
}

export function dmImport(panel, initial=''){
 const dialog=panel.shadowRoot.querySelector('#editor');if(dialog.open)return;
 dialog.innerHTML=`<form><h2>dm-Artikel importieren</h2><label>Produktname, Barcode oder dm-Link<input name="query" maxlength="2048" value="${esc(initial)}" required></label><p>Nur Produktdaten eingeben, keine personenbezogenen Daten. Vorhandene Artikel werden nicht überschrieben.</p><button type="submit">Suchen</button><div id="dm-results"></div><p id="dm-error" role="alert"></p><button type="button" id="dm-cancel">Schließen</button></form>`;
 const form=dialog.querySelector('form'),results=dialog.querySelector('#dm-results'),error=dialog.querySelector('#dm-error');dialog.querySelector('#dm-cancel').onclick=()=>dialog.close();
 let generation=0;
 form.onsubmit=async e=>{e.preventDefault();const token=++generation,button=form.querySelector('[type=submit]');button.disabled=true;results.replaceChildren();error.textContent='';
 try{const rows=await ws(panel,'lookup',{query:lookupKey(form.elements.query.value)});if(!dialog.open||!form.isConnected||token!==generation)return;if(!rows.length){error.textContent='Keine Artikel gefunden.';return;}
  for(const row of rows){const div=document.createElement('div');div.className='line';const text=document.createElement('span');text.textContent=`${row.name} · ${row.brand} · ${row.price??'Preis unbekannt'}${row.purchasable===true?' · laut Suche kaufbar':''}`;div.append(text);const choose=document.createElement('button');choose.type='button';choose.textContent='Auswählen';choose.onclick=async()=>{choose.disabled=true;button.disabled=true;try{
   const exact=row.details?row:(await ws(panel,'details',{query:row.dan})).find(x=>x.dan===row.dan&&sameGtin(x.gtin,row.gtin));if(!exact)throw Error('Produktdetails konnten nicht eindeutig zugeordnet werden.');if(!dialog.open||!form.isConnected||token!==generation)return;
   // If the exact lookup found no price, retain only the price of this same search result.
   if(exact.price==null&&row.price!=null&&sameGtin(exact.gtin,row.gtin)&&exact.dan===row.dan)Object.assign(exact,{price:row.price,price_checked_at:row.price_checked_at});
   reviewImport(panel,dialog,results,exact);
  }catch(e){error.textContent=e.message;}finally{choose.disabled=false;button.disabled=false;}};div.append(choose);results.append(div);}
 }catch(e){error.textContent=e.message;}finally{button.disabled=false;}};dialog.showModal();
}
export function dmImportButton(panel,b){
 if(b.id==='dm-import'){dmImport(panel);return true;}
 if(b.dataset.dmAvailability){
  b.disabled=true;const dan=b.dataset.dmAvailability;
  ws(panel,'availability',{dan}).then(result=>alert('dm-Filialauskunft (Momentaufnahme, noch experimentell):\n'+(typeof result==='string'?result:JSON.stringify(result,null,2)))).catch(e=>alert(e.message||'Filialabfrage fehlgeschlagen.')).finally(()=>{b.disabled=false;});return true;
 }
 return false;
}
