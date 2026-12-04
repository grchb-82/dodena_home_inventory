/* Identification is read-only. Stock changes require a separate confirmation. */
const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
}[char]));

const ws = (panel, name, data) => panel._hass.callWS({
  type: 'dodena_home_inventory/identifiers/' + name,
  ...(data ? {data} : {})
});

function bookingKey() {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)),
    value => value.toString(16).padStart(2, '0')).join('');
}

function targetLabel(panel, row) {
  if (row.product_id != null) {
    const product = panel.real.find(item => Number(item.id) === Number(row.product_id));
    return product ? `${product.article_number} – ${product.name}` : `Artikel #${row.product_id}`;
  }
  return panel.locationPath(row.location_id);
}

export function scanContent(panel) {
  const rows = panel.identifiers || [];
  const ready = panel.loaded && panel.identifiersLoaded && !panel.identifiersLoading && !panel.scanBookingBusy;
  const disabled = ready ? '' : 'disabled';
  return `<div class="card">
    <h2>Barcode / QR / NFC</h2>
    <p>Scannen, zuordnen oder Bestand buchen. Ein Scan allein verändert keinen Bestand.</p>
    <div class="toolbar">
      <button id="scan-open" class="primary" ${disabled}>Scannen / buchen</button>
      <button id="scan-add" ${disabled}>Kennung zuordnen</button>
      <button id="scan-refresh" ${panel.identifiersLoading ? 'disabled' : ''}>Aktualisieren</button>
    </div>
    ${rows.map(row => `<div class="line">
      <div><strong>${esc(row.kind.toUpperCase())} · ${esc(row.code)}</strong><br>
        <small>${esc(targetLabel(panel, row))}</small></div>
      ${row.kind !== 'barcode' ? `<button data-qr-print="${row.id}" ${disabled}>QR drucken</button>` : ''}
      <button data-scan-delete="${row.id}" ${disabled}>Löschen</button>
    </div>`).join('') || '<p>Keine zusätzlichen Kennungen vorhanden.</p>'}
    <p class="muted">Vorhandene EAN-/UPC-Codes aus den Artikelstammdaten sind ebenfalls suchbar.</p>
  </div>`;
}

export async function loadIdentifiers(panel) {
  if (panel.identifiersLoading) return;
  panel.identifiersLoading = true;
  panel.identifiersLoaded = false;
  try {
    panel.identifiers = await ws(panel, 'list');
    panel.identifiersLoaded = true;
  } catch (error) {
    panel.notice = error.message || 'Kennungen nicht verfügbar.';
  } finally {
    panel.identifiersLoading = false;
    if (panel.page === 'scan' && !panel.shadowRoot.querySelector('#editor')?.open) panel.render();
  }
}

function options(panel, target) {
  const list = target === 'product' ? panel.real.filter(item => item.active) : panel.refs.locations;
  return '<option value="">Auswählen</option>' + list.map(item => {
    const label = target === 'product' ? item.article_number + ' – ' + item.name : panel.locationPath(item.id);
    return `<option value="${item.id}">${esc(label)}</option>`;
  }).join('');
}

function openDialog(panel, html) {
  const dialog = panel.shadowRoot.querySelector('#editor');
  if (!panel.loaded || !panel.identifiersLoaded || panel.scanBookingBusy || dialog.open) return null;
  dialog.innerHTML = html + '<p role="alert" id="scan-error"></p><button type="button" id="scan-close">Schließen</button>';
  dialog.querySelector('#scan-close').onclick = () => dialog.close();
  dialog.showModal();
  return dialog;
}

const inputFields = `
  <label>Typ<select name="kind">
    <option value="barcode">EAN / UPC</option><option value="qr">QR</option><option value="nfc">HA NFC-Tag</option>
  </select></label>
  <label>Kennung<input name="code" maxlength="150" autocomplete="off" placeholder="Scannen oder eingeben"></label>
  <div class="toolbar">
    <button type="button" id="scan-camera">Kamera</button>
    <button type="button" id="scan-tag">Letzten HA-Tag übernehmen</button>
  </div>
  <video hidden playsinline muted style="max-width:100%"></video>`;

