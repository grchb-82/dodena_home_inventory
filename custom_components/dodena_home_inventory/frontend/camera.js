/* Explicit local camera lifecycle. No frame or device identifier is uploaded. */
import {localDecoder} from './camera-decoder.js?v=0115';

const supportedFormats = ['ean_8','ean_13','upc_a','qr_code'];
const messages = {
  NotAllowedError: 'Kamerazugriff verweigert. Berechtigungen im Browser, Betriebssystem bzw. in der HA-App prüfen.',
  SecurityError: 'Kamerazugriff durch die Sicherheitsrichtlinie blockiert.',
  NotFoundError: 'Keine geeignete Kamera gefunden.',
  NotReadableError: 'Kamera belegt oder nicht lesbar.',
  OverconstrainedError: 'Gewählte Kamera nicht verfügbar. Automatische Auswahl versuchen.',
  AbortError: 'Kamerazugriff abgebrochen.'
};

export const cameraFields = `<div class="toolbar">
  <button type="button" id="scan-camera">Kamera starten</button>
  <button type="button" id="scan-camera-stop" hidden>Stoppen</button>
  <button type="button" id="scan-torch" hidden>Taschenlampe</button>
</div><label id="scan-device-field" hidden>Kamera<select id="scan-device"><option value="">Automatisch (Rückkamera bevorzugt)</option></select></label>
<video hidden playsinline muted style="max-width:100%;max-height:45vh;object-fit:contain"></video>`;

export function bindCamera(dialog) {
  const form=dialog.querySelector('form'), error=dialog.querySelector('#scan-error');
  const video=dialog.querySelector('video'), start=dialog.querySelector('#scan-camera');
  const stopButton=dialog.querySelector('#scan-camera-stop'), torch=dialog.querySelector('#scan-torch');
  const field=dialog.querySelector('#scan-device-field'), devices=dialog.querySelector('#scan-device');
  let stream=null, running=false, generation=0, torchOn=false, observer=null, timer=null;
  const active = token => token===generation && running && dialog.open && video.isConnected;

  function stop(message) {
    generation++;
    clearTimeout(timer); timer=null;
    running=false;
    stream?.getTracks().forEach(track=>track.stop()); stream=null;
    video.srcObject=null; video.hidden=true;
    start.disabled=false; stopButton.hidden=true; devices.disabled=false;
    torch.hidden=true; torch.disabled=false; torchOn=false; torch.textContent='Taschenlampe';
    observer?.disconnect(); observer=null;
    window.removeEventListener('pagehide', onPageHide);
    document.removeEventListener('visibilitychange', onVisibility);
    if(message && error.isConnected)error.textContent=message;
  }
  function onPageHide(){ stop(); }
  function onVisibility(){ if(document.hidden)stop('Kamera beim Verlassen der Seite beendet.'); }
  // Closing, replacing or disconnecting the dialog must release active tracks.
  dialog.addEventListener('close',()=>stop(),{once:true});
  stopButton.onclick=()=>stop('Kamera beendet.');

  async function populateDevices(token) {
    try {
      const available=await navigator.mediaDevices.enumerateDevices();
      if(!active(token))return;
      const list=available.filter(d=>d.kind==='videoinput'&&d.deviceId);
      if(list.length<2)return;
      const selected=devices.value;
      devices.replaceChildren(new Option('Automatisch (Rückkamera bevorzugt)',''));
      list.forEach((d,i)=>devices.append(new Option(d.label||`Kamera ${i+1}`,d.deviceId)));
      if(list.some(d=>d.deviceId===selected))devices.value=selected;
      field.hidden=false;
    } catch { /* Optional camera selection, not required for decoding. */ }
  }

  torch.onclick=async()=>{
    const token=generation, track=stream?.getVideoTracks()[0];
    if(!track||!active(token)||torch.disabled)return;
    torch.disabled=true;
    try { await track.applyConstraints({advanced:[{torch:!torchOn}]});
      if(active(token)){torchOn=!torchOn;torch.textContent=torchOn?'Licht ausschalten':'Taschenlampe';}
    } catch { if(active(token))error.textContent='Taschenlampe kann nicht gesteuert werden.'; }
    finally { if(active(token))torch.disabled=false; }
  };

  start.onclick=async()=>{
    if(running)return;
    const token=++generation;
    running=true;start.disabled=true;stopButton.hidden=false;devices.disabled=true;
    error.textContent='Kamerazugriff wird angefordert …';
    window.addEventListener('pagehide',onPageHide);
    document.addEventListener('visibilitychange',onVisibility);
    observer=new MutationObserver(()=>{if(!dialog.open||!video.isConnected)stop();});
    observer.observe(dialog,{attributes:true,childList:true,subtree:true});
    if(dialog.getRootNode() instanceof ShadowRoot)observer.observe(dialog.getRootNode(),{childList:true,subtree:true});
    observer.observe(document.documentElement,{childList:true,subtree:true});
    try {
      if(!globalThis.isSecureContext)throw Error('Kamera benötigt HTTPS mit gültigem Zertifikat oder localhost.');
      if(!navigator.mediaDevices?.getUserMedia)throw Error('Kamerazugriff in diesem Browser oder WebView nicht verfügbar.');
      // Request permission immediately from the click; do not require BarcodeDetector.
      const acquired=await navigator.mediaDevices.getUserMedia({video:devices.value?{deviceId:{exact:devices.value}}:{facingMode:{ideal:'environment'}},audio:false});
      if(!active(token)){acquired.getTracks().forEach(t=>t.stop());return;}
      stream=acquired;
      timer=setTimeout(()=>{if(active(token))stop('Kein Code erkannt. Erneut versuchen.');},30000);
      video.srcObject=stream;video.hidden=false;
      await video.play();if(!active(token))return;
      void populateDevices(token);
      try { torch.hidden=!stream.getVideoTracks()[0]?.getCapabilities?.().torch; } catch { torch.hidden=true; }
      let detector;
      try {
        const nativeFormats=await globalThis.BarcodeDetector?.getSupportedFormats()||[];
        const formats=supportedFormats.filter(f=>nativeFormats.includes(f));
        if(formats.length)detector=new BarcodeDetector({formats});
      } catch { /* Local fallback remains available. */ }
      if(!active(token))return;
      const fallback=localDecoder();
      error.textContent='Kamera aktiv · EAN / UPC / QR · lokale Erkennung.';
      const deadline=Date.now()+30000;
      while(active(token)&&Date.now()<deadline){
        let found=[];
        if(video.readyState>=2){
          try { if(detector)found=await detector.detect(video); }catch{detector=null;}
          if(!active(token))return;
          found=found.filter(x=>supportedFormats.includes(x.format)&&typeof x.rawValue==='string'&&x.rawValue.length>0&&x.rawValue.length<=150);
          if(!found.length){const code=fallback(video);if(code)found=[code];}
        }
        if(!active(token))return;
        if(found.length){
          form.elements.kind.value=found[0].format==='qr_code'?'qr':'barcode';
          form.elements.kind.dispatchEvent(new Event('change'));
          form.elements.code.value=found[0].rawValue;
          stop('Kennung erkannt. Bitte auflösen oder zuordnen.');return;
        }
        await new Promise(resolve=>setTimeout(resolve,200));
      }
      if(active(token))stop('Kein Code erkannt. Erneut versuchen.');
    } catch(exception){
      if(token===generation)stop(messages[exception.name]||exception.message||'Kamera konnte nicht gestartet werden.');
    } finally { if(token===generation)stop(); }
  };
}
