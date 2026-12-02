"""Optional Chromium smoke test with mocked HA WebSocket (requires playwright)."""
from pathlib import Path
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parents[1]/'custom_components/dodena_home_inventory/frontend'
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
    page=browser.new_page(); page.set_default_timeout(5000)
    errors=[]
    page.on('pageerror',lambda e: errors.append(str(e)))
    import base64
    def data_url(source):
        return 'data:text/javascript;base64,'+base64.b64encode(source.encode()).decode()
    category_url=data_url((root/'categories.js').read_text())
    panel_url=data_url((root/'panel-v018categories.js').read_text().replace('./categories.js?v=018',category_url))
    html='<script type="module">\nimport \'/panel-v018categories.js\';\nconst panel=document.createElement(\'dodena-inventory-panel-v018categories\');\nconst categories=[{id:1,name:\'Haushalt\',parent_id:null,article_count:0},{id:2,name:\'Filter\',parent_id:1,article_count:1}];\nconst products=[{id:1,name:\'Filter A\',article_number:\'ART-1\',unit:\'pcs\',category_id:2,active:true,min_stock:\'0\',target_stock:\'1\'}];\npanel.hass={callWS:async m=>{if(m.type.endsWith(\'/articles/list\'))return {products,categories,locations:[],ha_areas:[]};if(m.type.endsWith(\'/categories/save\')){if(m.data.id){Object.assign(categories.find(x=>x.id===m.data.id),m.data);return {id:m.data.id};}categories.push({...m.data,id:3,article_count:0});return {id:3};}if(m.type.endsWith(\'/categories/delete\')){categories.splice(categories.findIndex(x=>x.id===m.category_id),1);return {id:m.category_id};}if(m.type.endsWith(\'/stock/list\'))return [];if(m.type.endsWith(\'/amazon/list\'))return [{id:10,product_id:1,name:products[0].name,article_number:products[0].article_number,unit: \'pcs\',sku:\'B09DSY4Z2T\',pack_size:3,price:14.44,active:true,shop:\'amazon\'}];return [];}};\ndocument.body.append(panel);\n</script>'
    page.set_content(html.replace('/panel-v018categories.js',panel_url))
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
    page.locator('#shopping-add').click()
    page.locator('#picker-category').select_option('1')
    assert page.locator('[data-picker-add="10"]').is_visible()
    page.locator('#picker-category').select_option('none')
    assert not page.locator('[data-picker-add="10"]').is_visible()
    page.locator('#picker-category').select_option('2')
    page.locator('[data-picker-add="10"]').click()
    page.locator('#picker-done').click()
    assert page.locator('[data-cart="10"]').input_value()=='1'
    page.locator('[data-page="settings"]').first.click()
    assert page.get_by_text('0.1.8',exact=True).is_visible()
    assert not errors,errors
    browser.close()
print('Chromium category CRUD, article and shopping filters, selection and version smoke passed')