function captureControls(panel, dialog) {
  const form = dialog.querySelector('form');
  const error = dialog.querySelector('#scan-error');
  const tag = dialog.querySelector('#scan-tag');
  const camera = dialog.querySelector('#scan-camera');
  tag.onclick = async () => {
    tag.disabled = true;
    try {
      const latest = await ws(panel, 'last_tag');
      const age = latest ? Date.now() - Date.parse(latest.time) : Infinity;
      if (!Number.isFinite(age) || age < -5000 || age > 60000) {
        throw Error('Bitte jetzt einen HA-Tag scannen und erneut abrufen.');
      }
      if (!form.isConnected || !dialog.open) return;
      form.elements.kind.value = 'nfc';
      form.elements.kind.dispatchEvent(new Event('change'));
      form.elements.code.value = latest.code;
      error.textContent = 'Letzter HA-Tag übernommen. Kennung vor dem Speichern oder Auflösen prüfen.';
    } catch (exception) {
      error.textContent = exception.message;
    } finally {
      tag.disabled = false;
    }
  };
  camera.onclick = async () => {
    let stream;
    const video = dialog.querySelector('video');
    const stop = () => {
      stream?.getTracks().forEach(track => track.stop());
      video.srcObject = null;
      video.hidden = true;
    };
    dialog.addEventListener('close', stop, {once: true});
    camera.disabled = true;
    try {
      if (!globalThis.BarcodeDetector || !navigator.mediaDevices?.getUserMedia) {
        throw Error('Kamerascanner nicht verfügbar. Scanner-Tastatur oder HA Companion verwenden.');
      }
      const supported = await BarcodeDetector.getSupportedFormats();
      const formats = ['ean_8', 'ean_13', 'upc_a', 'qr_code'].filter(format => supported.includes(format));
      if (!formats.length) throw Error('Keine unterstützten Kamera-Codeformate verfügbar.');
      const detector = new BarcodeDetector({formats});
      stream = await navigator.mediaDevices.getUserMedia({video: {facingMode: {ideal: 'environment'}}, audio: false});
      if (!dialog.open || !video.isConnected) return;
      video.srcObject = stream;
      video.hidden = false;
      await video.play();
      const deadline = Date.now() + 30000;
      while (dialog.open && video.isConnected && Date.now() < deadline) {
        const found = await detector.detect(video);
        if (!dialog.open || !video.isConnected) break;
        if (found.length) {
          form.elements.kind.value = found[0].format === 'qr_code' ? 'qr' : 'barcode';
          form.elements.kind.dispatchEvent(new Event('change'));
          form.elements.code.value = found[0].rawValue;
          error.textContent = 'Kennung erkannt. Bitte auflösen oder zuordnen.';
          return;
        }
        await new Promise(resolve => setTimeout(resolve, 200));
      }
      if (dialog.open && video.isConnected) error.textContent = 'Kein Code erkannt. Erneut versuchen.';
    } catch (exception) {
      error.textContent = exception.message;
    } finally {
      stop();
      dialog.removeEventListener('close', stop);
      camera.disabled = false;
    }
  };
}

function assignment(panel) {
  const dialog = openDialog(panel, `<h2>Kennung zuordnen</h2>
    <form>${inputFields}<p>QR: leere Kennung erzeugt einen neuen HA-Tag.</p>
      <label>Artikel<select name="product_id">${options(panel, 'product')}</select></label>
      <label>Lagerort (alternativ)<select name="location_id">${options(panel, 'location')}</select></label>
      <button class="primary" type="submit">Zuordnung speichern</button>
    </form>`);
  if (!dialog) return;
  captureControls(panel, dialog);
  const form = dialog.querySelector('form');
  // Exactly one target may be chosen; EAN/UPC is always a product identifier.
  const updateTarget = () => {
    if (form.elements.kind.value === 'barcode') form.elements.location_id.value = '';
    form.elements.location_id.disabled = form.elements.kind.value === 'barcode';
  };
  form.elements.kind.addEventListener('change', updateTarget);
  form.elements.product_id.addEventListener('change', () => {
    if (form.elements.product_id.value) form.elements.location_id.value = '';
  });
  form.elements.location_id.addEventListener('change', () => {
    if (form.elements.location_id.value) form.elements.product_id.value = '';
  });
  updateTarget();
  let busy = false;
  form.onsubmit = async event => {
    event.preventDefault();
    if (busy) return;
    busy = true;
    const data = Object.fromEntries(new FormData(form));
    for (const field of ['product_id', 'location_id']) data[field] = data[field] ? Number(data[field]) : null;
    const button = form.querySelector('[type=submit]');
    button.disabled = true;
    try {
      await ws(panel, 'save', data);
      dialog.close();
      await loadIdentifiers(panel);
    } catch (exception) {
      dialog.querySelector('#scan-error').textContent = exception.message;
    } finally {
      busy = false;
      button.disabled = false;
    }
  };
}

