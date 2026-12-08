"use strict";
const businessContext = document.querySelector('meta[name=business-context]')?.content;
if (businessContext) document.querySelectorAll('form[method=post]').forEach(form => {
  const input = document.createElement('input'); input.type = 'hidden'; input.name = 'business_context'; input.value = businessContext; form.append(input);
});
const menu = document.querySelector('#navigation-menu');
const menuButton = document.querySelector('[data-menu-open]');
if (menu && menuButton) {
  menuButton.addEventListener('click', () => { menu.showModal(); menuButton.setAttribute('aria-expanded', 'true'); });
  menu.querySelector('[data-menu-close]').addEventListener('click', () => menu.close());
  menu.addEventListener('close', () => { menuButton.setAttribute('aria-expanded', 'false'); menuButton.focus(); });
  menu.addEventListener('click', event => {
    const box = menu.getBoundingClientRect();
    if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) menu.close();
  });
}
document.querySelectorAll('[data-back]').forEach(b => b.addEventListener('click', () => history.back()));
const messageForm = document.querySelector('#wallet-message-form');
let clearRecipientSelection = () => {};
if (messageForm) {
  const choices = [...messageForm.querySelectorAll('[data-recipient]')];
  const selectAll = messageForm.querySelector('[data-select-all]');
  const available = Number(messageForm.dataset.available);
  const storageKey = 'reloyal-wallet-selection-v2';
  let state = {key:messageForm.dataset.selectionKey, all:false, ids:[], excluded:[], blocked:[], header:'', body:'',message_type:'TEXT_AND_NOTIFY'};
  try { const saved = JSON.parse(sessionStorage.getItem(storageKey)); if (saved?.key === state.key) state = saved; } catch (_) { /* El almacenamiento no es requisito para seleccionar en esta página. */ }
  messageForm.elements.header.value = state.header;
  messageForm.elements.body.value = state.body;
  messageForm.elements.message_type.value = state.message_type || 'TEXT_AND_NOTIFY';
  const save = () => { try { sessionStorage.setItem(storageKey, JSON.stringify(state)); } catch (_) {} };
  const updateSelected = () => {
    const selected = state.all ? available-state.excluded.length+state.ids.length : state.ids.length;
    const blocked = state.blocked.length;
    choices.forEach(c => { c.checked = state.all && c.dataset.eligible === 'yes' ? !state.excluded.includes(c.value) : state.ids.includes(c.value); });
    const count = messageForm.querySelector('[data-selection-count]');
    if (count) count.textContent = selected;
    if (selected > 0) messageForm.querySelector('[data-composer]').open = true;
    const review = messageForm.querySelector('[data-review-message]');
    if (review) review.disabled = selected < 1;
    const ready = selected-blocked;
    messageForm.querySelector('[data-selection-readiness]').textContent = selected ? `${ready} listos para enviar · ${blocked} necesitan completar requisitos. Puedes revisar el mensaje antes de enviar. ${messageForm.dataset.real !== 'yes' ? 'El envío real está desactivado en DEMO.' : ''}` : 'Marca las casillas para elegir destinatarios.';
    if (selectAll) { selectAll.checked = ready > 0 && ready === available; selectAll.indeterminate = ready > 0 && !selectAll.checked; }
    messageForm.elements.selection_mode.value = state.all ? 'all' : 'explicit';
    const inputs = messageForm.querySelector('[data-selection-inputs]'); inputs.replaceChildren();
    for (const [name, values] of [['cards',state.ids],['excluded',state.excluded]]) values.forEach(value => {
      const input = document.createElement('input'); input.type='hidden'; input.name=name; input.value=value; inputs.append(input);
    });
    save();
  };
  choices.forEach(c => c.addEventListener('change', () => {
    const exclusion = state.all && c.dataset.eligible === 'yes';
    const key = exclusion ? 'excluded' : 'ids';
    state[key] = state[key].filter(id => id !== c.value);
    if (exclusion ? !c.checked : c.checked) state[key].push(c.value);
    state.blocked = state.blocked.filter(id => id !== c.value);
    if (c.checked && c.dataset.eligible !== 'yes') state.blocked.push(c.value);
    updateSelected();
  }));
  if (selectAll) selectAll.addEventListener('change', () => { state.all=selectAll.checked; state.ids=[]; state.excluded=[]; state.blocked=[]; updateSelected(); });
  clearRecipientSelection = () => { state.all=false; state.ids=[]; state.excluded=[]; state.blocked=[]; updateSelected(); };
  messageForm.querySelector('[data-deselect-all]').addEventListener('click', clearRecipientSelection);
  messageForm.addEventListener('input', () => { state.header=messageForm.elements.header.value; state.body=messageForm.elements.body.value; state.message_type=messageForm.elements.message_type.value; save(); });
  messageForm.addEventListener('submit', () => updateSelected());
  updateSelected();
}
const remainingFilter = document.querySelector('[data-remaining-filter]');
if (remainingFilter) {
  let timer;
  const update = () => {
    const range = remainingFilter.elements.comparison.value === 'between';
    remainingFilter.querySelector('[data-maximum]').hidden = !range;
    remainingFilter.elements.maximum.disabled = !range;
    remainingFilter.elements.maximum.required = range && remainingFilter.elements.amount.value !== '';
    remainingFilter.elements.amount.required = range && remainingFilter.elements.maximum.value !== '';
    remainingFilter.elements.maximum.setCustomValidity(range && remainingFilter.elements.amount.value !== '' && remainingFilter.elements.maximum.value !== '' && Number(remainingFilter.elements.amount.value)>Number(remainingFilter.elements.maximum.value) ? 'El mínimo no puede superar al máximo.' : '');
  };
  const changed = () => { clearRecipientSelection(); update(); clearTimeout(timer); timer=setTimeout(() => { if (remainingFilter.checkValidity()) remainingFilter.requestSubmit(); }, 600); };
  remainingFilter.addEventListener('input', changed);
  remainingFilter.addEventListener('change', changed);
  remainingFilter.addEventListener('submit', () => { clearTimeout(timer); clearRecipientSelection(); });
  document.querySelector('[data-clear-filter]').addEventListener('click', clearRecipientSelection);
  update();
}
const campaignStatus = document.querySelector('[data-campaign-status]');
if (campaignStatus) {
  const poll = async () => {
    try {
      const response=await fetch(campaignStatus.dataset.campaignStatus, {headers:{Accept:'application/json'},cache:'no-store'});
      if (!response.ok) throw new Error('No se pudo comprobar el estado.');
      const result=await response.json();
      campaignStatus.textContent=`${result.label} · ${result.counts.accepted} aceptados por Google · ${result.counts.queued+result.counts.sending} pendientes`;
      if (!result.pending) { location.reload(); return; }
    } catch (_) { campaignStatus.textContent='No se pudo comprobar el estado. Actualiza la página; no repitas el envío.'; }
    setTimeout(poll, 2000);
  };
  setTimeout(poll, 1500);
}
const editor = document.querySelector('#program-editor');
if (editor) {
  const container = document.querySelector('[data-preview-container]');
  const previewStatus = document.querySelector('[data-preview-status]');
  let timer, controller, dirty = false, uploading = 0;
  const update = () => {
    dirty = true; clearTimeout(timer); controller?.abort();
    previewStatus.textContent = 'Cambios sin guardar.';
    timer = setTimeout(async () => {
      if (!editor.checkValidity()) { previewStatus.textContent = 'Completa los campos obligatorios para actualizar la vista previa.'; return; }
      controller = new AbortController();
      try {
        const response = await fetch('/business/program/preview', {method:'POST', body:new FormData(editor), signal:controller.signal,cache:'no-store'});
        if (!response.ok) throw new Error();
        container.innerHTML = await response.text();
        previewStatus.textContent = 'Vista previa actualizada · Cambios sin guardar.';
      } catch (error) { if (error.name !== 'AbortError') previewStatus.textContent = 'No se pudo actualizar la vista previa. Tus cambios siguen en el formulario.'; }
    },350);
  };
  editor.addEventListener('input', update);
  editor.addEventListener('submit', event => { if(uploading || !navigator.onLine) { event.preventDefault(); return; } dirty = false; });
  window.addEventListener('beforeunload', event => { if (dirty) { event.preventDefault(); event.returnValue = ''; } });
  const uploadImage = async (file,key) => {
    const status = document.querySelector('#upload-status');
    if (!file || file.size > 5*1024*1024) { status.textContent = 'Elige una imagen de hasta 5 MB.'; return; }
    status.textContent = 'Preparando y guardando imagen…'; uploading++;
    editor.querySelectorAll('button[name=intent]').forEach(button => button.disabled = true);
    const data = new FormData(); data.set('csrf', editor.elements.csrf.value); data.set('image', file);data.set('purpose',key);
    if (businessContext) data.set('business_context', businessContext);
    try {
      const response = await fetch('/business/upload', {method:'POST', body:data, headers:{Accept:'application/json'}});
      if (!response.ok) throw new Error('No se pudo subir. Usa PNG/JPEG/WebP de hasta 5 MB.');
      const body = await response.json(); editor.elements.namedItem(key).value = body.url;
      const thumbnail=editor.querySelector(`[data-upload-preview="${key}"]`);thumbnail.src=body.url;thumbnail.hidden=false;
      status.textContent = 'Imagen lista. Guarda y publica para actualizar las tarjetas.'; update();
    } catch (error) { status.textContent = error.message; }
    finally { uploading--; if(!uploading) editor.querySelectorAll('button[name=intent]').forEach(button => button.disabled = false); }
  };
  editor.querySelectorAll('[data-upload]').forEach(input => input.addEventListener('change', event => uploadImage(event.target.files[0],input.dataset.upload)));
  editor.querySelectorAll('[data-image-drop]').forEach(drop => {
    drop.addEventListener('dragover', event => { event.preventDefault(); drop.classList.add('dragging'); });
    drop.addEventListener('dragleave', () => drop.classList.remove('dragging'));
    drop.addEventListener('drop', event => { event.preventDefault(); drop.classList.remove('dragging'); uploadImage(event.dataTransfer.files[0],drop.dataset.imageDrop); });
  });
  editor.querySelectorAll('[data-remove-image]').forEach(button => button.addEventListener('click', () => {
    const key=button.dataset.removeImage;editor.elements.namedItem(key).value='';editor.querySelector(`[data-upload-preview="${key}"]`).hidden=true;update();
  }));
  editor.querySelectorAll('[data-field-up]').forEach(button => button.addEventListener('click', () => {
    const row = button.closest('.custom-field'); if (row.previousElementSibling) {row.parentNode.insertBefore(row, row.previousElementSibling);update();}
  }));
}
// Cámara/foto: decodificación local, sin subir imágenes del cliente al servidor.
const scan = document.querySelector('[data-scan]');
if (scan) {
  const status = document.querySelector('#scan-status'), video = document.querySelector('#scanner');
  const stopButton = document.querySelector('[data-scan-stop]');
  let stream, controls, timer, running = false, accepted = false;
  const stop = () => {
    running = false; if (controls) controls.stop(); controls = null;
    if (stream) stream.getTracks().forEach(track => track.stop()); stream = null;
    video.srcObject = null; video.hidden = true; scan.disabled = false; stopButton.hidden = true;
    clearTimeout(timer);
  };
  const accept = raw => {
    const code = String(raw || '').trim();
    if (!/^(?:[a-f0-9]{32}|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})$/i.test(code)) {
      status.textContent = 'Este QR no identifica una tarjeta individual de RE-LOYAL.'; return false;
    }
    if (accepted) return true;
    accepted = true; stop();
    document.querySelector('#code').value = code; document.querySelector('#code').form.requestSubmit(); return true;
  };
  const detector = async () => {
    if (!('BarcodeDetector' in window)) return null;
    try {
      if (BarcodeDetector.getSupportedFormats && !(await BarcodeDetector.getSupportedFormats()).includes('qr_code')) return null;
      return new BarcodeDetector({formats:['qr_code']});
    } catch { return null; }
  };
  scan.addEventListener('click', async () => {
    accepted = false;
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      status.textContent = 'La cámara en vivo necesita HTTPS o localhost. Usa una foto del QR o introduce el código.'; return;
    }
    scan.disabled = true;
    try {
      stream = await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'}},audio:false});
      running = true; video.srcObject = stream; video.hidden = false; stopButton.hidden = false; await video.play();
      status.textContent = 'Apunta al QR individual del cliente. Nada se registra hasta que confirmes el sello.';
      timer = setTimeout(() => { stop(); status.textContent = 'Escaneo detenido. Puedes intentarlo de nuevo o usar una foto.'; },45000);
      const native = await detector();
      if (native) {
        const frame = async () => {
          if (!running) return;
          try { const codes = await native.detect(video); if (codes.length && accept(codes[0].rawValue)) return; }
          catch { stop(); status.textContent = 'No se pudo leer la cámara. Prueba con una foto del QR.'; return; }
          requestAnimationFrame(frame);
        }; requestAnimationFrame(frame);
      } else if (window.ZXingBrowser) {
        const resultControls = await new ZXingBrowser.BrowserQRCodeReader().decodeFromStream(stream,video,(result) => { if (result && running) accept(result.getText()); });
        controls = resultControls; if (!running) { controls.stop(); controls = null; }
      } else { stop(); status.textContent = 'El lector no está disponible. Usa el código manual.'; }
    } catch (error) {
      stop(); status.textContent = error.name === 'NotAllowedError' ? 'Permiso de cámara denegado. Habilítalo en el navegador o usa una foto.' : 'No se pudo abrir la cámara. Usa una foto o el código manual.';
    }
  });
  stopButton.addEventListener('click', () => { stop(); status.textContent = 'Cámara detenida.'; });
  document.querySelector('[data-qr-photo]').addEventListener('change', async event => {
    stop(); accepted = false; const file = event.target.files[0]; if (!file) return;
    if (file.size > 10*1024*1024) { status.textContent = 'Usa una foto de hasta 10 MB.'; return; }
    const url = URL.createObjectURL(file);
    try {
      const native = await detector(); let code;
      if (native && window.createImageBitmap) {
        const bitmap = await createImageBitmap(file);
        try { const found = await native.detect(bitmap); if (found.length) code = found[0].rawValue; } finally { bitmap.close(); }
      }
      if (!code && window.ZXingBrowser) code = (await new ZXingBrowser.BrowserQRCodeReader().decodeFromImageUrl(url)).getText();
      if (!code) throw new Error(); accept(code);
    } catch { status.textContent = 'No se encontró un QR legible. Prueba una foto más nítida o introduce el código.'; }
    finally { URL.revokeObjectURL(url); event.target.value = ''; }
  });
  document.addEventListener('visibilitychange', () => { if (document.hidden) stop(); });
  window.addEventListener('pagehide', stop);
}

