// Entry point for the /taxonomy/quality-attribute subpage — renders the quality
// attributes taxonomy (characteristics -> sub-characteristics) fetched live
// from the API. Reuses the exact same tree/grid CSS as the tactic taxonomy
// page (taxonomy.css) and the shared reference-rendering module, but with no
// "type" pill split — a characteristic has one flat list of sub-characteristics,
// not separate design/implementation columns.

import { fetchQualityAttributesTaxonomy } from './modules/apiClient.js';
import { showLoading, hideLoading } from './modules/utilities.js';
import { escapeHtml, renderReferences } from './modules/taxonomyRefs.js';
import { applyBackendOnlyNavState } from './modules/backendAvailability.js';

applyBackendOnlyNavState();

const state = {
  characteristics: [], // [{ id, name, definition, definitionReferences, subCharacteristics: [...] }]
  expanded: new Set(),
  showDefinitions: true,       // default shown/hidden state, set via the toolbar toggle
  itemOverrides: new Map(),    // subCharacteristicId -> boolean, set by clicking an individual item
  searchQuery: '',
};

const root = document.getElementById('taxonomyRoot');
const errorBox = document.getElementById('taxonomyError');
const searchInput = document.getElementById('taxSearchInput');
const suggestionsBox = document.getElementById('taxSuggestions');

function byName(a, b) {
  return a.name.localeCompare(b.name);
}

function normalizeCharacteristics(raw) {
  // A few sub-characteristics come back from the API without a "name" field
  // (e.g. "Accessibility") — fall back to the id so sorting/search/display
  // never breaks on them.
  return raw
    .map(c => ({
      id: c.id,
      name: c.name || c.id,
      definition: c.definition,
      definitionReferences: c.definitionReferences,
      subCharacteristics: (c.subCharacteristics || [])
        .map(sc => ({ ...sc, name: sc.name || sc.id }))
        .sort(byName),
    }))
    .sort(byName);
}

function clearExpandAllHighlight() {
  document.getElementById('expandAllBtn').classList.remove('tax-pill-btn-highlight');
}

function toggleCategory(id) {
  if (state.expanded.has(id)) {
    state.expanded.delete(id);
  } else {
    state.expanded.add(id);
  }
  render();
}

function expandAll() {
  state.characteristics.forEach(c => state.expanded.add(c.id));
  render();
}

function collapseAll() {
  state.expanded.clear();
  render();
}

function toggleDefinitions() {
  state.showDefinitions = !state.showDefinitions;
  state.itemOverrides.clear();
  render();
}

function toggleItemDefinition(id) {
  const current = state.itemOverrides.has(id) ? state.itemOverrides.get(id) : state.showDefinitions;
  state.itemOverrides.set(id, !current);
  render();
}

function isDefinitionShown(id) {
  return state.itemOverrides.has(id) ? state.itemOverrides.get(id) : state.showDefinitions;
}

function renderDefinition(entity, { forceShow = false } = {}) {
  if (!entity.definition) return '';
  if (!forceShow && !isDefinitionShown(entity.id)) return '';
  return `<p class="tax-tactic-def">${escapeHtml(entity.definition)}${renderReferences(entity)}</p>`;
}

function renderSubCharacteristic(sc) {
  return `
    <div class="tax-tactic circle">
      <div class="tax-tactic-name" id="tax-item-${escapeHtml(sc.id)}" data-action="toggle-tactic" data-id="${escapeHtml(sc.id)}">${escapeHtml(sc.name)}</div>
      ${renderDefinition(sc)}
    </div>
  `;
}

function renderCategory(characteristic) {
  const isExpanded = state.expanded.has(characteristic.id);
  const count = characteristic.subCharacteristics.length;

  const body = isExpanded ? `
    <div class="tax-col-wide tax-body-row">
      ${renderDefinition(characteristic, { forceShow: state.showDefinitions })}
      <div class="tax-col">
        ${characteristic.subCharacteristics.map(renderSubCharacteristic).join('')}
      </div>
    </div>
  ` : '';

  return `
    <li class="tax-cat" id="cat-${escapeHtml(characteristic.id)}">
      <div class="tax-cat-grid">
        <button type="button" class="tax-cat-toggle ${isExpanded ? 'expanded' : ''} tax-col-name" data-action="toggle-cat" data-id="${escapeHtml(characteristic.id)}">
          <span class="chevron">${isExpanded ? '▾' : '▸'}</span>
          <span class="tax-cat-name" id="tax-item-${escapeHtml(characteristic.id)}">${escapeHtml(characteristic.name)}</span>
          <span class="tax-cat-count">(${count})</span>
        </button>
        ${body}
      </div>
    </li>
  `;
}

function render() {
  root.innerHTML = `
    <div class="tax-tree-wrap">
      <div class="tax-tree-label">
        <span>QualiTact Quality Attributes</span>
      </div>
      <ul class="tax-tree">
        ${state.characteristics.map(renderCategory).join('')}
      </ul>
    </div>
  `;

  const toggleBtn = document.getElementById('toggleDefinitionsBtn');
  const toggleBox = document.getElementById('toggleDefinitionsBox');
  toggleBtn.setAttribute('aria-pressed', String(state.showDefinitions));
  toggleBox.classList.toggle('checked', state.showDefinitions);
}