function bookingForm(panel, dialog) {
  const section = dialog.querySelector('#scan-result');
  section.innerHTML = `<style>#scan-booking-form [hidden]{display:none!important}</style><form id="scan-booking-form"><h3>Bestandsbuchung</h3>
    <label>Artikel<select name="product_id" required>${options(panel, 'product')}</select></label>
    <label>Lagerort<select name="location_id" required>${options(panel, 'location')}</select></label>
    <label>Aktion<select name="operation"><option value="consume">Verbrauch</option>
      <option value="restock">Wareneingang</option><option value="transfer">Umbuchung</option></select></label>
    <label id="scan-dest">Ziellagerort<select name="destination_id">${options(panel, 'location')}</select></label>
    <label>Menge<input name="quantity" inputmode="decimal" required value="1"></label>
    <label id="scan-expiry">MHD (Wareneingang)<input name="expires_on" type="date"></label>
    <label id="scan-batch">Charge (Wareneingang)<input name="batch_number" maxlength="100"></label>
    <button class="primary" id="scan-book" type="button">Bestand verbindlich buchen</button>
  </form>`;
  const form = section.querySelector('form');
  const eventKey = bookingKey();
  const error = dialog.querySelector('#scan-error');
  const button = form.querySelector('#scan-book');
  const product = () => panel.real.find(item => Number(item.id) === Number(form.elements.product_id.value) && item.active);
  const update = () => {
    const selected = product();
    const transfer = form.elements.operation.value === 'transfer';
    const restock = form.elements.operation.value === 'restock';
    section.querySelector('#scan-dest').hidden = !transfer;
    section.querySelector('#scan-expiry').hidden = !restock;
    section.querySelector('#scan-batch').hidden = !restock;
    form.elements.destination_id.required = transfer;
    form.elements.expires_on.required = restock && Boolean(selected?.expiration_tracking);
    form.elements.batch_number.required = restock && Boolean(selected?.batch_tracking);
  };
  form.elements.operation.addEventListener('change', update);
  form.elements.product_id.addEventListener('change', () => {
    if (!form.elements.location_id.value && product()?.default_location_id) {
      form.elements.location_id.value = product().default_location_id;
    }
    update();
  });
  update();
  // A keyboard scanner ends in Enter. Never interpret it as a booking confirmation.
  form.onsubmit = event => {
    event.preventDefault();
    error.textContent = 'Zum Buchen bitte ausdrücklich „Bestand verbindlich buchen“ auswählen.';
  };
  button.onclick = async () => {
    if (panel.scanBookingBusy || dialog.dataset.lookupBusy === 'true' || !form.reportValidity()) return;
    const item = product();
    if (!item) return;
    const fields = Object.fromEntries(new FormData(form));
    const data = {
      article_number: item.article_number,
      location_id: Number(fields.location_id),
      quantity: fields.quantity,
      event_key: eventKey,
      note: 'Scan-Buchung'
    };
    if (fields.operation === 'transfer') data.destination_id = Number(fields.destination_id);
    if (fields.operation === 'restock') Object.assign(data, {
      expires_on: fields.expires_on, batch_number: fields.batch_number
    });
    if (!window.confirm(`${item.name}: ${fields.quantity} ${item.unit || ''} verbindlich buchen?`)) return;
    panel.scanBookingBusy = true;
    const controls = [...dialog.querySelectorAll('button,input,select')].filter(control => !control.disabled);
    controls.forEach(control => control.disabled = true);
    try {
      await panel._hass.callService('dodena_home_inventory', fields.operation, data);
      panel.notice = 'Bestand gebucht.';
      dialog.close();
      if (panel.page === 'scan') panel.render();
    } catch (exception) {
      const message = exception.message || 'Buchung fehlgeschlagen. Bestand vor einem erneuten Versuch prüfen.';
      if (dialog.open && dialog.isConnected) error.textContent = message;
      else panel.notice = message;
    } finally {
      panel.scanBookingBusy = false;
      controls.forEach(control => control.disabled = false);
      if (!dialog.open && panel.page === 'scan') panel.render();
    }
  };
  return {form, update};
}

