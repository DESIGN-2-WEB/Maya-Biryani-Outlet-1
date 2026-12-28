const KEY = 'reloadedForUpdate';
const RETRY_AFTER_MS = 30_000;

let loadingAhead = 0;

/**
 * Fetch a page's code before it is opened. A failure here (a network blip, an
 * update) is ignored: it must never reload a till in the middle of a bill.
 */
export function loadAhead(load) {
  loadingAhead += 1;
  load().catch(() => {}).finally(() => { loadingAhead -= 1; });
}

/**
 * After an update of the live site, a till that was left open still asks for
 * the previous version's files, which are gone, and Analytics or Management
 * would open as a blank page. Reload to get the new version instead - at most
 * once in RETRY_AFTER_MS, so a server that is down cannot cause endless reloads.
 */
export function reloadWhenUpdated() {
  window.addEventListener('vite:preloadError', (event) => {
    if (loadingAhead > 0) return;
    const last = Number(sessionStorage.getItem(KEY)) || 0;
    if (Date.now() - last < RETRY_AFTER_MS) return;
    sessionStorage.setItem(KEY, String(Date.now()));
    event.preventDefault();
    window.location.reload();
  });
}
