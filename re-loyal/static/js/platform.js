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
    messageForm.querySelector('[data-selection-readiness]').textContent = selected ? `${ready} con pase guardado${blocked ? ` · ${blocked} sin guardado confirmado` : ''}` : 'Selecciona destinatarios para redactar.';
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
  const changed = () => { clearRecipientSelection(); update(); clearTimeout(timer); if (remainingFilter.querySelector('dialog[open]')) return; timer=setTimeout(() => { if (remainingFilter.checkValidity()) remainingFilter.requestSubmit(); }, 600); };
  remainingFilter.addEventListener('input', event => { if (event.target.name !== 'q') changed(); });
  remainingFilter.addEventListener('change', event => { if (event.target.name !== 'q') changed(); });
  remainingFilter.addEventListener('submit', () => { clearTimeout(timer); clearRecipientSelection(); });
  document.querySelector('[data-clear-filter]').addEventListener('click', clearRecipientSelection);
  update();
}
const bulkReset = document.querySelector('[data-bulk-reset]');
if (bulkReset) {
  const refreshReset = () => {
    const count = bulkReset.querySelectorAll('input[name=cards]:checked').length;
    bulkReset.querySelector('[data-reset-count]').textContent = count;
    bulkReset.querySelector('[data-reset-submit]').disabled = count === 0;
  };
  bulkReset.addEventListener('change', refreshReset); refreshReset();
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
    if (!container) return; // El editor WYSIWYG ya actualiza sus propios controles visibles.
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
      const region=thumbnail.closest('[data-image-region]');if(region)region.hidden=false;
      const tool=editor.querySelector(`[data-image-tool="${key}"]`);if(tool)tool.hidden=true;
      if (tabs.length) selectTab(key === 'reward_image' ? 1 : 0);
      if (key === 'logo') { clearTimeout(timer); timer = setTimeout(syncStamps, 0); }
      if (key === 'hero') { const toggle=editor.querySelector('[data-stamps-toggle]');if(toggle){toggle.checked=false;syncStamps();} }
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
    const key=button.dataset.removeImage;editor.elements.namedItem(key).value='';
    const thumbnail=editor.querySelector(`[data-upload-preview="${key}"]`);thumbnail.hidden=true;
    const region=thumbnail.closest('[data-image-region]');if(region)region.hidden=true;
    const tool=editor.querySelector(`[data-image-tool="${key}"]`);if(tool)tool.hidden=false;
    if (key === 'logo') { clearTimeout(timer); timer = setTimeout(syncStamps, 0); }
    update();
  }));
  // Pestañas compactas: sin JS todos los paneles quedan visibles y el formulario sigue funcionando.
  const tabs = [...editor.querySelectorAll('[data-editor-tab]')];
  const panels = tabs.map(tab => document.getElementById(tab.getAttribute('aria-controls')));
  const selectTab = (index, focus) => {
    tabs.forEach((tab, i) => {
      const active = i === index;
      tab.setAttribute('aria-selected', active ? 'true' : 'false');
      tab.tabIndex = active ? 0 : -1;
      if (panels[i]) panels[i].hidden = !active;
    });
    if (focus) tabs[index].focus();
  };
  if (tabs.length) {
    tabs.forEach((tab, i) => {
      tab.addEventListener('click', () => selectTab(i));
      tab.addEventListener('keydown', event => {
        if (!['ArrowRight','ArrowLeft','Home','End'].includes(event.key)) return;
        event.preventDefault();
        const next = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length-1
          : (i + (event.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length;
        selectTab(next, true);
      });
    });
    selectTab(0);
    // Un campo inválido de otra pestaña debe quedar visible antes de que el navegador lo enfoque.
    editor.addEventListener('invalid', event => {
      const owner = tabs.findIndex((tab, i) => panels[i] && panels[i].contains(event.target));
      if (owner >= 0) selectTab(owner, false);
      else tabs.forEach((tab, i) => { if (panels[i]) panels[i].hidden = false; });
    }, true);
  }
  // Un único selector de color: tarjeta y módulos comparten contraste.
  const primary = editor.elements.namedItem('primary');
  // WYSIWYG: el contenido editable ya está en su región; solo sincronizamos estilo/estado.
  const visualCard = editor.querySelector('[data-editor-card]');
  const contrast = hex => {
    if (!/^#[0-9a-f]{6}$/i.test(hex || '')) return '#FFFFFF';
    const channels = [1,3,5].map(index => parseInt(hex.slice(index,index+2),16)/255).map(value =>
      value <= .04045 ? value/12.92 : ((value+.055)/1.055)**2.4);
    const luminance = .2126*channels[0]+.7152*channels[1]+.0722*channels[2];
    return 1.05/(luminance+.05) >= (luminance+.05)/.05 ? '#FFFFFF' : '#000000';
  };
  const syncVisual = () => {
    if (visualCard && primary) {
      visualCard.style.setProperty('--card-bg', primary.value);
      visualCard.style.setProperty('--card-ink', contrast(primary.value));
    }
    editor.querySelectorAll('.wallet-detail-card').forEach(card => {
      card.style.setProperty('--card-bg', primary.value);
      card.style.setProperty('--card-ink', contrast(primary.value));
    });
    const mirror = editor.querySelector('[data-goal-mirror]');
    if (mirror) mirror.textContent = editor.elements.namedItem('goal')?.value || '—';
  };
  editor.addEventListener('input', syncVisual);
  editor.querySelectorAll('[data-image-trigger]').forEach(button => button.addEventListener('click', () => {
    editor.querySelector(`[data-upload="${button.dataset.imageTrigger}"]`)?.click();
  }));
  editor.querySelectorAll('[data-image-tool]').forEach(button => {
    if (editor.elements.namedItem(button.dataset.imageTool)?.value) button.hidden = true;
  });
  const detailsIndex = tabs.findIndex(tab => tab.id === 'tab-detalles');
  const showDetails = () => { if (detailsIndex >= 0) selectTab(detailsIndex); };
  editor.querySelectorAll('[data-editor-action]').forEach(button => { button.hidden = false; });
  editor.querySelectorAll('[data-module-add]').forEach(button => {
    const key = button.dataset.moduleAdd;
    const module = editor.querySelector(`[data-detail-module="${key}"]`);
    const visible = editor.querySelector(`[data-visible-toggle="${key}"]`);
    if (visible?.checked) button.hidden = true;
    if (module) { module.hidden = !visible?.checked; const input = module.querySelector('textarea'); if (input) input.required = Boolean(visible?.checked); }
    button.addEventListener('click', () => {
      if (visible) visible.checked = true;
      if (module) { module.hidden = false; const input = module.querySelector('textarea'); if (input) input.required = true; }
      button.hidden = true; showDetails(); refreshDetails(); update(); module?.querySelector('textarea')?.focus();
    });
  });
  editor.querySelectorAll('[data-module-remove]').forEach(button => button.addEventListener('click', () => {
    const key = button.dataset.moduleRemove;
    const module = editor.querySelector(`[data-detail-module="${key}"]`);
    const visible = editor.querySelector(`[data-visible-toggle="${key}"]`);
    if (visible) visible.checked = false;
    if (module) { module.hidden = true; const input = module.querySelector('textarea'); if (input) input.required = false; }
    const add = editor.querySelector(`[data-module-add="${key}"]`); if (add) add.hidden = false;
    refreshDetails(); update();
  }));
  const stampToggle = editor.querySelector('[data-stamps-toggle]');
  const stampPreview = editor.querySelector('[data-stamp-preview]');
  const stampImage = editor.querySelector('[data-stamp-image]');
  const stampLabel = editor.querySelector('[data-progress-label]');
  const heroRegion = editor.querySelector('[data-image-region=hero]');
  let stampBalance = 0;
  let stampDirty = false;
  const syncStamps = () => {
    const enabled = Boolean(stampToggle?.checked);
    const goal = Number(editor.elements.namedItem('goal')?.value || 0);
    stampBalance = Math.max(0, Math.min(stampBalance, goal));
    if (stampPreview) stampPreview.hidden = !enabled;
    if (heroRegion) heroRegion.hidden = enabled || !editor.elements.namedItem('hero')?.value;
    if (stampLabel) { stampLabel.value = `${stampBalance} / ${goal}`; stampLabel.textContent = `${stampBalance} / ${goal}`; }
    const webProgress = editor.querySelector('[data-web-progress]');
    if (webProgress) { webProgress.max = goal || 1; webProgress.value = stampBalance; editor.querySelector('[data-web-progress-text]').textContent = `${stampBalance} de ${goal} sellos`; }
    if (!enabled || !stampImage) return;
    const query = new URLSearchParams({balance:stampBalance, logo:editor.elements.namedItem('logo')?.value || ''});
    stampImage.src = '/business/art/preview/' + stampBalance + '.png?' + query;
    stampDirty = false;
  };
  stampToggle?.addEventListener('change', syncStamps);
  // Vista previa: Google Wallet o tarjeta web (Apple Wallet no tiene integración todavía).
  editor.querySelectorAll('[data-preview-mode-button]').forEach(button => button.addEventListener('click', () => {
    const mode = button.dataset.previewModeButton;
    editor.dataset.previewMode = mode;
    editor.querySelectorAll('[data-preview-mode-button]').forEach(other => other.setAttribute('aria-pressed', String(other === button)));
    const extras = editor.querySelector('[data-web-extras]'); if (extras) extras.hidden = mode !== 'web';
  }));
  editor.querySelectorAll('[data-stamp-step]').forEach(button => button.addEventListener('click', () => {
    stampBalance += Number(button.dataset.stampStep); syncStamps(); update();
  }));
  editor.querySelector('[data-image-trigger=hero]')?.addEventListener('click', () => {
    if (stampToggle) { stampToggle.checked = false; syncStamps(); update(); }
  });
  editor.querySelector('[data-details-toggle]')?.addEventListener('click', event => {
    const options = editor.querySelector('[data-details-options]');
    options.hidden = !options.hidden;
    event.currentTarget.setAttribute('aria-expanded', String(!options.hidden));
  });
  const refreshDetails = () => {
    const empty = !editor.querySelector('[data-custom-row],[data-detail-module]:not([hidden]),[data-image-region=reward_image]:not([hidden])');
    const hint = editor.querySelector('[data-details-empty]'); if (hint) hint.hidden = !empty;
  };
  // Campos propios añadidos por tipo, con IDs estables y máximo compartido de tres.
  const customList = editor.querySelector('[data-custom-fields]');
  const customAdds = [...editor.querySelectorAll('[data-field-add]')];
  let customSeq = customList ? customList.querySelectorAll('[data-custom-row]').length : 0;
  const customRows = () => customList ? [...customList.querySelectorAll('[data-custom-row]')] : [];
  const refreshCustom = () => {
    customAdds.forEach(button => { button.disabled = customRows().length >= 3; });
    customRows().forEach((row, index) => { const up = row.querySelector('[data-field-up]'); if (up) up.disabled = index === 0; });
  };
  const bindRow = row => {
    const label = row.querySelector('input[name=field_label]');
    const value = row.querySelector('input[name=field_value]');
    if (label && value) {
      const id = 'field-' + (customSeq++) + '-' + Math.random().toString(36).slice(2, 7);
      label.id = 'custom-label-' + id; value.id = 'custom-value-' + id;
      label.closest('label').htmlFor = label.id; value.closest('label').htmlFor = value.id;
    }
    row.querySelector('[data-field-remove]')?.addEventListener('click', () => { row.remove(); refreshCustom(); refreshDetails(); update(); });
    row.querySelector('[data-field-up]')?.addEventListener('click', () => {
      if (row.previousElementSibling) { row.parentNode.insertBefore(row, row.previousElementSibling); refreshCustom(); update(); }
    });
  };
  if (customList) {
    customRows().forEach(bindRow);
    customAdds.forEach(button => button.addEventListener('click', () => {
      if (customRows().length >= 3) return;
      const template = editor.querySelector(`[data-custom-template="${button.dataset.fieldAdd}"]`);
      if (!template) return;
      const row = template.content.firstElementChild.cloneNode(true);
      customList.append(row); bindRow(row); refreshCustom(); refreshDetails(); syncVisual(); showDetails(); update();
      row.querySelector('input[name=field_label]')?.focus();
    }));
    refreshCustom();
  }
  syncVisual(); refreshDetails(); syncStamps();
}
// Cámara/foto: decodificación local, sin subir imágenes del cliente al servidor.
const scan = document.querySelector('[data-scan]');
if (scan) {
  const status = document.querySelector('#scan-status'), video = document.querySelector('#scanner');
  const stopButton = document.querySelector('[data-scan-stop]');
  const idle = document.querySelector('[data-scan-idle]');
  let stream, controls, timer, running = false, accepted = false;
  const stop = () => {
    running = false; if (controls) controls.stop(); controls = null;
    if (stream) stream.getTracks().forEach(track => track.stop()); stream = null;
    video.srcObject = null; video.hidden = true; scan.disabled = false; stopButton.hidden = true;
    if (idle) idle.hidden = false; document.body.classList.remove('scanning');
    clearTimeout(timer);
  };
  const accept = raw => {
    const code = String(raw || '').trim();
    if (!/^(?:[a-f0-9]{32}|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})$/i.test(code)) {
      status.textContent = 'Este QR no identifica una tarjeta individual de RE-LOYAL.'; return false;
    }
    if (accepted) return true;
    accepted = true; stop(); navigator.vibrate?.(40);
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
      status.textContent = 'La cámara en vivo necesita HTTPS o localhost. Usa una foto del QR o introduce el código.'; if (idle) idle.hidden = false; return;
    }
    scan.disabled = true;
    try {
      stream = await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'}},audio:false});
      running = true; video.srcObject = stream; video.hidden = false; stopButton.hidden = false;
      if (idle) idle.hidden = true; document.body.classList.add('scanning'); await video.play();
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
  // La cámara es la pantalla: se intenta abrir sola salvo que el permiso ya esté denegado.
  if (idle) idle.hidden = false;
  const autostart = () => scan.click();
  if (navigator.permissions?.query) {
    navigator.permissions.query({name:'camera'}).then(result => {
      if (result.state === 'denied') status.textContent = 'Permiso de cámara denegado. Habilítalo en el navegador o escribe el código.';
      else autostart();
    }).catch(autostart);
  } else autostart();
}
// Hojas inferiores (más, código manual, filtros) y tema/menú lateral.
document.querySelectorAll('[data-sheet-open]').forEach(button => button.addEventListener('click', () => document.getElementById(button.dataset.sheetOpen)?.showModal()));
document.querySelectorAll('[data-manual-open]').forEach(button => button.addEventListener('click', () => {
  const sheet = document.getElementById('manual-sheet'); sheet?.showModal(); sheet?.querySelector('input')?.focus();
}));
document.querySelectorAll('dialog.sheet,dialog.filter-sheet').forEach(sheet => {
  sheet.querySelectorAll('[data-sheet-close]').forEach(button => button.addEventListener('click', () => sheet.close()));
  sheet.addEventListener('click', event => {
    const box = sheet.getBoundingClientRect();
    if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) sheet.close();
  });
});
document.querySelectorAll('[data-filter-open]').forEach(button => button.addEventListener('click', () => document.getElementById('filters-sheet')?.showModal()));
const navCollapse = document.querySelector('[data-nav-collapse]');
if (navCollapse) {
  const apply = collapsed => {
    document.documentElement.dataset.nav = collapsed ? 'collapsed' : '';
    navCollapse.setAttribute('aria-pressed', String(collapsed));
    try { localStorage.setItem('reloyal-nav', collapsed ? 'collapsed' : 'open'); } catch (_) {}
  };
  apply(document.documentElement.dataset.nav === 'collapsed');
  navCollapse.addEventListener('click', () => apply(document.documentElement.dataset.nav !== 'collapsed'));
}
const themeSelect = document.querySelector('[data-theme-select]');
if (themeSelect) {
  let saved = 'auto'; try { saved = localStorage.getItem('reloyal-theme') || 'auto'; } catch (_) {}
  themeSelect.value = saved;
  themeSelect.addEventListener('change', () => {
    const value = themeSelect.value;
    try { value === 'auto' ? localStorage.removeItem('reloyal-theme') : localStorage.setItem('reloyal-theme', value); } catch (_) {}
    if (value === 'auto') delete document.documentElement.dataset.theme; else document.documentElement.dataset.theme = value;
  });
}
document.addEventListener('click', event => document.querySelectorAll('.row-menu[open]').forEach(menu => { if (!menu.contains(event.target)) menu.open = false; }));

// Instalación y conexión: nunca encolar sellos/canjes en el dispositivo.
let installPrompt;
const installButtons = document.querySelectorAll('[data-install]');
window.addEventListener('beforeinstallprompt', event => {
  event.preventDefault();installPrompt=event;installButtons.forEach(button=>button.hidden=false);
});
installButtons.forEach(button=>button.addEventListener('click', async()=>{
  if(!installPrompt)return;await installPrompt.prompt();installPrompt=null;installButtons.forEach(item=>item.hidden=true);
}));
// Avisos de esta app (PWA Web Push): independientes de Google Wallet y de WhatsApp.
const pushToggle = document.querySelector('[data-push-toggle]');
if (pushToggle) {
  const pushStatus = pushToggle.parentElement.querySelector('[data-push-status]');
  const setStatus = text => { if (pushStatus) pushStatus.textContent = text; };
  const toKey = value => {
    const padding = '='.repeat((4 - value.length % 4) % 4);
    const raw = atob((value + padding).replace(/-/g, '+').replace(/_/g, '/'));
    return Uint8Array.from(raw, character => character.charCodeAt(0));
  };
  const csrfValue = document.querySelector('meta[name=csrf-token]')?.content || '';
  const registration = () => navigator.serviceWorker.ready;
  const currentSubscription = async () => (await registration()).pushManager.getSubscription();
  const post = async (url, data) => {
    const body = new FormData(); body.set('csrf', csrfValue);
    Object.entries(data).forEach(([name, value]) => body.set(name, value));
    const response = await fetch(url, {method:'POST', body, cache:'no-store', headers:{Accept:'application/json'}});
    if (!response.ok) { let reason = 'No se pudo completar la operación.'; try { reason = (await response.json()).reason || reason; } catch (_) {} throw new Error(reason); }
  };
  const refreshLabel = async () => {
    try { const subscription = await currentSubscription(); pushToggle.textContent = subscription ? 'Desactivar avisos de esta app' : 'Activar avisos de esta app'; }
    catch (_) { setStatus('Este navegador no admite avisos de la app.'); }
  };
  refreshLabel();
  pushToggle.addEventListener('click', async () => {
    pushToggle.disabled = true;
    try {
      const subscription = await currentSubscription();
      if (subscription) {
        await post(pushToggle.dataset.unsubscribeUrl, {endpoint: subscription.endpoint});
        await subscription.unsubscribe();
        setStatus('Avisos desactivados en este dispositivo.');
      } else {
        if (!('PushManager' in window)) throw new Error('Este navegador no admite avisos de la app.');
        if (Notification.permission === 'denied') throw new Error('El navegador bloqueó las notificaciones. Habilítalas en sus ajustes.');
        if (Notification.permission !== 'granted' && (await Notification.requestPermission()) !== 'granted') throw new Error('No se concedió permiso para mostrar avisos.');
        const created = await (await registration()).pushManager.subscribe({userVisibleOnly:true, applicationServerKey:toKey(pushToggle.dataset.serverKey)});
        await post(pushToggle.dataset.subscribeUrl, {subscription: JSON.stringify(created.toJSON())});
        setStatus('Avisos activados en este dispositivo.');
      }
    } catch (error) { setStatus(error.message); }
    finally { pushToggle.disabled = false; refreshLabel(); }
  });
}
const pushCheck = document.querySelector('[data-push-status-url]');
if (pushCheck) {
  const output = document.querySelector('[data-push-status]');
  pushCheck.addEventListener('click', async () => {
    try {
      const response = await fetch(pushCheck.dataset.pushStatusUrl, {headers:{Accept:'application/json'},cache:'no-store'});
      if (!response.ok) throw new Error();
      const result = await response.json();
      const labels = {queued:'en cola',sent:'enviados',failed:'fallidos',expired:'caducados',gone:'sin dispositivo',unknown:'con resultado incierto'};
      const counts = Object.entries(result.counts).map(([status, count]) => `${count} ${labels[status] || status}`).join(' · ');
      output.textContent = counts || 'Sin envíos todavía.';
      if (!result.pending) pushCheck.textContent = 'Estado actualizado';
    } catch (_) { output.textContent = 'No se pudo comprobar el estado. Actualiza la página; no repitas el envío.'; }
  });
}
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
