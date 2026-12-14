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
// Mensajes: contador de destinatarios, seleccionar/quitar todos y botón desactivado sin selección.
const messageForm = document.querySelector('[data-messages]');
if (messageForm) {
  const boxes = [...messageForm.querySelectorAll('[data-recipient]:not(:disabled)')];
  const count = messageForm.querySelector('[data-count]');
  const send = messageForm.querySelector('[data-send]');
  const body = messageForm.querySelector('[data-body]');
  const chars = messageForm.querySelector('[data-chars]');
  const header = messageForm.querySelector('[data-header]');
  const headerChars = messageForm.querySelector('[data-header-chars]');
  const refresh = () => {
    const selected = boxes.filter(box => box.checked).length;
    if (count) count.textContent = selected;
    if (send) send.disabled = selected === 0;
    if (chars && body) chars.textContent = body.value.length;
    if (headerChars && header) headerChars.textContent = header.value.length;
  };
  messageForm.querySelectorAll('[data-select]').forEach(button => button.addEventListener('click', () => {
    boxes.forEach(box => { box.checked = button.dataset.select === 'all'; });
    refresh();
  }));
  messageForm.addEventListener('change', refresh);
  messageForm.addEventListener('input', refresh);
  refresh();
}
// Copiar el enlace público del programa.
document.querySelectorAll('[data-copy]').forEach(button => button.addEventListener('click', async () => {
  const source = button.parentElement.querySelector('[data-copy-source]');
  try { await navigator.clipboard.writeText(source.value); button.textContent = 'Copiado'; }
  catch (_) { source.select(); button.textContent = 'Selecciona y copia'; }
  setTimeout(() => { button.textContent = 'Copiar'; }, 2000);
}));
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
  const stampImage = editor.querySelector('[data-stamp-image]');
  const stampLabel = editor.querySelector('[data-progress-label]');
  let stampBalance = 0;
  const effectiveStyle = () => Number(editor.elements.namedItem('goal')?.value || 0) > Number(editor.dataset.maxStamps)
    ? 'bar' : (editor.querySelector('[data-progress-style]:checked')?.value || 'stamps');
  // Mismo cálculo que el servidor (domain.program.progress_field).
  const syncProgressField = goal => {
    const bar = effectiveStyle() === 'bar', total = Math.max(1, goal);
    const label = bar ? 'Completado' : 'Sellos';
    const value = bar ? `${Math.floor((stampBalance * 100 + Math.floor(total / 2)) / total)} %` : `${stampBalance}/${total}`;
    const set = (selector, text) => { const node = editor.querySelector(selector); if (node) node.textContent = text; };
    set('[data-progress-field-label]', label); set('[data-progress-field-value]', value);
    set('[data-apple-progress-label]', label.toUpperCase()); set('[data-apple-progress-value]', value);
    const over = goal > Number(editor.dataset.maxStamps);
    const stampsRadio = editor.querySelector('[data-progress-style][value=stamps]'); if (stampsRadio) stampsRadio.disabled = over;
    // Límite de la cartilla: no se puede superar; para más sellos hay que elegir la barra.
    const input = editor.elements.namedItem('goal'), max = effectiveStyle() === 'stamps' ? Number(editor.dataset.maxStamps) : 30;
    input.max = max;
    const plus = editor.querySelector('[data-goal-step="1"]'); if (plus) plus.disabled = goal >= max;
    const minus = editor.querySelector('[data-goal-step="-1"]'); if (minus) minus.disabled = goal <= 1;
    editor.querySelector('[data-icon-tool]')?.toggleAttribute('hidden', effectiveStyle() === 'bar');
  };
  const artUrl = (balance, target) => {
    const query = new URLSearchParams({balance, logo:editor.elements.namedItem('logo')?.value || '',
      style:effectiveStyle(),
      primary:editor.elements.namedItem('primary')?.value || '', goal:editor.elements.namedItem('goal')?.value || '7',
      icon:editor.elements.namedItem('stamp_icon')?.value || '', final:editor.elements.namedItem('final_icon')?.value || '',
      special:editor.querySelector('[data-final-toggle]')?.checked ? '1' : '0'});
    if (target) query.set('target', target);
    return '/business/art/preview/' + balance + '.png?' + query;
  };
  const syncStamps = () => {
    const goal = Number(editor.elements.namedItem('goal')?.value || 0);
    stampBalance = Math.max(0, Math.min(stampBalance, goal));
    if (stampLabel) { stampLabel.value = `${stampBalance} / ${goal}`; stampLabel.textContent = `${stampBalance} / ${goal}`; }
    syncProgressField(goal);
    for (const key of ['stamp_icon', 'final_icon']) {
      const value = editor.elements.namedItem(key)?.value || '';
      const shown = value || (key === 'stamp_icon' ? editor.elements.namedItem('logo')?.value || '' : '');
      const image = editor.querySelector(`[data-icon-current="${key}"]`);
      if (image) { image.hidden = !shown; if (shown) image.src = shown; image.parentElement.querySelector('[data-icon-star]')?.toggleAttribute('hidden', Boolean(shown)); }
      editor.querySelector(`[data-icon-reset="${key}"]`)?.toggleAttribute('hidden', !value);
    }
    const appleImage = editor.querySelector('[data-apple-strip-image]'); if (appleImage) appleImage.src = artUrl(stampBalance, 'apple');
    if (stampImage) stampImage.src = artUrl(stampBalance);
  };
  // Formato de tarjeta: Google Wallet o Apple Wallet. La tarjeta web reutiliza el diseño de Google.
  editor.querySelectorAll('[data-preview-mode-button]').forEach(button => button.addEventListener('click', () => {
    const mode = button.dataset.previewModeButton;
    editor.dataset.previewMode = mode;
    editor.querySelectorAll('[data-preview-mode-button]').forEach(other => other.setAttribute('aria-pressed', String(other === button)));
    editor.querySelectorAll('[data-wallet-view]').forEach(view => { view.hidden = view.dataset.walletView !== mode; });
    if (mode === 'apple') { refreshApple(); syncStamps(); }
  }));
  const refreshApple = () => {
    const text = editor.querySelector('[data-apple-logo-text]');
    if (text) text.textContent = editor.elements.namedItem('apple_logo_text')?.value.trim() || editor.elements.namedItem('business')?.value || '';
    const reward = editor.querySelector('[data-apple-reward]'); if (reward) reward.textContent = editor.elements.namedItem('reward')?.value || '';
    const strip = editor.querySelector('[data-apple-strip]'); if (strip) strip.hidden = !editor.querySelector('[data-apple-strip-toggle]')?.checked;
    const card = editor.querySelector('[data-apple-pass]');
    if (card) { const base = editor.querySelector('[data-editor-card]'); card.style.setProperty('--card-bg', base.style.getPropertyValue('--card-bg')); card.style.setProperty('--card-ink', base.style.getPropertyValue('--card-ink')); }
    const logo = editor.querySelector('.apple-logo'); if (logo) logo.src = editor.elements.namedItem('logo')?.value || logo.src;
    const back = editor.querySelector('[data-apple-back]');
    if (back) {
      const rows = [];
      editor.querySelectorAll('[data-detail-module]:not([hidden]),[data-custom-row]').forEach(card => {
        const heading = card.querySelector('.detail-card-heading')?.textContent || card.querySelector('[name=field_label]')?.value || '';
        const body = card.querySelector('textarea,p')?.value ?? card.querySelector('p')?.textContent ?? '';
        if (heading.trim() || String(body).trim()) rows.push([heading.trim(), String(body).trim()]);
      });
      back.replaceChildren(...(rows.length ? rows.map(([h, b]) => { const item = document.createElement('div'); item.className = 'apple-back-row'; const label = document.createElement('small'); label.textContent = h; const value = document.createElement('p'); value.textContent = b; item.append(label, value); return item; }) : [Object.assign(document.createElement('p'), {className:'hint', textContent:'Sin detalles: añádelos en la pestaña Detalles de Google Wallet.'})]));
    }
  };
  editor.addEventListener('input', event => { if (editor.dataset.previewMode === 'apple') refreshApple(); if (event.target.name === 'goal' || event.target.name === 'primary') syncStamps(); });
  editor.querySelectorAll('[data-progress-style]').forEach(radio => radio.addEventListener('change', () => { syncStamps(); update(); }));
  editor.querySelector('[data-apple-strip-toggle]')?.addEventListener('change', () => { refreshApple(); update(); });
  // Premio (título de la tarjeta), meta con límite, sello final e imágenes de los sellos.
  const rewardInput = editor.querySelector('[data-reward-input]');
  const syncReward = () => {
    if (!rewardInput) return;
    rewardInput.value = rewardInput.value.replace(/\n/g, ' ');
    rewardInput.style.height = 'auto'; rewardInput.style.height = rewardInput.scrollHeight + 'px';
    const text = rewardInput.value.trim();
    editor.querySelectorAll('[data-reward-mirror],[data-apple-reward]').forEach(node => { node.textContent = text; });
    const count = editor.querySelector('[data-reward-count]');
    const limit = rewardInput.maxLength, over = text.length > limit;
    if (count) { count.textContent = `${text.length} de ${limit} caracteres${over ? ': acórtalo para poder guardar.' : '.'}`; count.classList.toggle('over', over); }
  };
  rewardInput?.addEventListener('input', syncReward);
  rewardInput?.addEventListener('keydown', event => { if (event.key === 'Enter') event.preventDefault(); });
  syncReward();
  const goalInput = editor.elements.namedItem('goal');
  const clampGoal = () => {
    const max = Number(goalInput.max || 30);
    if (Number(goalInput.value) > max) {
      goalInput.value = max;
      const note = editor.querySelector('[data-goal-note]'); note?.classList.add('over');
    } else editor.querySelector('[data-goal-note]')?.classList.remove('over');
  };
  goalInput.addEventListener('input', () => { clampGoal(); syncStamps(); });
  editor.querySelectorAll('[data-goal-step]').forEach(button => button.addEventListener('click', () => {
    goalInput.value = Math.max(1, Number(goalInput.value || 1) + Number(button.dataset.goalStep));
    clampGoal(); syncStamps(); update();
  }));
  editor.querySelector('[data-final-toggle]')?.addEventListener('change', event => {
    editor.querySelector('[data-image-choice="final_icon"]').hidden = !event.target.checked; syncStamps(); update();
  });
  const imageStatus = editor.querySelector('[data-image-status]');
  const saveStampImage = async (key, blob) => {
    const data = new FormData(); data.set('csrf', editor.elements.csrf.value); data.set('purpose', 'stamp_icon');
    data.set('image', blob, 'sello.png'); if (businessContext) data.set('business_context', businessContext);
    const response = await fetch('/business/upload', {method:'POST', body:data, headers:{Accept:'application/json'}});
    if (!response.ok) throw new Error('No se pudo guardar la imagen. Usa PNG/JPEG/WebP de hasta 5 MB.');
    editor.elements.namedItem(key).value = (await response.json()).url;
    syncStamps(); update();
  };
  editor.querySelectorAll('[data-stamp-upload]').forEach(input => input.addEventListener('change', async () => {
    const file = input.files[0]; if (!file) return;
    try {
      if (file.size > 5 * 1024 * 1024) throw new Error('Elige una imagen de hasta 5 MB.');
      imageStatus.textContent = 'Guardando imagen…';
      await saveStampImage(input.dataset.stampUpload, file);
      imageStatus.textContent = 'Imagen lista. Guarda y publica para actualizar las tarjetas.';
    } catch (error) { imageStatus.textContent = error.message; }
    input.value = '';
  }));
  editor.querySelectorAll('button[data-icon-reset]').forEach(button => button.addEventListener('click', () => {
    editor.elements.namedItem(button.dataset.iconReset).value = ''; syncStamps(); update();
  }));
  const iconQuery = document.querySelector('[data-icon-query]');
  if (iconQuery) {
    const grid = document.querySelector('[data-icon-grid]'), status = document.querySelector('[data-icon-status]');
    const sheet = document.getElementById('icons-sheet');
    const suggested = ['mdi:coffee', 'mdi:cup', 'mdi:food-croissant', 'mdi:hamburger', 'mdi:pizza', 'mdi:ice-cream', 'mdi:cupcake', 'mdi:beer',
      'mdi:content-cut', 'mdi:car-wash', 'mdi:dumbbell', 'mdi:soccer', 'mdi:paw', 'mdi:flower', 'mdi:star', 'mdi:heart', 'mdi:gift', 'mdi:trophy', 'mdi:crown', 'mdi:check-bold'];
    let target = 'stamp_icon', iconTimer;
    // Las sugerencias viven en el proyecto (sin depender de Internet); las búsquedas pasan por el servidor.
    // El color no importa: el dibujo de la cartilla pinta los iconos de un color con el tono de la tarjeta.
    const svgUrl = name => { const [prefix, icon] = name.split(':'); return suggested.includes(name) ? `/static/vendor/sellos/${icon}.svg` : `/business/icons/svg/${prefix}/${icon}.svg`; };
    const show = names => grid.replaceChildren(...names.map(name => {
      const button = document.createElement('button'); button.type = 'button'; button.className = 'icon-option'; button.setAttribute('aria-label', 'Usar icono ' + name.split(':')[1].replace(/-/g, ' ')); button.dataset.icon = name;
      const image = document.createElement('img'); image.alt = ''; image.loading = 'lazy'; image.src = svgUrl(name); button.append(image); return button;
    }));
    editor.querySelectorAll('[data-icon-pick]').forEach(button => button.addEventListener('click', () => {
      target = button.dataset.iconPick; iconQuery.value = ''; show(suggested);
      status.textContent = 'Sugeridos para fidelización. Busca para ver más (biblioteca abierta Iconify).';
      document.getElementById('tools-sheet')?.open && document.getElementById('tools-sheet').close();
      sheet.showModal();
    }));
    const search = async () => {
      const text = iconQuery.value.trim();
      if (text.length < 2) { show(suggested); return; }
      status.textContent = 'Buscando…';
      try {
        const response = await fetch('/business/icons/search?q=' + encodeURIComponent(text), {headers:{Accept:'application/json'}});
        const body = await response.json();
        if (!response.ok) throw new Error(body.error || 'No se pudo consultar la biblioteca.');
        status.textContent = body.icons.length ? 'Toca un icono para usarlo.' : 'Sin resultados. Prueba otra palabra (en inglés suele haber más).';
        show(body.icons);
      } catch (error) { status.textContent = error.message; }
    };
    iconQuery.addEventListener('input', () => { clearTimeout(iconTimer); iconTimer = setTimeout(search, 350); });
    iconQuery.addEventListener('keydown', event => { if (event.key === 'Enter') event.preventDefault(); });
    grid.addEventListener('click', async event => {
      const button = event.target.closest('[data-icon]'); if (!button) return;
      status.textContent = 'Preparando el icono…';
      try {
        const image = new Image(); image.src = svgUrl(button.dataset.icon); await image.decode();
        const canvas = document.createElement('canvas'); canvas.width = canvas.height = 512;
        const scale = Math.min(512 / (image.naturalWidth || 256), 512 / (image.naturalHeight || 256));
        const w = (image.naturalWidth || 256) * scale, h = (image.naturalHeight || 256) * scale;
        canvas.getContext('2d').drawImage(image, (512 - w) / 2, (512 - h) / 2, w, h);
        await saveStampImage(target, await new Promise(resolve => canvas.toBlob(resolve, 'image/png')));
        sheet.close();
      } catch (_) { status.textContent = 'No se pudo cargar ese icono (la biblioteca en línea limita las peticiones). Prueba un sugerido o sube tu imagen.'; }
    });
  }
  editor.querySelectorAll('[data-stamp-step]').forEach(button => button.addEventListener('click', () => {
    stampBalance += Number(button.dataset.stampStep); syncStamps(); update();
  }));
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
  // Selector de color dentro del panel: el nativo del navegador podía abrirse fuera de la pantalla.
  const picker = editor.querySelector('[data-color-picker]');
  // El selector de color solo se abre al tocar el color actual.
  const colorToggle = picker.querySelector('[data-color-toggle]');
  colorToggle.addEventListener('click', () => {
    const more = picker.querySelector('.color-more');
    more.hidden = !more.hidden;
    colorToggle.setAttribute('aria-expanded', String(!more.hidden));
  });
  if (picker && primary) {
    const hex = picker.querySelector('[data-color-hex]');
    const [hue, sat, light] = ['hue', 'sat', 'light'].map(name => picker.querySelector(`[data-color-${name}]`));
    const toHex = (h, s, l) => {
      const f = n => { const k = (n + h / 30) % 12, a = s / 100 * Math.min(l / 100, 1 - l / 100); return Math.round(255 * (l / 100 - a * Math.max(-1, Math.min(k - 3, 9 - k, 1)))).toString(16).padStart(2, '0'); };
      return ('#' + f(0) + f(8) + f(4)).toUpperCase();
    };
    const toHsl = value => {
      const [r, g, b] = [1, 3, 5].map(i => parseInt(value.slice(i, i + 2), 16) / 255);
      const max = Math.max(r, g, b), min = Math.min(r, g, b), d = max - min, l = (max + min) / 2;
      const h = !d ? 0 : max === r ? ((g - b) / d + 6) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
      return [Math.round(h * 60), d ? Math.round(d / (1 - Math.abs(2 * l - 1)) * 100) : 0, Math.round(l * 100)];
    };
    const paint = (value, from) => {
      if (from !== 'sliders') { const [h, s, l] = toHsl(value); hue.value = h; sat.value = s; light.value = l; }
      if (from !== 'hex') hex.value = value;
      picker.querySelector('[data-color-current]').style.background = value;
      picker.style.setProperty('--hue', hue.value);
    };
    const choose = (value, from) => {
      paint(value, from);
      if (primary.value.toUpperCase() === value) return;
      primary.value = value; primary.dispatchEvent(new Event('input', {bubbles: true}));
    };
    [hue, sat, light].forEach(range => range.addEventListener('input', () => choose(toHex(+hue.value, +sat.value, +light.value), 'sliders')));
    hex.addEventListener('input', () => { const value = '#' + hex.value.trim().replace(/^#/, ''); if (/^#[0-9a-f]{6}$/i.test(value)) choose(value.toUpperCase(), 'hex'); });
    hex.addEventListener('blur', () => paint(primary.value.toUpperCase()));
    hex.addEventListener('keydown', event => { if (event.key === 'Enter') event.preventDefault(); });
    paint(primary.value.toUpperCase());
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
document.querySelectorAll('[data-sheet-open]').forEach(button => button.addEventListener('click', () => {
  const sheet = document.getElementById(button.dataset.sheetOpen);
  if (!sheet) return;
  if (button.dataset.sheetOpen === 'tools-sheet') {
    // Panel del editor: oculto por defecto. En escritorio es un panel lateral; en móvil, una hoja inferior.
    const desktop = matchMedia('(min-width:1024px)').matches;
    if (sheet.open && button.hasAttribute('data-tools-toggle')) { sheet.close(); return; }
    if (!sheet.open) desktop ? sheet.show() : sheet.showModal();
    return;
  }
  sheet.showModal();
}));
const toolsSheet = document.getElementById('tools-sheet');
if (toolsSheet) {
  const sync = () => document.querySelectorAll('[data-tools-toggle]').forEach(b => b.setAttribute('aria-expanded', String(toolsSheet.open)));
  toolsSheet.addEventListener('close', sync);
  new MutationObserver(sync).observe(toolsSheet, {attributes: true, attributeFilter: ['open']});
}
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

// Estado de un envío: se consulta mientras haya destinatarios en cola y se recarga al terminar.
document.querySelectorAll('[data-poll]').forEach(panel => {
  const tick = async () => {
    try {
      const response = await fetch(panel.dataset.poll, {headers: {Accept: 'application/json'}, cache: 'no-store'});
      const counts = await response.json();
      if (!counts.pending) { location.reload(); return; }
    } catch (_) { /* se reintenta */ }
    setTimeout(tick, 3000);
  };
  setTimeout(tick, 3000);
});
