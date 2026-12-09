// Export functions module for filtered JSON data exports

import { allTriples, normalTriples, certaintyMap } from './dataProcessing.js';
import { shorten } from './utilities.js';
import { tacticDefinitions, tacticDefinitionsReferences } from '../data/tacticData.js';
import { fetchTacticsTaxonomy } from './apiClient.js';

// Some API reference entries come back as a single array element that is
// itself a stringified list, e.g. "'url1', 'url2'" — split those back into
// individual reference strings (mirrors taxonomyRefs.js splitStringifiedList).
function splitStringifiedList(raw) {
  const quoted = raw.match(/'([^']+)'/g);
  if (quoted && quoted.length > 1) {
    return quoted.map(m => m.slice(1, -1));
  }
  return [raw];
}

function formatDefinitionReferences(refs) {
  if (!refs || refs.length === 0) return null;
  const flat = [];
  refs.forEach(raw => {
    if (typeof raw !== 'string') return;
    flat.push(...splitStringifiedList(raw));
  });
  if (flat.length === 0) return null;
  return flat.join(', ');
}

/**
 * Builds a tacticShortName -> { Definition, DefinitionReferences } lookup from the
 * live API taxonomy endpoint. Falls back to null (caller then uses the local
 * tacticData.js data) if the API is unreachable, same "try live, catch -> local
 * fallback" pattern already used for the model itself in dataProcessing.js.
 */
async function fetchTacticDefinitionsMap() {
  try {
    const taxonomy = await fetchTacticsTaxonomy();
    const categories = taxonomy?.response?.categories || [];
    const map = new Map();
    categories.forEach(cat => {
      (cat.tactics || []).forEach(t => {
        if (!t.definition) return;
        const entry = { Definition: t.definition };
        const referencesText = formatDefinitionReferences(t.definitionReferences);
        if (referencesText) entry.DefinitionReferences = referencesText;
        map.set(t.id, entry);
      });
    });
    return map;
  } catch (error) {
    console.warn('Failed to fetch tactic definitions from API, falling back to local data:', error);
    return null;
  }
}

