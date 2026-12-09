// Shared reference-rendering logic for the taxonomy pages (tactics and quality
// attributes) — kept in one place so both pages stay consistent when this
// logic changes, instead of duplicating it per page.

export function escapeHtml(str) {
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
}

// Some API entries come back with a single array element that is itself a
// stringified list, e.g. "'url1', 'url2', 'url3'" instead of three separate
// array entries — split those back into individual reference strings.
function splitStringifiedList(raw) {
  const quoted = raw.match(/'([^']+)'/g);
  if (quoted && quoted.length > 1) {
    return quoted.map(m => m.slice(1, -1));
  }
  return [raw];
}

const URL_PATTERN = /^https?:\/\//i;

/**
 * Renders an entity's definitionReferences as a mix of IEEE-style numbered,
 * clickable citations for URL references (e.g. "[1, 2]", each number linking
 * to its URL and showing it on hover, opening in a new tab), and plain
 * spelled-out text for non-URL references such as ISO/IEC standard numbers
 * (no numbering, no link — just the reference name itself).
 */
export function renderReferences(entity) {
  const refs = entity.definitionReferences;
  if (!refs || refs.length === 0) return '';

  const urls = [];
  const standards = [];
  for (const raw of refs) {
    if (typeof raw !== 'string') continue;
    for (const part of splitStringifiedList(raw)) {
      if (URL_PATTERN.test(part)) {
        urls.push(part);
      } else if (part.trim()) {
        standards.push(part.trim());
      }
    }
  }

  const bits = [];
  if (urls.length > 0) {
    const links = urls
      .map((url, i) => `<a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer" title="${escapeHtml(url)}" class="tax-ref-link">${i + 1}</a>`)
      .join(', ');
    bits.push(`<span class="tax-tactic-refs">[${links}]</span>`);
  }
  if (standards.length > 0) {
    bits.push(`<span class="tax-tactic-refs-standard">${standards.map(escapeHtml).join(', ')}</span>`);
  }

  if (bits.length === 0) return '';
  return ' ' + bits.join(' ');
}
