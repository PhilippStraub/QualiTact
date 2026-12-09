// Greys out nav links that only work when the app is served behind the Docker/nginx
// stack (taxonomy subpages, admin, API docs) — none of these have a static fallback,
// and their clean URLs (/taxonomy/tactic, /admin/update, /api/docs) only exist because
// nginx rewrites them. On GitHub Pages (or any static-only deployment) they 404.
// Detected via a live /api/health check rather than sniffing the hostname, so it also
// covers a Docker deployment whose backend happens to be down.

const HEALTH_CHECK_TIMEOUT_MS = 4000;
const TOOLTIP_TEXT = 'Only available when self-hosted via Docker (needs the live backend)';

async function isBackendAvailable() {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), HEALTH_CHECK_TIMEOUT_MS);
  try {
    const response = await fetch('/api/health', {
      method: 'GET',
      headers: { 'Accept': 'application/json' },
      signal: controller.signal,
    });
    return response.ok;
  } catch (error) {
    return false;
  } finally {
    clearTimeout(timeout);
  }
}

function disableBackendOnlyLinks() {
  document.querySelectorAll('[data-requires-backend]').forEach(el => {
    el.classList.add('nav-disabled');
    el.setAttribute('title', TOOLTIP_TEXT);
    el.setAttribute('aria-disabled', 'true');
    el.addEventListener('click', e => e.preventDefault());
  });
}

/**
 * Checks whether the live backend is reachable and, if not, greys out every
 * nav element marked with [data-requires-backend]. Safe to call on every page.
 */
export async function applyBackendOnlyNavState() {
  const available = await isBackendAvailable();
  if (!available) {
    disableBackendOnlyLinks();
  }
}