function scan(panel) {
  const dialog = openDialog(panel, `<h2>Scannen und buchen</h2>
    <form id="scan-lookup-form">${inputFields}<button type="submit">Kennung auflösen</button></form>
    <section id="scan-result"></section>`);
  if (!dialog) return;
  dialog.dataset.lookupBusy = 'false';
  captureControls(panel, dialog);
  const form = dialog.querySelector('#scan-lookup-form');
  const booking = bookingForm(panel, dialog);
  const error = dialog.querySelector('#scan-error');
  form.onsubmit = async event => {
    event.preventDefault();
    if (panel.scanBookingBusy || dialog.dataset.lookupBusy === 'true') return;
    dialog.dataset.lookupBusy = 'true';
    const lookupButton = form.querySelector('[type=submit]');
    const bookButton = booking.form.querySelector('#scan-book');
    lookupButton.disabled = true;
    bookButton.disabled = true;
    try {
      const match = await ws(panel, 'lookup', Object.fromEntries(new FormData(form)));
      if (!dialog.open || !form.isConnected) return;
      if (match.product_id != null) {
        booking.form.elements.product_id.value = match.product_id;
        booking.form.elements.product_id.dispatchEvent(new Event('change'));
      }
      if (match.location_id != null) booking.form.elements.location_id.value = match.location_id;
      booking.update();
      error.textContent = 'Kennung erkannt. Weitere Kennung scannen oder Buchung bestätigen.';
    } catch (exception) {
      // Do not leave an old product or storage location selected after an unknown scan.
      booking.form.elements.product_id.value = '';
      booking.form.elements.location_id.value = '';
      booking.update();
      error.textContent = exception.message;
    } finally {
      if (form.isConnected) dialog.dataset.lookupBusy = 'false';
      lookupButton.disabled = false;
      bookButton.disabled = false;
    }
  };
}

async function printQR(panel, row) {
  const windowForPrint = window.open('', '_blank');
  if (!windowForPrint) {
    panel.notice = 'Druckfenster wurde blockiert.';
    panel.render();
    return;
  }
  windowForPrint.opener = null;
  try {
    const matrix = await ws(panel, 'qr', {code: row.code});
    const size = matrix.length;
    const path = matrix.flatMap((line, y) => line.map((cell, x) => cell ? `M${x} ${y}h1v1h-1z` : '')).join('');
    windowForPrint.document.write(`<html><head><title>Home Inventory QR</title></head>
      <body style="font-family:sans-serif;text-align:center"><h3>HOME INVENTORY</h3>
      <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${size} ${size}" width="200" height="200">
        <rect width="100%" height="100%" fill="white"/><path d="${path}" fill="black"/>
      </svg><p>${esc(targetLabel(panel, row))}</p><small>${esc(row.code)}</small></body></html>`);
    windowForPrint.document.close();
    windowForPrint.focus();
    windowForPrint.print();
  } catch (exception) {
    windowForPrint.close();
    panel.notice = exception.message;
    panel.render();
  }
}

export function scanButton(panel, button) {
  if (button.id === 'scan-refresh') {
    if (!panel.loaded && !panel.loading) panel.loadArticles();
    loadIdentifiers(panel);
    return true;
  }
  if (button.id === 'scan-add') { assignment(panel); return true; }
  if (button.id === 'scan-open') { scan(panel); return true; }
  if (button.dataset.qrPrint) {
    const row = panel.identifiers.find(item => Number(item.id) === Number(button.dataset.qrPrint));
    if (row) printQR(panel, row);
    return true;
  }
  if (button.dataset.scanDelete) {
    if (window.confirm('Kennung löschen?')) {
      ws(panel, 'delete', {id: Number(button.dataset.scanDelete)})
        .then(() => loadIdentifiers(panel))
        .catch(exception => { panel.notice = exception.message; panel.render(); });
    }
    return true;
  }
  return false;
}