export async function exportFilteredJSON() {
  const selectedAttributes = $('#tree-QA').jstree('get_checked');
  const selectedTactics = $('#tree-Tactics').jstree('get_checked');
  const minCorrelation = parseFloat(document.getElementById('correlationSlider').value);
  const minCertainty = parseFloat(document.getElementById('certaintySlider').value);
  const tacticCorrelationThreshold = parseFloat(document.getElementById('correlationTacticSlider').value);
  const showPositive = document.getElementById('showPositive').checked;
  const showNegative = document.getElementById('showNegative').checked;
  const includeTacticRelations = document.getElementById('includeTacticRelations').checked;

  const definitionsMap = await fetchTacticDefinitionsMap();

  // Collect all filtered tactics
  const tacticSet = new Set();

  allTriples.forEach(({ subject, predicate, object }) => {
    if (subject.termType === 'Quad') {
      const tactic = subject.subject.value;
      const qualityAttr = subject.object.value;
      const metaProp = predicate.value;
      const metaVal = parseFloat(object.value);

      // only process scores of the model
      if (!metaProp.endsWith('Score')) return;

      if (selectedAttributes.length > 0 && !selectedAttributes.includes(qualityAttr)) return;
      if (selectedTactics.length > 0 && !selectedTactics.includes(tactic)) return;
      if (predicate.value.endsWith('Confidence')) return;

      // filter application
      if (Math.abs(metaVal) < tacticCorrelationThreshold && shorten(subject.predicate.value) === "affects") return;
      if (Math.abs(metaVal) < minCorrelation && shorten(subject.predicate.value) === "impacts") return;

      // only positive?
      if (showPositive && !showNegative && metaVal < 0) return;

      // only negaitve?
      if (showNegative && !showPositive && metaVal > 0) return;

      // certainty filter
      const key = `${tactic}|${qualityAttr}`;
      const certaintyVal = certaintyMap.get(key);
      if (certaintyVal === undefined || certaintyVal < minCertainty) return;

      tacticSet.add(tactic);
    }
  });

  // Hilfsfunktion: Erstellt ein Taktik-Objekt mit allen relevanten Eigenschaften
  function createTacticObject(tacticIri, includeScore = false, scoreValue = null) {
    const typeTriple = normalTriples.find(t =>
      t.subject.value === tacticIri &&
      t.predicate.value === 'http://www.w3.org/1999/02/22-rdf-syntax-ns#type'
    );
    const typeShort = typeTriple ? shorten(typeTriple.object.value) : null;
    const tacticShortName = shorten(tacticIri);

    const tacticObj = {
      Tactic: tacticShortName,
      Type: typeShort
    };

    if (includeScore && scoreValue !== null) {
      tacticObj.Score = +scoreValue.toFixed(4);
    }

    // Definition: bevorzugt aus der API (falls erreichbar), sonst lokaler Fallback
    const apiEntry = definitionsMap ? definitionsMap.get(tacticShortName) : undefined;
    if (apiEntry) {
      tacticObj.Definition = apiEntry.Definition;
      if (apiEntry.DefinitionReferences) {
        tacticObj.DefinitionReferences = apiEntry.DefinitionReferences;
      }
    } else if (tacticDefinitions[tacticShortName]) {
      tacticObj.Definition = tacticDefinitions[tacticShortName];
      if(tacticDefinitionsReferences[tacticShortName]) {
        tacticObj.DefinitionReferences = tacticDefinitionsReferences[tacticShortName];
      }
    }

    return tacticObj;
  }

  // Hilfsfunktion: Findet alle Taktiken, die von einer gegebenen Taktik beeinflusst werden (affects)
  function findAffects(tacticIri) {
    const affects = [];
    const seen = new Set();
    
    allTriples.forEach(({ subject, predicate, object }) => {
      if (subject.termType === 'Quad' && 
          shorten(subject.predicate.value) === "affects" &&
          subject.subject.value === tacticIri &&
          predicate.value.endsWith('Score')) {
        
        const metaVal = parseFloat(object.value);
        
        // Nur hinzufügen, wenn der Score-Wert über dem Schwellenwert liegt
        // UND die Zieltaktik auch im gefilterten tacticSet enthalten ist
        if (Math.abs(metaVal) >= tacticCorrelationThreshold) {
          const targetTactic = subject.object.value;
          if (tacticSet.has(targetTactic) && !seen.has(targetTactic)) {
            affects.push({ tacticIri: targetTactic, score: metaVal });
            seen.add(targetTactic);
          }
        }
      }
    });
    
    return affects;
  }

  // Hilfsfunktion: Findet alle Taktiken, die eine gegebene Taktik beeinflussen (impactedBy)
  function findAffectedBy(tacticIri) {
    const affectedBy = [];
    const seen = new Set();
    
    allTriples.forEach(({ subject, predicate, object }) => {
      if (subject.termType === 'Quad' && 
          shorten(subject.predicate.value) === "affects" &&
          subject.object.value === tacticIri &&
          predicate.value.endsWith('Score')) {
        
        const metaVal = parseFloat(object.value);
        
        // Nur hinzufügen, wenn der Score-Wert über dem Schwellenwert liegt
        // UND die Quelltaktik auch im gefilterten tacticSet enthalten ist
        if (Math.abs(metaVal) >= tacticCorrelationThreshold) {
          const sourceTactic = subject.subject.value;
          if (tacticSet.has(sourceTactic) && !seen.has(sourceTactic)) {
            affectedBy.push({ tacticIri: sourceTactic, score: metaVal });
            seen.add(sourceTactic);
          }
        }
      }
    });
    
    return affectedBy;
  }

  const result = { Scores: {} };

  allTriples.forEach(({ subject, predicate, object }) => {
    if (subject.termType === 'Quad') {
      // Nur CorrelationValue-Triple verarbeiten
      if (predicate.value !== 'http://example.org/Score') return;

      const tactic = subject.subject.value;
      const qualityAttr = subject.object.value;
      const correlation = parseFloat(object.value);

      if (selectedAttributes.length > 0 && !selectedAttributes.includes(qualityAttr)) return;
      if (selectedTactics.length > 0 && !selectedTactics.includes(tactic)) return;
      //Abbruch, wenn Certainty Triple
      if (predicate.value.endsWith('Confidence')) return;

      //Filter für Correlation Tactic
      if (Math.abs(correlation) < tacticCorrelationThreshold && shorten(subject.predicate.value) === "affects") return;
      if (Math.abs(correlation) < minCorrelation && shorten(subject.predicate.value) === "impacts") return;
      
      //Filter für nur positive Werte für Score
      if (showPositive && !showNegative && correlation < 0) return;

      //Filter für nur negative Werte für Score
      if (showNegative && !showPositive && correlation > 0) return;
      
      // Certainty aus globaler Map abrufen und Filter anwenden
      const certaintyKey = `${tactic}|${qualityAttr}`;
      const certaintyVal = certaintyMap.get(certaintyKey);
      if (certaintyVal === undefined || certaintyVal < minCertainty) return;

      const qaKey = shorten(qualityAttr);
      if (!result.Scores[qaKey]) {
        result.Scores[qaKey] = { Tactics: [] };
      }

      // Prüfen, ob diese Taktik bereits für das QA existiert
      const exists = result.Scores[qaKey].Tactics.some(
        t => t.Tactic === shorten(tactic)
      );
      if (!exists) {
        const tacticObj = createTacticObject(tactic, true, correlation);
        
        // Impacts und ImpactedBy nur hinzufügen, wenn Checkbox aktiviert ist
        if (includeTacticRelations) {
          // Impacts hinzufügen
          const affectTactics = findAffects(tactic);
          if (affectTactics.length > 0) {
            tacticObj.Affects = affectTactics.map(t => createTacticObject(t.tacticIri, true, t.score));
          }
          
          // ImpactedBy hinzufügen
          const affectedByTactics = findAffectedBy(tactic);
          if (affectedByTactics.length > 0) {
            tacticObj.AffectedBy = affectTactics.map(t => createTacticObject(t.tacticIri, true, t.score));
          }
        }

        result.Scores[qaKey].Tactics.push(tacticObj);
      }
    }
  });

  const blob = new Blob([JSON.stringify(result, null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = 'filtered_scores.json';
  link.click();
  URL.revokeObjectURL(url);
}

/**
 * Exports filtered JSON with correlations including certainty values
 * Separates QA-Tactic correlations from Tactic-Tactic correlations
 */
export function exportFilteredJSONwithCertainty() {
  const selectedAttributes = $('#tree-QA').jstree('get_checked') || [];
  const selectedTactics = $('#tree-Tactics').jstree('get_checked') || [];
  const minCorrelation = parseFloat(document.getElementById('correlationSlider').value);
  const minCertainty = parseFloat(document.getElementById('certaintySlider').value);
  const tacticCorrelationThreshold = parseFloat(document.getElementById('correlationTacticSlider').value);
  const showPositive = document.getElementById('showPositive').checked;
  const showNegative = document.getElementById('showNegative').checked;

  const result = { Correlations: { QualityAttributesAndTactics: {}, TacticsOnly: {} } };

  allTriples.forEach(({ subject, predicate, object }) => {
    if (subject.termType === 'Quad') {
      const tactic = subject.subject.value;
      const qualityAttr = subject.object.value;
      const correlation = parseFloat(object.value);
      const certaintyOrCorrelation = shorten(subject.predicate.value);
      const metaVal = parseFloat(object.value);

      // Filter nach Auswahl und minimaler Korrelation
      if (selectedAttributes.length > 0 && !selectedAttributes.includes(qualityAttr)) return;
      if (selectedTactics.length > 0 && !selectedTactics.includes(tactic)) return;
      if (Math.abs(correlation) < minCorrelation) return;
      // Abbruch, wenn Certainty-Triple
      if (predicate.value.endsWith('Confidence')) return;

      // Spezifische Filter
      if (certaintyOrCorrelation === "affects" && Math.abs(correlation) < tacticCorrelationThreshold) return;
      if (certaintyOrCorrelation === "impacts" && Math.abs(correlation) < minCorrelation) return;
      
      //Filter für nur positive Werte für Score
      if (showPositive && !showNegative && metaVal < 0) return;

      //Filter für nur negative Werte für Score
      if (showNegative && !showPositive && metaVal > 0) return;

      // Certainty aus globaler Map abrufen und Filter anwenden
      const certaintyKey = `${tactic}|${qualityAttr}`;
      const certaintyVal = certaintyMap.get(certaintyKey);
      if (certaintyVal === undefined || certaintyVal < minCertainty) return;

      const qaKey = shorten(qualityAttr);
      const tacticKey = shorten(tactic);

      if (certaintyOrCorrelation === "impacts") {
        // Ablage unter Correlations.QualityAttributesAndTactics
        if (!result.Correlations.QualityAttributesAndTactics[qaKey]) {
          result.Correlations.QualityAttributesAndTactics[qaKey] = { Tactics: [] };
        }
        const exists = result.Correlations.QualityAttributesAndTactics[qaKey].Tactics.some(
          t => t.Tactic === tacticKey
        );
        if (!exists) {
          result.Correlations.QualityAttributesAndTactics[qaKey].Tactics.push({
            Tactic: tacticKey,
            Correlation: +correlation.toFixed(4),
            Certainty: +certaintyVal.toFixed(2)
          });
        }
      } else if (certaintyOrCorrelation === "affects") {
        // Ablage unter Correlations.TacticsOnly
        if (!result.Correlations.TacticsOnly[tacticKey]) {
          result.Correlations.TacticsOnly[tacticKey] = [];
        }
        const exists = result.Correlations.TacticsOnly[tacticKey].some(
          qa => qa.QualityAttribute === qaKey
        );
        if (!exists) {
          result.Correlations.TacticsOnly[tacticKey].push({
            QualityAttribute: qaKey,
            Correlation: +correlation.toFixed(4),
            Certainty: +certaintyVal.toFixed(2)
          });
        }
      }
    }
  });

  // JSON-Datei erzeugen und downloaden
  const blob = new Blob([JSON.stringify(result, null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = 'filtered_correlations.json';
  link.click();
  URL.revokeObjectURL(url);
}

/**
 * Exports filtered JSON with tactics only (no quality attributes in main structure)
 * Includes optional tactic-to-tactic relationships (impacts/impactedBy)
 */
export async function exportFilteredJSONTacticsOnly() {
  const selectedAttributes = $('#tree-QA').jstree('get_checked') || [];
  const selectedTactics = $('#tree-Tactics').jstree('get_checked') || [];
  const minCorrelation = parseFloat(document.getElementById('correlationSlider').value);
  const minCertainty = parseFloat(document.getElementById('certaintySlider').value);
  const tacticCorrelationThreshold = parseFloat(document.getElementById('correlationTacticSlider').value);
  const showPositive = document.getElementById('showPositive').checked;
  const showNegative = document.getElementById('showNegative').checked;
  const includeTacticRelations = document.getElementById('includeTacticRelations').checked;
  const tacticSet = new Set();

  const definitionsMap = await fetchTacticDefinitionsMap();

  allTriples.forEach(({ subject, predicate, object }) => {
    if (subject.termType === 'Quad') {
      const tactic = subject.subject.value;
      const qualityAttr = subject.object.value;
      const metaProp = predicate.value;
      const metaVal = parseFloat(object.value);

      // Nur CorrelationValues weiterverarbeiten
      if (!metaProp.endsWith('Score')) return;

      if (selectedAttributes.length > 0 && !selectedAttributes.includes(qualityAttr)) return;
      if (selectedTactics.length > 0 && !selectedTactics.includes(tactic)) return;
      //Abbruch, wenn Certainty Triple
      if (predicate.value.endsWith('Confidence')) return;

      // Filter für Correlation Tactic
      if (Math.abs(metaVal) < tacticCorrelationThreshold && shorten(subject.predicate.value) === "affects") return;
      if (Math.abs(metaVal) < minCorrelation && shorten(subject.predicate.value) === "impacts") return;

      // Filter für nur positive Werte für Score
      if (showPositive && !showNegative && metaVal < 0) return;

      // Filter für nur negative Werte für Score
      if (showNegative && !showPositive && metaVal > 0) return;

      // Certainty-Filter anwenden
      const key = `${tactic}|${qualityAttr}`;
      const certaintyVal = certaintyMap.get(key);
      if (certaintyVal === undefined || certaintyVal < minCertainty) return;

      // Volle IRI merken, damit wir später den Typ lookupen können
      tacticSet.add(tactic);
    }
  });

  function createTacticObject(tacticIri) {
    const typeTriple = normalTriples.find(t =>
      t.subject.value === tacticIri &&
      t.predicate.value === 'http://www.w3.org/1999/02/22-rdf-syntax-ns#type'
    );
    const typeShort = typeTriple ? shorten(typeTriple.object.value) : null;
    const tacticShortName = shorten(tacticIri);

    const tacticObj = {
      Tactic: tacticShortName,
      Type: typeShort
    };

    // Definition: bevorzugt aus der API (falls erreichbar), sonst lokaler Fallback
    const apiEntry = definitionsMap ? definitionsMap.get(tacticShortName) : undefined;
    if (apiEntry) {
      tacticObj.Definition = apiEntry.Definition;
      if (apiEntry.DefinitionReferences) {
        tacticObj.DefinitionReferences = apiEntry.DefinitionReferences;
      }
    } else if (tacticDefinitions[tacticShortName]) {
      tacticObj.Definition = tacticDefinitions[tacticShortName];
      if(tacticDefinitionsReferences[tacticShortName]) {
        tacticObj.DefinitionReferences = tacticDefinitionsReferences[tacticShortName];
      }
    }

    return tacticObj;
  }

  // Jede Taktik muss einer Kategorie zugeordnet sein (hasCategory-Triple); fehlt sie, ist das ein Datenfehler.
  function getTacticCategory(tacticIri) {
    const categoryTriple = normalTriples.find(t =>
      t.subject.value === tacticIri &&
      t.predicate.value === 'http://example.org/hasCategory'
    );
    if (!categoryTriple) {
      throw new Error(`Tactic "${shorten(tacticIri)}" has no category (missing hasCategory triple).`);
    }
    return shorten(categoryTriple.object.value);
  }

  function findAffects(tacticIri) {
    const affects = [];
    const seen = new Set();
    
    allTriples.forEach(({ subject, predicate, object }) => {
      if (subject.termType === 'Quad' && 
          shorten(subject.predicate.value) === "affects" &&
          subject.subject.value === tacticIri &&
          predicate.value.endsWith('Score')) {
        
        const metaVal = parseFloat(object.value);
        
        // Only add if score is above the threshold and target tactic is also included in the filtered tacticSet
        if (Math.abs(metaVal) >= tacticCorrelationThreshold) {
          const targetTactic = subject.object.value;
          if (tacticSet.has(targetTactic) && !seen.has(targetTactic)) {
            affects.push({ tacticIri: targetTactic, score: metaVal });
            seen.add(targetTactic);
          }
        }
      }
    });
    
    return affects;
  }

  function findAffectedBy(tacticIri) {
    const affectedBy = [];
    const seen = new Set();
    
    allTriples.forEach(({ subject, predicate, object }) => {
      if (subject.termType === 'Quad' && 
          shorten(subject.predicate.value) === "affects" &&
          subject.object.value === tacticIri &&
          predicate.value.endsWith('Score')) {
        
        const metaVal = parseFloat(object.value);

        // Only add if score is above the threshold and source tactic is also included in the filtered tacticSet
        if (Math.abs(metaVal) >= tacticCorrelationThreshold) {
          const sourceTactic = subject.subject.value;
          if (tacticSet.has(sourceTactic) && !seen.has(sourceTactic)) {
            affectedBy.push({ tacticIri: sourceTactic, score: metaVal });
            seen.add(sourceTactic);
          }
        }
      }
    });
    
    return affectedBy;
  }

  // Taktiken nach Kategorie gruppieren
  const categoryMap = new Map(); // categoryName -> tacticObj[]

  Array.from(tacticSet).forEach(tacticIri => {
    const tacticObj = createTacticObject(tacticIri);

    if (includeTacticRelations) {
      const affectTactics = findAffects(tacticIri);
      if (affectTactics.length > 0) {
        tacticObj.Affects = affectTactics.map(t => {
          const obj = createTacticObject(t.tacticIri);
          obj.Score = +t.score.toFixed(4);
          return obj;
        });
      }

      const affectedByTactics = findAffectedBy(tacticIri);
      if (affectedByTactics.length > 0) {
        tacticObj.AffectedBy = affectedByTactics.map(t => {
          const obj = createTacticObject(t.tacticIri);
          obj.Score = +t.score.toFixed(4);
          return obj;
        });
      }
    }

    const categoryName = getTacticCategory(tacticIri);
    if (!categoryMap.has(categoryName)) {
      categoryMap.set(categoryName, []);
    }
    categoryMap.get(categoryName).push(tacticObj);
  });

  const result = {
    Categories: Array.from(categoryMap.entries())
      .map(([categoryName, tactics]) => ({
        Category: categoryName,
        Tactics: tactics.slice().sort((a, b) => a.Tactic.localeCompare(b.Tactic))
      }))
      .sort((a, b) => a.Category.localeCompare(b.Category))
  };

  const blob = new Blob([JSON.stringify(result, null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = 'filtered_tactics.json';
  link.click();
  URL.revokeObjectURL(url);
}
