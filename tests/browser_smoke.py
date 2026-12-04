"""Optional Chromium smoke test with mocked HA WebSocket (requires playwright)."""
from pathlib import Path
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parents[1]/'custom_components/dodena_home_inventory/frontend'
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium' if Path('/usr/bin/chromium').exists() else None,args=['--no-sandbox'])
    page=browser.new_page(); page.set_default_timeout(5000)
    errors=[]
    page.on('pageerror',lambda e: errors.append(str(e)))
    import base64
    def data_url(source):
        return 'data:text/javascript;base64,'+base64.b64encode(source.encode()).decode()
    category_url=data_url((root/'categories.js').read_text())
    stock_url=data_url((root/'stock-advanced.js').read_text().replace('./categories.js?v=019',category_url))
    plan_url=data_url((root/'replenishment.js').read_text())
    automation_url=data_url((root/'automation.js').read_text())
    orders_url=data_url((root/'orders.js').read_text())
    rules_url=data_url((root/'rules.js').read_text())
    identifier_url=data_url((root/'identifiers.js').read_text())
    panel_url=data_url((root/'panel-v0113scan.js').read_text().replace('./categories.js?v=018',category_url).replace('./stock-advanced.js?v=0113',stock_url).replace('./orders.js?v=0113',orders_url).replace('./automation.js?v=0112',automation_url).replace('./replenishment.js?v=0110',plan_url).replace('./rules.js?v=0113',rules_url).replace('./identifiers.js?v=0113',identifier_url))
    html='''<script type="module">\nimport \'/panel-v0113scan.js\';\nconst panel=document.createElement(\'dodena-inventory-panel-v0113scan\');\nconst categories=[{id:1,name:\'Haushalt\',parent_id:null,article_count:0},{id:2,name:\'Filter\',parent_id:1,article_count:1}];\nconst products=[{id:1,name:\'Filter A\',article_number:\'ART-1\',unit:\'pcs\',category_id:2,active:true,min_stock:\'0\',target_stock:\'1\'}];\npanel.hass={states:{'binary_sensor.dishwasher':{state:'off'}},callService:async(domain,service,data)=>{window.scanCalls??=[];window.scanCalls.push({domain,service,data});await new Promise(r=>setTimeout(r,80));},callWS:async m=>{if(m.type.includes('/identifiers/')){window.identifierRows??=[];const op=m.type.split('/').pop();if(op==='list')return window.identifierRows;if(op==='save'){let row={...m.data,id:window.identifierRows.length+1};if(!row.code)row.code='qr-test-location';window.identifierRows.push(row);return row;}if(op==='delete'){window.identifierRows=window.identifierRows.filter(x=>x.id!==m.data.id);return {ok:true};}if(op==='last_tag')return {code:'nfc-test',time:new Date().toISOString()};if(op==='qr')return [[false,false,false],[false,true,false],[false,false,false]];if(op==='lookup'){if(m.data.code==='4006381333931')return {product_id:1,location_id:null};if(m.data.code==='qr-test-location')return {product_id:null,location_id:2};if(m.data.code==='nfc-test')return {product_id:1,location_id:null};throw Error('Kennung nicht gefunden');}}if(m.type.endsWith('/rules/list'))return window.savedRules||[];if(m.type.endsWith('/rules/save')){window.lastRule=m.data;window.savedRules=[{...m.data,id:'r1',location_id:m.data.location_id||1}];return {id:'r1'};}if(m.type.endsWith('/rules/disable')){window.savedRules[0].enabled=false;return {id:'r1'};}if(m.type.endsWith('/rules/delete')){window.savedRules=[];return {id:'r1'};}if(m.type.endsWith('/orders/list'))return window.savedOrders||[];if(m.type.endsWith('/orders/create')){window.lastOrder=m.data;window.savedOrders=[{id:1,supplier_name:'Amazon',status:m.data.status,external_ref:m.data.external_ref,created_at:'2026-12-03',items:[{id:1,product_name:'Filter A',article_number:'ART-1',quantity:'3',received_quantity:'0',unit:'pcs',location_id:m.data.items[0].location_id}]}];return {id:1};}if(m.type.endsWith('/orders/receive')){window.lastReceipt=m.data;window.savedOrders[0].items[0].received_quantity=m.data.amount;window.savedOrders[0].status='partially_received';return {ok:true};}if(m.type.endsWith('/orders/status')){window.savedOrders[0].status=m.data.status;return {ok:true};}if(m.type.endsWith(\'/replenishment/list\'))return [{product_id:1,name:'Filter A',article_number:'ART-1',unit:'pcs',stock:'0',pending:'0',need:window.planNeed||'4',blocked:false,scopes:[{location_id:null,stock:'0',min_stock:'2',target_stock:'4',need:window.planNeed||'4'}],options:[{id:10,supplier_id:20,sku:'B09DSY4Z2T',pack_size:'3',price:'14.44',packs:2,quantity:'6',total_price:'28.88'}]}];if(m.type.endsWith(\'/articles/list\'))return {products,categories,locations:[{id:1,name:'Keller',parent_id:null},{id:2,name:'Küche',parent_id:null}],ha_areas:[]};if(m.type.endsWith(\'/categories/save\')){if(m.data.id){Object.assign(categories.find(x=>x.id===m.data.id),m.data);return {id:m.data.id};}categories.push({...m.data,id:3,article_count:0});return {id:3};}if(m.type.endsWith(\'/categories/delete\')){categories.splice(categories.findIndex(x=>x.id===m.category_id),1);return {id:m.category_id};}if(m.type.endsWith(\'/stock/list\'))return [{...products[0],qty:'5'}];if(m.type.endsWith(\'/stock/details\'))return {lots:[{id:1,product_id:1,location_id:1,quantity:'5',expires_on:'2027-01-01',batch_number:'A'}],policies:[],history:[]};if(m.type.endsWith(\'/stock/advanced\')){window.lastBooking=m.data;return {ok:true};}if(m.type.endsWith(\'/amazon/list\'))return [{id:10,product_id:1,supplier_id:20,name:products[0].name,article_number:products[0].article_number,unit: \'pcs\',sku:\'B09DSY4Z2T\',pack_size:3,price:14.44,active:true,shop:\'amazon\'}];return [];}};\ndocument.body.append(panel);\n</script>'''
    page.set_content(html.replace('/panel-v0113scan.js',panel_url))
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
    assert page.locator('header small').inner_text()=='by DODENA · v0.1.13'
    page.locator('[data-page="settings"]').first.click()
    assert page.get_by_text('0.1.13',exact=True).is_visible()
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
    page.wait_for_function("document.querySelector('dodena-inventory-panel-v0113scan').shadowRoot.querySelector('dialog input[name=code]').value==='nfc-test'")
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
    page.wait_for_function("document.querySelector('dodena-inventory-panel-v0113scan').shadowRoot.querySelector('#scan-booking-form select[name=location_id]').value==='2'")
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
    assert not errors,errors
    browser.close()
print('Chromium category CRUD, article and shopping filters, replenishment (including stale plan and duplicate protection), stock transfer, order capture, partial receipt, cancellation, graphical rules CRUD, scanner assignment and confirmation, and version smoke passed')
