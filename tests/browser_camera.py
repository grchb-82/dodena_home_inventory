"""Local decoding with native BarcodeDetector absent, using generated image data."""
import base64
import io
from pathlib import Path
import unittest
import qrcode
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1] / 'custom_components/dodena_home_inventory/frontend'
L = ['0001101','0011001','0010011','0111101','0100011','0110001','0101111','0111011','0110111','0001011']
R = [''.join('1' if c=='0' else '0' for c in s) for s in L]
G = [s[::-1] for s in R]
PARITY = ['LLLLLL','LLGLGG','LLGGLG','LLGGGL','LGLLGG','LGGLLG','LGGGLL','LGLGLG','LGLGGL','LGGLGL']


def barcode(code):
    if len(code)==12: code='0'+code
    if len(code)==8:
        a=''.join(L[int(c)] for c in code[:4]); b=''.join(R[int(c)] for c in code[4:])
    else:
        a=''.join((L if p=='L' else G)[int(c)] for p,c in zip(PARITY[int(code[0])],code[1:7])); b=''.join(R[int(c)] for c in code[7:])
    bits='101'+a+'01010'+b+'101'
    im=Image.new('RGB',((len(bits)+24)*4,200),'white'); draw=ImageDraw.Draw(im)
    for i,c in enumerate(bits):
        if c=='1':draw.rectangle(((i+12)*4,24,(i+13)*4-1,175),fill='black')
    return im


def fixtures():
    # Use an independently generated QR code and known valid GTIN check digits.
    return [(barcode('4070765020694'),'ean_13','4070765020694'),(barcode('96385074'),'ean_8','96385074'),(barcode('036000291452'),'upc_a','036000291452'),(qrcode.make('DODENA-test-QR-ä').convert('RGB'),'qr_code','DODENA-test-QR-ä'),(Image.new('RGB',(320,240),'white'),None,None),(barcode('4070765020695'),None,None)]


def data_url(text):return 'data:text/javascript;base64,'+base64.b64encode(text.encode()).decode()


def image_url(im):
    f=io.BytesIO();im.save(f,format='PNG');return 'data:image/png;base64,'+base64.b64encode(f.getvalue()).decode()


if __name__=='__main__':
    from playwright.sync_api import sync_playwright
    # Data URLs ensure no external web requests in the test.
    zx=data_url((ROOT/'vendor/zxing.js').read_text())
    decoder=data_url((ROOT/'camera-decoder.js').read_text().replace('./vendor/zxing.js?v=0115',zx))
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path='/usr/bin/chromium' if Path('/usr/bin/chromium').exists() else None,args=['--no-sandbox'])
        page=browser.new_page()
        for image, fmt, value in fixtures():
            result=page.evaluate('''async ([moduleUrl, src]) => {
              Object.defineProperty(globalThis,'BarcodeDetector',{value:undefined,configurable:true});
              const {decodeFrame}=await import(moduleUrl); const image=new Image();image.src=src;await image.decode();
              const canvas=document.createElement('canvas');canvas.width=image.width;canvas.height=image.height;
              const ctx=canvas.getContext('2d');ctx.drawImage(image,0,0);
              return decodeFrame(ctx.getImageData(0,0,canvas.width,canvas.height).data,canvas.width,canvas.height);
            }''',[decoder,image_url(image)])
            expected={'format':fmt,'rawValue':value} if fmt else None
            assert result==expected,(result,expected)
            print('PASS',fmt,value)
        browser.close()

# Exercise the complete camera control lifecycle with a real synthetic MediaStream.
if __name__=='__main__':
    camera=data_url((ROOT/'camera.js').read_text().replace('./camera-decoder.js?v=0115',decoder))
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path='/usr/bin/chromium' if Path('/usr/bin/chromium').exists() else None,args=['--no-sandbox'])
        page=browser.new_page();page.set_default_timeout(10000)
        page.set_content('<html><body></body></html>')
        page.evaluate('''async cameraUrl => {
          Object.defineProperty(globalThis,'BarcodeDetector',{value:undefined,configurable:true});
          Object.defineProperty(globalThis,'isSecureContext',{value:true,configurable:true});
              Object.defineProperty(navigator,'mediaDevices',{value:{},configurable:true});
              const {cameraFields,bindCamera}=await import(cameraUrl);
          document.body.innerHTML=`<dialog><form><select name="kind"><option value="barcode">Barcode</option><option value="qr">QR</option></select><input name="code">${cameraFields}</form><p id="scan-error"></p></dialog>`;
          window.d=document.querySelector('dialog'); d.showModal();bindCamera(d);
          window.provide=async src=>{
            let c=document.createElement('canvas');c.width=480;c.height=480;let ctx=c.getContext('2d');
            let img=new Image();img.src=src;await img.decode();ctx.imageSmoothingEnabled=false;
            const paint=()=>{ctx.fillStyle='white';ctx.fillRect(0,0,480,480);ctx.drawImage(img,40,40,400,400);};paint();
            const st=c.captureStream(10);window.lastStream=st;let interval=setInterval(paint,80);
            st.getVideoTracks()[0].addEventListener('ended',()=>clearInterval(interval));
            window.lastInterval=interval;
            navigator.mediaDevices.getUserMedia=async()=>st;
          };
          navigator.mediaDevices.enumerateDevices=async()=>[{kind:'videoinput',deviceId:'back',label:'Back'},{kind:'videoinput',deviceId:'front',label:'Front'}];
        }''',camera)
        page.evaluate('(src)=>provide(src)',image_url(Image.new('RGB',(320,240),'white')))
        page.locator('#scan-camera').click();page.locator('video').wait_for(state='visible')
        page.locator('#scan-device-field').wait_for(state='visible')
        page.locator('#scan-camera-stop').click()
        assert page.evaluate('lastStream.getTracks().every(t=>t.readyState==="ended")&&document.querySelector("video").srcObject===null')
        page.evaluate('clearInterval(lastInterval)')
        print('PASS manual stop releases stream; camera selector populated')
        page.evaluate('(src)=>provide(src)',image_url(qrcode.make('DODENA-test-tag').convert('RGB')))
        page.locator('#scan-camera').click();page.wait_for_function("document.querySelector('[name=code]').value==='DODENA-test-tag'")
        assert page.locator('[name=kind]').input_value()=='qr'
        assert page.evaluate('lastStream.getTracks().every(t=>t.readyState==="ended")')
        page.evaluate('clearInterval(lastInterval)')
        print('PASS QR from MediaStream with native BarcodeDetector disabled; tracks released')
        page.evaluate('()=>{navigator.mediaDevices.getUserMedia=async()=>{throw new DOMException("denied","NotAllowedError")}}')
        page.locator('#scan-camera').click();page.get_by_text('Kamerazugriff verweigert.',exact=False).wait_for()
        print('PASS permission error displayed')
        # Close while permission request is pending, then deliver late stream.
        page.evaluate('(src)=>provide(src)',image_url(Image.new('RGB',(320,240),'white')))
        page.evaluate('()=>{navigator.mediaDevices.getUserMedia=()=>new Promise(resolve=>{window.grant=()=>resolve(lastStream)})}')
        page.locator('#scan-camera').click();page.wait_for_function('typeof window.grant==="function"');page.evaluate('d.close();grant()')
        page.wait_for_function('lastStream.getTracks().every(t=>t.readyState==="ended")')
        page.evaluate('clearInterval(lastInterval)')
        print('PASS late camera permission after dialog closure releases stream')
        browser.close()