function buildFlatList() {
  // Unlike tactic categories (plain grouping labels), a characteristic is a
  // meaningful named entity in its own right (e.g. "Security", "Usability"),
  // so it's searchable too, not just its sub-characteristics.
  return state.characteristics.flatMap(c => [
    { id: c.id, name: c.name, catId: c.id, catName: 'Characteristic' },
    ...c.subCharacteristics.map(sc => ({ id: sc.id, name: sc.name, catId: c.id, catName: c.name })),
  ]).sort((a, b) => a.name.localeCompare(b.name));
}

function selectSuggestion(item) {
  searchInput.value = '';
  state.searchQuery = '';
  hideSuggestions();
  state.expanded.add(item.catId);
  render();
  setTimeout(() => {
    const el = document.getElementById('tax-item-' + item.id);
    if (!el) return;
    el.scrollIntoView({ block: 'start', behavior: 'smooth' });
    el.classList.remove('tax-search-highlight');
    // Force reflow so the animation restarts if the same item is searched twice in a row.
    void el.offsetWidth;
    el.classList.add('tax-search-highlight');
    setTimeout(() => el.classList.remove('tax-search-highlight'), 2200);
  }, 50);
}

function hideSuggestions() {
  suggestionsBox.hidden = true;
  suggestionsBox.innerHTML = '';
}

function renderSuggestions(query) {
  const q = query.trim().toLowerCase();
  if (!q) {
    hideSuggestions();
    return;
  }
  const matches = buildFlatList()
    .filter(item => item.name.toLowerCase().includes(q))
    .slice(0, 8);

  if (matches.length === 0) {
    hideSuggestions();
    return;
  }

  suggestionsBox.innerHTML = matches.map((item, i) => `
    <button type="button" class="tax-suggestion" data-index="${i}">
      <div class="tax-suggestion-name">${escapeHtml(item.name)}</div>
      <div class="tax-suggestion-meta">${escapeHtml(item.catName)}</div>
    </button>
  `).join('');
  suggestionsBox.hidden = false;

  suggestionsBox.querySelectorAll('.tax-suggestion').forEach((btn, i) => {
    btn.addEventListener('click', () => selectSuggestion(matches[i]));
  });
}

function showError(message) {
  errorBox.textContent = message;
  errorBox.hidden = false;
}

function initEventListeners() {
  root.addEventListener('click', e => {
    const catTrigger = e.target.closest('[data-action="toggle-cat"]');
    if (catTrigger) {
      toggleCategory(catTrigger.dataset.id);
      clearExpandAllHighlight();
      return;
    }
    const itemTrigger = e.target.closest('[data-action="toggle-tactic"]');
    if (itemTrigger) {
      toggleItemDefinition(itemTrigger.dataset.id);
    }
  });

  document.getElementById('expandAllBtn').addEventListener('click', () => {
    expandAll();
    clearExpandAllHighlight();
  });
  document.getElementById('collapseAllBtn').addEventListener('click', collapseAll);
  document.getElementById('toggleDefinitionsBtn').addEventListener('click', toggleDefinitions);

  searchInput.addEventListener('input', e => {
    state.searchQuery = e.target.value;
    renderSuggestions(state.searchQuery);
  });

  document.addEventListener('click', e => {
    if (!e.target.closest('.tax-search-wrap')) hideSuggestions();
  });

  initBackToTop();
}

// Shows the fixed "Back to top" button once the "QualiTact Quality
// Attributes" tree label (top-left of the tree) has scrolled above the
// viewport, so a left-column anchor is always available to jump back to —
// re-queried on every scroll rather than cached, since render() replaces
// the label's DOM node on every category toggle/search.
function initBackToTop() {
  const btn = document.getElementById('backToTopBtn');
  if (!btn) return;
  let ticking = false;
  function updateVisibility() {
    ticking = false;
    const label = document.querySelector('.tax-tree-label');
    const above = label ? label.getBoundingClientRect().bottom < 0 : false;
    btn.classList.toggle('visible', above);
  }
  window.addEventListener('scroll', () => {
    if (ticking) return;
    ticking = true;
    window.requestAnimationFrame(updateVisibility);
  });
  btn.addEventListener('click', () => window.scrollTo({ top: 0, behavior: 'smooth' }));
  updateVisibility();
}

async function init() {
  initEventListeners();
  showLoading('Fetching taxonomy...');
  try {
    const res = await fetchQualityAttributesTaxonomy();
    const characteristics = res?.response?.['quality-attributes'] || [];
    state.characteristics = normalizeCharacteristics(characteristics);
    render();
  } catch (err) {
    console.error('Error loading quality-attributes taxonomy:', err);
    showError('Failed to load the taxonomy from the API. Please try again later.');
  } finally {
    hideLoading();
  }
}

init();
