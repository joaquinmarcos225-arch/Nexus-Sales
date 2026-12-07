/**
 * Stub for stale clients still requesting the previous Vite chunk.
 * Clears SW/caches once and reloads so they pick up the current index.html.
 */
(function () {
  var key = 'nx_asset_bust_CchJ'
  try {
    if (sessionStorage.getItem(key) === '1') {
      document.documentElement.innerHTML =
        '<body style="margin:0;background:#0c0606;color:#fafafa;font:15px/1.4 system-ui,sans-serif;display:grid;min-height:100vh;place-items:center;padding:24px;text-align:center">' +
        '<div><p style="margin:0 0 8px;font-weight:600">Nexus necesita recargar</p>' +
        '<p style="margin:0 0 16px;opacity:.75">Presioná Ctrl+Shift+R (o Cmd+Shift+R) o borrá los datos del sitio.</p>' +
        '<button onclick="location.reload()" style="background:#dc2626;color:#fff;border:0;border-radius:8px;padding:10px 16px;font:inherit;cursor:pointer">Reintentar</button></div></body>'
      return
    }
    sessionStorage.setItem(key, '1')
  } catch (_) {}

  var done = function () {
    var url = new URL(location.href)
    url.searchParams.set('_nx', String(Date.now()))
    location.replace(url.toString())
  }

  var tasks = []
  try {
    if ('caches' in window) {
      tasks.push(
        caches.keys().then(function (keys) {
          return Promise.all(keys.map(function (k) { return caches.delete(k) }))
        }),
      )
    }
  } catch (_) {}
  try {
    if ('serviceWorker' in navigator) {
      tasks.push(
        navigator.serviceWorker.getRegistrations().then(function (regs) {
          return Promise.all(regs.map(function (r) { return r.unregister() }))
        }),
      )
    }
  } catch (_) {}

  Promise.all(tasks).then(done, done)
})()