// Instalación y conexión: nunca encolar sellos/canjes en el dispositivo.
let installPrompt;
const installButtons = document.querySelectorAll('[data-install]');
window.addEventListener('beforeinstallprompt', event => {
  event.preventDefault();installPrompt=event;installButtons.forEach(button=>button.hidden=false);
});
installButtons.forEach(button=>button.addEventListener('click', async()=>{
  if(!installPrompt)return;await installPrompt.prompt();installPrompt=null;installButtons.forEach(item=>item.hidden=true);
}));
const networkStatus = document.querySelector('[data-network-status]');
const updateNetwork = () => { if(networkStatus) networkStatus.hidden=navigator.onLine; };
window.addEventListener('online',updateNetwork);window.addEventListener('offline',updateNetwork);updateNetwork();
document.querySelectorAll('form[method=post]').forEach(form=>form.addEventListener('submit',event=>{
  if(event.defaultPrevented)return;
  if(!navigator.onLine || form.dataset.submitting==='yes') {event.preventDefault();updateNetwork();return;}
  form.dataset.submitting='yes';form.setAttribute('aria-busy','true');
}));
window.addEventListener('pageshow',()=>document.querySelectorAll('form[data-submitting]').forEach(form=>{delete form.dataset.submitting;form.removeAttribute('aria-busy');}));
if('serviceWorker' in navigator && window.isSecureContext) {
  if(document.body.dataset.environment==='production') {
    navigator.serviceWorker.register('/service-worker.js',{updateViaCache:'none'}).then(registration=>{
      let activatingUpdate=false, offeredUpdate=false;
      const offer = () => {
        if(!registration.waiting || !navigator.serviceWorker.controller || offeredUpdate)return;
        offeredUpdate=true;
        const button=document.createElement('button');button.type='button';button.className='secondary';button.textContent='Nueva versión disponible · Actualizar';
        button.addEventListener('click',()=>{activatingUpdate=true;registration.waiting?.postMessage('ACTIVATE_UPDATE');});document.querySelector('footer')?.append(button);
      };
      registration.addEventListener('updatefound',()=>registration.installing?.addEventListener('statechange',offer));offer();
      navigator.serviceWorker.addEventListener('controllerchange',()=>{if(activatingUpdate)location.reload();});
    }).catch(()=>{});
  } else {
    navigator.serviceWorker.getRegistrations().then(registrations=>Promise.all(registrations.filter(registration=>
      [registration.active,registration.waiting,registration.installing].some(worker=>worker && new URL(worker.scriptURL).pathname==='/service-worker.js'))
      .map(registration=>registration.unregister()))).catch(()=>{});
    if('caches' in window)caches.keys().then(keys=>Promise.all(keys.filter(key=>key.startsWith('reloyal-public-')).map(key=>caches.delete(key)))).catch(()=>{});
  }
}
