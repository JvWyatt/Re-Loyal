// Se carga antes del CSS visible para evitar parpadeo de tema. Solo guarda una preferencia visual.
(function () {
  try {
    var saved = localStorage.getItem('reloyal-theme');
    if (saved === 'dark' || saved === 'light') document.documentElement.dataset.theme = saved;
    if (localStorage.getItem('reloyal-nav') === 'collapsed') document.documentElement.dataset.nav = 'collapsed';
  } catch (e) { /* sin almacenamiento: tema automático */ }
})();
