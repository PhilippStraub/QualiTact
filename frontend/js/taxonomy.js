// Entry point for the /taxonomy/tactic subpage — renders the tactic taxonomy (categories ->
// design/implementation tactics) fetched live from the API, with expand/collapse,
// definitions toggle, and tactic search. Definitions are included directly in the
// taxonomy API response, so no extra per-tactic requests are needed.

import { fetchTacticsTaxonomy } from './modules/apiClient.js';
import { showLoading, hideLoading } from './modules/utilities.js';
import { escapeHtml, renderReferences } from './modules/taxonomyRefs.js';
import { applyBackendOnlyNavState } from './modules/backendAvailability.js';

applyBackendOnlyNavState();

const state = {
  categories: [],      // [{ id, displayName, design: [...], implementation: [...] }]
  expanded: new Set(),
  showDefinitions: true,       // default shown/hidden state, set via the toolbar toggle
  tacticOverrides: new Map(),  // tacticId -> boolean, set by clicking an individual tactic
  searchQuery: '',
};

const root = document.getElementById('taxonomyRoot');
const errorBox = document.getElementById('taxonomyError');
const searchInput = document.getElementById('taxSearchInput');
const suggestionsBox = document.getElementById('taxSuggestions');

function toDisplayName(categoryId) {
  return categoryId.replace(/_/g, ' ');
}

function byName(a, b) {
  return a.name.localeCompare(b.name);
}

function normalizeCategories(rawCategories) {
  return rawCategories
    .map(cat => {
      const design = cat.tactics.filter(t => t.type === 'DesignTactic').slice().sort(byName);
      const implementation = cat.tactics.filter(t => t.type === 'ImplementationTactic').slice().sort(byName);
      return {
        id: cat.id,
        displayName: toDisplayName(cat.id),
        design,
        implementation,
      };
    })
    .sort((a, b) => a.displayName.localeCompare(b.displayName));
}

function clearExpandAllHighlight() {
  document.getElementById('expandAllBtn').classList.remove('tax-pill-btn-highlight');
}

function toggleCategory(catId) {
  if (state.expanded.has(catId)) {
    state.expanded.delete(catId);
  } else {
    state.expanded.add(catId);
  }
  render();
}

function expandAll() {
  state.categories.forEach(cat => state.expanded.add(cat.id));
  render();
}

function collapseAll() {
  state.expanded.clear();
  render();
}

function toggleDefinitions() {
  state.showDefinitions = !state.showDefinitions;
  state.tacticOverrides.clear();
  render();
}

function toggleTacticDefinition(tacticId) {
  const current = state.tacticOverrides.has(tacticId) ? state.tacticOverrides.get(tacticId) : state.showDefinitions;
  state.tacticOverrides.set(tacticId, !current);
  render();
}

function isDefinitionShown(tacticId) {
  return state.tacticOverrides.has(tacticId) ? state.tacticOverrides.get(tacticId) : state.showDefinitions;
}

function renderDefinition(tactic) {
  if (!tactic.definition) return '';
  if (!isDefinitionShown(tactic.id)) return '';
  return `<p class="tax-tactic-def">${escapeHtml(tactic.definition)}${renderReferences(tactic)}</p>`;
}

function renderTactic(tactic, kind) {
  return `
    <div class="tax-tactic ${kind}">
      <div class="tax-tactic-name" id="tax-item-${escapeHtml(tactic.id)}" data-action="toggle-tactic" data-id="${escapeHtml(tactic.id)}">${escapeHtml(tactic.name)}</div>
      ${renderDefinition(tactic)}
    </div>
  `;
}

const GRID_COLUMN_CLASS = { design: 'tax-col-design', implementation: 'tax-col-impl' };

function renderTacticList(tactics, kind) {
  if (tactics.length === 0) return '';
  return `<div class="tax-col tax-body-row ${GRID_COLUMN_CLASS[kind]}">${tactics.map(t => renderTactic(t, kind)).join('')}</div>`;
}

