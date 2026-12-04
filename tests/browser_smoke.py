"""Optional Chromium smoke test with mocked HA WebSocket (requires playwright)."""
from pathlib import Path
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parents[1]/'custom_components/dodena_home_inventory/frontend'
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium' if Path('/usr/bin/chromium').exists() else None,args=['--no-sandbox'])
    page=browser.new_page(); page.set_default_timeout(20000)
    errors=[]
    page.on('pageerror',lambda e: errors.append(str(e)))
    import base64
    def data_url(source):
        return 'data:text/javascript;base64,'+base64.b64encode(source.encode()).decode()
    # Resolve modules bottom-up so imports in data URLs remain valid.
    def module_url(name, dependencies=None):
        source = (root/name).read_text()
        for path, target in (dependencies or {}).items():
            source = source.replace(path, target)
        return data_url(source)
    category_url = module_url('categories.js')
    formatter_url = module_url('formatters.js')
    fmt = {'./formatters.js?v=0114':formatter_url}
    stock_url = module_url('stock-advanced.js', {**fmt,'./categories.js?v=019':category_url})
    plan_url = module_url('replenishment.js')
    automation_url = module_url('automation.js')
    orders_url = module_url('orders.js',fmt)
    rules_url = module_url('rules.js',fmt)
    dm_url = module_url('dm.js')
    settings_url = module_url('settings.js',fmt)
    decoder_url = module_url('camera-decoder.js', {'./vendor/zxing.js?v=0115': module_url('vendor/zxing.js')})
    camera_url = module_url('camera.js', {'./camera-decoder.js?v=0115':decoder_url})
    identifier_url = module_url('identifiers.js', {'./dm.js?v=0115':dm_url,'./camera.js?v=0115':camera_url})
    statistics_url = module_url('statistics.js',fmt)
    clipboard_url = module_url('clipboard.js')
    panel_url = module_url('panel-v0115.js', {**fmt,
        './categories.js?v=018':category_url,'./stock-advanced.js?v=0114':stock_url,
        './orders.js?v=0114':orders_url,'./automation.js?v=0114':automation_url,
        './replenishment.js?v=0114':plan_url,'./rules.js?v=0114':rules_url,
        './identifiers.js?v=0115':identifier_url,'./statistics.js?v=0115':statistics_url, './dm.js?v=0115':dm_url,'./settings.js?v=0115':settings_url,
        './clipboard.js?v=0114':clipboard_url})
    html='''<script type="module">\nimport \'/panel-v0115.js\';\nconst panel=document.createElement(\'dodena-inventory-panel-v0115\');\nconst categories=[{id:1,name:\'Haushalt\',parent_id:null,article_count:0},{id:2,name:\'Filter\',parent_id:1,article_count:1}];\nconst products=[{id:1,name:\'Filter A\',article_number:\'ART-1\',unit:\'pcs\',category_id:2,active:true,min_stock:\'2.250\',target_stock:\'10.500\'}];\npanel.hass={locale:{language:'de-DE'},config:{time_zone:'Europe/Berlin'},states:{'binary_sensor.dishwasher':{state:'off'}},callService:async(domain,service,data)=>{window.scanCalls??=[];window.scanCalls.push({domain,service,data});await new Promise(r=>setTimeout(r,80));},callWS:async m=>{if(m.type.endsWith('/statistics/list')){window.lastStats=m;return {start:m.start||'2026-11-05',end:m.end||'2026-12-04',today:'2026-12-04',products,categories,locations:[{id:1,name:'Keller',parent_id:null},{id:2,name:'Küche',parent_id:null}],summary:{active:1,empty:0,below_minimum:0,reorder:0,expired:0,expiring:0,estimated_value:'12.50',unknown_value_articles:0,no_consumption:0},articles:[{id:1,name:'Filter A',article_number:'ART-1',unit:'pcs',active:true,stock:'5',consumption:'0.25',previous_consumption:'0',daily_average:'0.008333',forecast:null}],series:m.product_id?[{date:'2026-12-04',consumption:'0.25',stock:'5'}]:[],costs:{known_total:'12.50',previous_known_total:'0',unknown_positions:0,suppliers:[{name:'Amazon',value:'12.50'}],products:[{name:'Filter A',value:'12.50',unknown:0}],series:[{date:'2026-12-04',value:'12.50'}]}};}if(m.type.includes('/identifiers/')){window.identifierRows??=[];const op=m.type.split('/').pop();if(op==='list')return window.identifierRows;if(op==='save'){let row={...m.data,id:window.identifierRows.length+1};if(!row.code)row.code='qr-test-location';window.identifierRows.push(row);return row;}if(op==='delete'){window.identifierRows=window.identifierRows.filter(x=>x.id!==m.data.id);return {ok:true};}if(op==='last_tag')return {code:'nfc-test',time:new Date().toISOString()};if(op==='qr')return [[false,false,false],[false,true,false],[false,false,false]];if(op==='lookup'){if(m.data.code==='4006381333931')return {product_id:1,location_id:null};if(m.data.code==='qr-test-location')return {product_id:null,location_id:2};if(m.data.code==='nfc-test')return {product_id:1,location_id:null};throw Error('Kennung nicht gefunden');}}if(m.type.endsWith('/rules/list'))return window.savedRules||[];if(m.type.endsWith('/rules/save')){window.lastRule=m.data;window.savedRules=[{...m.data,id:'r1',location_id:m.data.location_id||1}];return {id:'r1'};}if(m.type.endsWith('/rules/disable')){window.savedRules[0].enabled=false;return {id:'r1'};}if(m.type.endsWith('/rules/delete')){window.savedRules=[];return {id:'r1'};}if(m.type.endsWith('/orders/list'))return window.savedOrders||[];if(m.type.endsWith('/orders/create')){window.lastOrder=m.data;window.savedOrders=[{id:1,supplier_name:'Amazon',status:m.data.status,external_ref:m.data.external_ref,created_at:'2026-12-03',items:[{id:1,product_name:'Filter A',article_number:'ART-1',quantity:'3',received_quantity:'0',unit:'pcs',location_id:m.data.items[0].location_id}]}];return {id:1};}if(m.type.endsWith('/orders/receive')){window.lastReceipt=m.data;window.savedOrders[0].items[0].received_quantity=m.data.amount;window.savedOrders[0].status='partially_received';return {ok:true};}if(m.type.endsWith('/orders/status')){window.savedOrders[0].status=m.data.status;return {ok:true};}if(m.type.endsWith(\'/replenishment/list\'))return [{product_id:1,name:'Filter A',article_number:'ART-1',unit:'pcs',stock:'0',pending:'0',need:window.planNeed||'4',blocked:false,scopes:[{location_id:null,stock:'0',min_stock:'2',target_stock:'4',need:window.planNeed||'4'}],options:[{id:10,supplier_id:20,sku:'B09DSY4Z2T',pack_size:'3',price:'14.44',packs:2,quantity:'6',total_price:'28.88'}]}];if(m.type.endsWith(\'/articles/list\'))return {products,categories,locations:[{id:1,name:'Keller',parent_id:null},{id:2,name:'Küche',parent_id:null}],ha_areas:[]};if(m.type.endsWith(\'/categories/save\')){if(m.data.id){Object.assign(categories.find(x=>x.id===m.data.id),m.data);return {id:m.data.id};}categories.push({...m.data,id:3,article_count:0});return {id:3};}if(m.type.endsWith(\'/categories/delete\')){categories.splice(categories.findIndex(x=>x.id===m.category_id),1);return {id:m.category_id};}if(m.type.endsWith(\'/stock/list\'))return [{...products[0],qty:'5'}];if(m.type.endsWith(\'/stock/details\'))return {lots:[{id:1,product_id:1,location_id:1,quantity:'5',expires_on:'2027-01-01',batch_number:'A'}],policies:[],history:[{id:1,product_id:1,product_name:'Filter A',location_id:1,quantity_delta:'-0.250',operation:'consume',actor_id:'testuser',created_at:'2026-12-04T18:08:54',note:''}],actor_names:{testuser:'Testbenutzer'}};if(m.type.endsWith(\'/stock/advanced\')){window.lastBooking=m.data;return {ok:true};}if(m.type.endsWith(\'/amazon/list\'))return [{id:10,product_id:1,supplier_id:20,name:products[0].name,article_number:products[0].article_number,unit: \'pcs\',sku:\'B09DSY4Z2T\',pack_size:3,price:14.44,active:true,shop:\'amazon\'}];return [];}};\ndocument.body.append(panel);\n</script>'''
    page.set_content(html.replace('/panel-v0115.js',panel_url))
    page.locator('[data-page="categories"]').first.click()
    page.get_by_text('Haushalt / Filter',exact=True).wait_for()
    page.locator('#category-add').click()
    page.locator('dialog input[name=name]').fill('Batterien')
    page.locator('dialog select[name=parent_id]').select_option('1')
    page.locator('dialog button[type=submit]').click()
    page.get_by_text('Haushalt / Batterien',exact=True).wait_for()
    page.locator('[data-category-edit="3"]').click()
    page.locator('dialog input[name=name]').fill('Batterien AA')
    page.locator('dialog button[type=submit]').click()
    page.get_by_text('Haushalt / Batterien AA',exact=True).wait_for()
    page.on('dialog',lambda d:d.accept())
    page.locator('[data-category-delete="3"]').click()
    page.get_by_text('Haushalt / Batterien AA',exact=True).wait_for(state='detached')
    assert page.locator('[data-category-delete="2"]').is_disabled()
    page.locator('[data-page="products"]').first.click()
    page.get_by_text('Filter A',exact=True).wait_for()
    page.locator('#article-category').select_option('1')
    assert page.get_by_text('Filter A',exact=True).is_visible()
    page.locator('#article-category').select_option('none')
    assert not page.get_by_text('Filter A',exact=True).is_visible()
    page.locator('#article-category').select_option('')
    page.locator('[data-edit="1"]').click()
    assert page.locator('dialog select[name=category_id]').input_value()=='2'
    page.locator('dialog #cancel').click()
    page.locator('[data-page="shopping"]').first.click()
    page.locator('#plan-open').click()
    assert page.locator('[data-plan-product="1"]').input_value()=='10'
    page.evaluate("window.planNeed='5'")
    page.locator('#plan-apply').click()
    page.get_by_text('Bedarf oder Bezugsquelle inzwischen geändert.',exact=False).wait_for()
    page.evaluate("window.planNeed='4'")
    page.locator('#plan-apply').click()
    assert page.locator('[data-cart="10"]').input_value()=='2'
    page.locator('#plan-open').click()
    assert page.get_by_text('Artikel bereits in der Einkaufsliste.',exact=True).is_visible()
    page.locator('#plan-close').click()
    page.locator('[data-cart-remove="10"]').click()
    page.locator('#shopping-add').click()
    page.locator('#picker-category').select_option('1')
    assert page.locator('[data-picker-add="10"]').is_visible()
    page.locator('#picker-category').select_option('none')
    assert not page.locator('[data-picker-add="10"]').is_visible()
    page.locator('#picker-category').select_option('2')
    page.locator('[data-picker-add="10"]').click()
    page.locator('#picker-done').click()
    assert page.locator('[data-cart="10"]').input_value()=='1'
    page.locator('[data-order-create="amazon"]').click()
    page.locator('dialog select[name=status]').select_option('ordered')
    page.locator('dialog input[name=external_ref]').fill('ABC-123')
    page.locator('dialog select[name=loc_0]').select_option('2')
    page.locator('dialog button[type=submit]').click()
    page.get_by_text('#1 · Amazon',exact=True).wait_for()
    assert page.evaluate('window.lastOrder.items[0].location_id')==2
    assert page.evaluate('window.lastOrder.items[0].packs')==1
    page.locator('[data-order-receive="1"]').click()
    page.locator('dialog input[name=amount]').fill('2')
    page.locator('dialog button[type=submit]').click()
    page.get_by_text('Teilweise geliefert',exact=False).wait_for()
    assert page.evaluate('window.lastReceipt.amount')=='2'
    assert page.evaluate('window.lastReceipt.location_id')==2
    page.locator('[data-order-status="cancelled"]').click()
    page.get_by_text('Storniert',exact=False).wait_for()
    page.locator('[data-page="stock"]').first.click()
    page.locator('[data-stock-expand="1"]').click()
    page.locator('[data-stock-action="transfer"]').click()
    page.locator('dialog input[name=amount]').fill('2')
    page.locator('dialog select[name=destination_id]').select_option('2')
    page.locator('dialog button[type=submit]').click()
    page.wait_for_function('window.lastBooking !== undefined')
    assert page.evaluate('window.lastBooking.destination_id')==2
    assert page.evaluate('window.lastBooking.amount')=='2'
    page.locator('[data-page="automation"]').first.click()
    page.locator('#rule-add').click()
    page.locator('dialog input[name=name]').fill('Dishwasher tabs')
    page.locator('dialog input[name=entity_id]').fill('binary_sensor.dishwasher')
    page.locator('dialog input[name=from_state]').fill('off')
    page.locator('dialog input[name=to_state]').fill('on')
    page.locator('dialog select[name=article_number]').select_option('ART-1')
    page.locator('dialog select[name=location_id]').select_option('2')
    assert not page.locator('dialog input[name=enabled]').is_checked()
    assert not page.locator('#rule-dest').is_visible()
    page.locator('dialog button[type=submit]').click()
    page.get_by_text('Dishwasher tabs',exact=True).wait_for()
    assert page.evaluate('window.lastRule.enabled') is False
    assert page.evaluate('window.lastRule.location_id')==2
    page.locator('[data-rule-edit="r1"]').click()
    page.locator('dialog input[name=enabled]').check()
    page.locator('dialog button[type=submit]').click()
    page.locator('[data-rule-disable="r1"]').click()
    page.locator('[data-rule-disable="r1"]').wait_for(state='detached')
    page.locator('[data-rule-delete="r1"]').click()
    page.get_by_text('Keine Regeln eingerichtet.',exact=True).wait_for()
    assert page.locator('header b').inner_text()=='HOME INVENTORY'
    assert page.locator('header small').inner_text()=='by DODENA · v0.1.15'
    page.locator('[data-page="settings"]').first.click()
    assert page.get_by_text('0.1.15',exact=True).is_visible()
    # New identification flow. Scanner Enter identifies only; booking requires its own confirmation.
    page.locator('[data-page="scan"]').first.click()
    page.get_by_text('Barcode / QR / NFC',exact=True).wait_for()
    page.locator('#scan-add').click()
    page.locator('dialog input[name=code]').fill('4006381333931')
    page.locator('dialog select[name=product_id]').select_option('1')
    assert page.locator('dialog select[name=location_id]').is_disabled()
    page.locator('dialog button[type=submit]').click()
    page.get_by_text('BARCODE · 4006381333931',exact=True).wait_for()
    page.locator('#scan-add').click()
    page.locator('dialog select[name=kind]').select_option('qr')
    page.locator('dialog select[name=location_id]').select_option('2')
    page.locator('dialog button[type=submit]').click()
    page.get_by_text('QR · qr-test-location',exact=True).wait_for()
    # Capture an NFC scan from the HA tag event API. It is not a stock transaction.
    page.locator('#scan-add').click()
    page.locator('#scan-tag').click()
    page.wait_for_function("document.querySelector('dodena-inventory-panel-v0115').shadowRoot.querySelector('dialog input[name=code]').value==='nfc-test'")
    assert page.locator('dialog select[name=kind]').input_value() == 'nfc'
    assert not page.locator('dialog select[name=location_id]').is_disabled()
    page.locator('dialog select[name=product_id]').select_option('1')
    page.locator('dialog button[type=submit]').click()
    page.get_by_text('NFC · nfc-test',exact=True).wait_for()
    page.locator('#scan-open').click()
    lookup=page.locator('#scan-lookup-form')
    booking=page.locator('#scan-booking-form')
    lookup.locator('input[name=code]').fill('4006381333931')
    lookup.locator('input[name=code]').press('Enter')
    page.get_by_text('Kennung erkannt.',exact=False).wait_for()
    assert booking.locator('select[name=product_id]').input_value()=='1'
    assert page.evaluate('(window.scanCalls||[]).length')==0
    lookup.locator('select[name=kind]').select_option('qr')
    lookup.locator('input[name=code]').fill('qr-test-location')
    lookup.locator('button[type=submit]').click()
    page.wait_for_function("document.querySelector('dodena-inventory-panel-v0115').shadowRoot.querySelector('#scan-booking-form select[name=location_id]').value==='2'")
    assert booking.locator('select[name=product_id]').input_value()=='1'
    assert page.evaluate('(window.scanCalls||[]).length')==0
    # An unrecognized code must clear stale selections, not book the old item.
    lookup.locator('input[name=code]').fill('unknown-tag')
    lookup.locator('button[type=submit]').click()
    page.get_by_text('Kennung nicht gefunden',exact=True).wait_for()
    assert booking.locator('select[name=product_id]').input_value()==''
    assert booking.locator('select[name=location_id]').input_value()==''
    booking.locator('select[name=product_id]').select_option('1')
    booking.locator('select[name=location_id]').select_option('2')
    booking.locator('input[name=quantity]').fill('0,25')
    booking.locator('input[name=quantity]').press('Enter')
    assert page.evaluate('(window.scanCalls||[]).length')==0
    assert not booking.locator('select[name=destination_id]').is_visible()
    booking.locator('select[name=operation]').select_option('transfer')
    assert booking.locator('select[name=destination_id]').is_visible()
    booking.locator('select[name=operation]').select_option('consume')
    # A click and immediate second dispatch must produce exactly one request.
    page.locator('#scan-book').evaluate("b=>{b.click();b.click();}")
    page.get_by_text('Bestand gebucht.',exact=True).wait_for()
    assert page.evaluate('window.scanCalls.length')==1
    assert page.evaluate('window.scanCalls[0].service')=='consume'
    assert page.evaluate('window.scanCalls[0].data.quantity')=='0,25'
    assert page.evaluate('window.scanCalls[0].data.location_id')==2
    page.locator('[data-scan-delete="3"]').click()
    page.get_by_text('NFC · nfc-test',exact=True).wait_for(state='detached')
    assert page.evaluate('window.scanCalls.length')==1
    # Global values remain visible even without a local policy.
    page.locator('[data-page="stock"]').first.click()
    page.get_by_text('Filter A',exact=False).first.wait_for()
    if page.locator('[data-stock-expand="1"]').get_attribute('aria-expanded') != 'true':
        page.locator('[data-stock-expand="1"]').click()
    page.get_by_text('Artikelvorgabe: Min. 2,25 / Soll 10,5',exact=False).wait_for()
    page.get_by_text('04.12.2026 18:08:54',exact=True).wait_for()
    page.get_by_text('Testbenutzer',exact=True).wait_for()
    page.get_by_text('-0,25',exact=True).wait_for()
    page.locator('[data-stock-action="policy"]').first.click()
    assert page.locator('dialog input[name=min_stock]').input_value() == '2.250'
    assert page.locator('dialog input[name=target_stock]').input_value() == '10.500'
    page.get_by_text('Keine lokale Vorgabe.',exact=False).wait_for()
    page.locator('#cancel-stock').click()
    page.locator('[data-page="stats"]').first.click()
    page.get_by_text('Verbrauch & Reichweite',exact=True).wait_for()
    page.locator('#stats-preset').select_option('month')
    assert page.locator('#stats-filter input[name=start]').input_value() == '2026-12-01'
    page.locator('#stats-filter select[name=product_id]').select_option('1')
    page.locator('#stats-filter button[type=submit]').click()
    page.get_by_text('Bestandsverlauf (rekonstruiert)',exact=True).wait_for()
    assert page.evaluate('window.lastStats.product_id') == 1
    assert page.evaluate('window.lastStats.start') == '2026-12-01'
    assert page.get_by_role('img',name='Tagesverbrauch').is_visible()
    # New settings and catalogue flows use a simulated HA response, not the live dm API.
    page.evaluate("""() => {
      const p=document.querySelector('dodena-inventory-panel-v0115');
      const orig=p._hass.callWS;
      window.prefs={forecast_days:30,minimum_days:7,expiry_days:30,default_unit:'pcs',default_location_id:null,dm_store_id:'',default_shop:'',display_locale:'auto',date_format:'auto'};
      window.dmProduct={dan:'1194478',gtin:'4070765020694',name:'Denkmit Test, 40 St.',brand:'Denkmit',price:'3.75',price_checked_at:'2026-12-04T20:00:00Z',description:'Testbeschreibung',image:'',details:true,purchasable:true};
      p._hass.callWS=async m=>{
        if(m.type.endsWith('/settings/get'))return window.prefs;
        if(m.type.endsWith('/settings/save')){window.prefs=m.data;return m.data;}
        if(m.type.endsWith('/dm/lookup')){window.lastDmQuery=m.query;return [window.dmProduct];}
        return orig(m);
      };
    }""")
    page.locator('[data-page="settings"]').first.click()
    page.locator('#setting-forecast_days').wait_for()
    page.locator('#setting-forecast_days').fill('60')
    page.locator('#setting-expiry_days').fill('14')
    page.locator('#setting-unit').select_option('g')
    page.locator('#setting-shop').select_option('dm')
    page.locator('#settings-save').click()
    page.get_by_text('Einstellungen gespeichert.',exact=True).wait_for()
    assert page.evaluate('window.prefs.forecast_days')==60
    assert page.evaluate('window.prefs.expiry_days')==14
    assert page.evaluate('window.prefs.default_shop')=='dm'
    assert page.locator('a[href="mailto:support@dodena.de"]').count()>0
    page.locator('[data-page="products"]').first.click()
    page.locator('#dm-import').click()
    page.locator('dialog input[name=query]').fill('https://www.dm.de/product/grid/1194478')
    page.locator('dialog button[type=submit]').click()
    page.get_by_role('button',name='Auswählen',exact=True).click()
    page.get_by_text('Importvorschlag prüfen',exact=True).wait_for()
    assert page.evaluate('window.lastDmQuery')=='1194478'
    page.get_by_role('button',name='Artikelentwurf öffnen',exact=True).click()
    assert page.locator('dialog input[name=name]').input_value()=='Denkmit Test, 40 St.'
    assert page.locator('dialog input[name=barcode]').input_value()=='4070765020694'
    assert page.locator('dialog select[name=unit]').input_value()=='g'
    page.locator('dialog #cancel').click()
    print('Chromium settings persistence and dm import preview passed')
    # Simulate the documented final Shopping Connector v0.3.0 protocol.
    page.evaluate("""() => {
      const p=document.querySelector('dodena-inventory-panel-v0115');
      const orig=p._hass.callWS;
      p._hass.callWS=async m=> m.type.endsWith('/dm/list') ? [{id:11,product_id:1,supplier_id:21,name:'dm Test',article_number:'ART-1',unit:'pcs',sku:'1194478',pack_size:'40',price:'3.75',active:true,shop:'dm',dm_price_checked_at:'2026-12-04T20:00:00Z'}] : orig(m);
      window.dmJobs=[];
      // Synthetic same-origin message delivery for this opaque-origin fixture.
      window.postMessage=(data,target)=>{if(target!==location.origin)throw Error('Unexpected target origin');queueMicrotask(()=>window.dispatchEvent(new MessageEvent('message',{data,source:window,origin:location.origin})));};
      window.addEventListener('message',e=>{
        const d=e.data;
        if(e.source!==window || e.origin!==location.origin || d?.channel!=='dodena-shopping-v1'||d.type!=='fill')return;
        window.dmJobs.push(d);
        window.postMessage({channel:d.channel,type:'accepted',requestId:d.requestId},location.origin);
        setTimeout(()=>window.postMessage({channel:d.channel,type:'result',requestId:d.requestId,message:'Test: Mengen bestätigt.'},location.origin),100);
      });
    }""")
    page.locator('[data-page="shopping"]').first.click()
    page.locator('#shopping-add').click()
    page.locator('[data-picker-add="11"]').click()
    # Close the picker if its existing workflow leaves it open.
    if page.locator('dialog').evaluate('(d)=>d.open'):
        page.locator('dialog').evaluate('(d)=>d.close()')
    page.locator('[data-cart="11"]').fill('3')
    page.locator('#dm-cart').evaluate('(b)=>{b.click();b.click();}')
    page.get_by_text('dm: Test: Mengen bestätigt.',exact=True).wait_for()
    assert page.evaluate('window.dmJobs.length')==1
    assert page.evaluate('window.dmJobs[0].shop')=='dm'
    assert page.evaluate('window.dmJobs[0].items')==[{'id':'1194478','amount':3}]
    assert page.evaluate('window.dmJobs[0].requestId.length')==32
    print('Chromium dm connector protocol and duplicate click protection passed')

    assert not errors,errors
    browser.close()
print('Chromium category CRUD, article and shopping filters, replenishment (including stale plan and duplicate protection), stock transfer, order capture, partial receipt, cancellation, graphical rules CRUD, scanner assignment and confirmation, and version smoke passed')