function renderCategory(cat) {
  const isExpanded = state.expanded.has(cat.id);
  const hasDesign = cat.design.length > 0;
  const hasImplementation = cat.implementation.length > 0;
  const count = cat.design.length + cat.implementation.length;

  // One continuous connector line (not several disjoint segments): whenever
  // an implementation tactic exists, it spans all the way from the name to
  // the implementation pill in a single piece — passing underneath the
  // design pill, which only masks a small padded area around its own text
  // (see .tax-cat-subhead padding), so the line reads as continuous with a
  // small breathing-room gap around the label rather than a big broken gap.
  // When there's a design tactic but no implementation tactic, the connector
  // stops right at the design pill instead — no stroke trails off into
  // nothing after it.
  let connector = '';
  if (hasImplementation) {
    connector = `<div class="tax-connector tax-connector-full"></div>`;
  } else if (hasDesign) {
    connector = `<div class="tax-connector tax-connector-lead"></div>`;
  }

  return `
    <li class="tax-cat" id="cat-${escapeHtml(cat.id)}">
      <div class="tax-cat-grid">
        <button type="button" class="tax-cat-toggle ${isExpanded ? 'expanded' : ''} tax-col-name" data-action="toggle-cat" data-id="${escapeHtml(cat.id)}">
          <span class="chevron">${isExpanded ? '▾' : '▸'}</span>
          <span class="tax-cat-name">${escapeHtml(cat.displayName)}</span>
          <span class="tax-cat-count">(${count})</span>
        </button>
        ${connector}
        ${hasDesign ? `<div class="tax-col-design tax-subhead-row tax-cat-subhead" data-action="toggle-cat" data-id="${escapeHtml(cat.id)}">Design Tactics <span class="n">· ${cat.design.length}</span></div>` : ''}
        ${hasImplementation ? `<div class="tax-col-impl tax-subhead-row tax-cat-subhead" data-action="toggle-cat" data-id="${escapeHtml(cat.id)}">Implementation Tactics <span class="n">· ${cat.implementation.length}</span></div>` : ''}

        ${isExpanded ? renderTacticList(cat.design, 'design') : ''}
        ${isExpanded ? renderTacticList(cat.implementation, 'implementation') : ''}
      </div>
    </li>
  `;
}

function render() {
  root.innerHTML = `
    <div class="tax-tree-wrap">
      <div class="tax-tree-label">
        <span>QualiTact Architectural Tactics</span>
      </div>
      <ul class="tax-tree">
        ${state.categories.map(renderCategory).join('')}
      </ul>
    </div>
  `;

  const toggleBtn = document.getElementById('toggleDefinitionsBtn');
  const toggleBox = document.getElementById('toggleDefinitionsBox');
  toggleBtn.setAttribute('aria-pressed', String(state.showDefinitions));
  toggleBox.classList.toggle('checked', state.showDefinitions);
}

function buildFlatTacticList() {
  return state.categories.flatMap(cat => [
    ...cat.design.map(t => ({ id: t.id, name: t.name, catId: cat.id, catName: cat.displayName, type: 'Design' })),
    ...cat.implementation.map(t => ({ id: t.id, name: t.name, catId: cat.id, catName: cat.displayName, type: 'Implementation' })),
  ]).sort((a, b) => a.name.localeCompare(b.name));
}

function selectSuggestion(tactic) {
  searchInput.value = '';
  state.searchQuery = '';
  hideSuggestions();
  state.expanded.add(tactic.catId);
  render();
  setTimeout(() => {
    const el = document.getElementById('tax-item-' + tactic.id);
    if (!el) return;
    el.scrollIntoView({ block: 'start', behavior: 'smooth' });
    el.classList.remove('tax-search-highlight');
    // Force reflow so the animation restarts if the same tactic is searched twice in a row.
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
  const matches = buildFlatTacticList()
    .filter(t => t.name.toLowerCase().includes(q))
    .slice(0, 8);

  if (matches.length === 0) {
    hideSuggestions();
    return;
  }

  suggestionsBox.innerHTML = matches.map((t, i) => `
    <button type="button" class="tax-suggestion" data-index="${i}">
      <div class="tax-suggestion-name">${escapeHtml(t.name)}</div>
      <div class="tax-suggestion-meta">${t.type} · ${escapeHtml(t.catName)}</div>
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
    const tacticTrigger = e.target.closest('[data-action="toggle-tactic"]');
    if (tacticTrigger) {
      toggleTacticDefinition(tacticTrigger.dataset.id);
    }
  });

  const expandAllBtn = document.getElementById('expandAllBtn');
  expandAllBtn.addEventListener('click', () => {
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

// Shows the fixed "Back to top" button once the "QualiTact Architectural
// Tactics" tree label (top-left of the tree) has scrolled above the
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
    const res = await fetchTacticsTaxonomy();
    const categories = res?.response?.categories || [];
    state.categories = normalizeCategories(categories);
    render();
  } catch (err) {
    console.error('Error loading taxonomy:', err);
    showError('Failed to load the taxonomy from the API. Please try again later.');
  } finally {
    hideLoading();
  }
}

init();
