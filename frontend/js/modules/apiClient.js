// API client module for fetching data from QualiTact backend

const API_BASE_URL = '/api';

/**
 * Fetches the full semantic model from the backend
 * @returns {Promise<string>} RDF Turtle data as string
 */
export async function fetchFullModel() {
  try {
    const response = await fetch(`${API_BASE_URL}/model`, {
      method: 'GET',
      headers: {
        'Accept': 'application/json',
      },
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    const data = await response.json();
    
    // Extract TTL string from response
    if (data.response && data.response.model) {
      return data.response.model;
    } else {
      throw new Error('Invalid response format: missing TTL data');
    }
  } catch (error) {
    console.error('Error fetching semantic model:', error);
    throw error;
  }
}

/**
 * Fetches quality attributes list
 * @param {number} minScore - Minimum relevance score (default: 0.06)
 * @returns {Promise<Object>} Quality attributes data
 */
export async function fetchQualityAttributes(minScore = 0.06) {
  try {
    const url = `${API_BASE_URL}/model/quality-attributes?minScore=${minScore}`;
    const response = await fetch(url, {
      method: 'GET',
      headers: {
        'Accept': 'application/json',
      },
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    return await response.json();
  } catch (error) {
    console.error('Error fetching quality attributes:', error);
    throw error;
  }
}

/**
 * Fetches tactics list
 * @param {number} minScore - Minimum relevance score (default: 0.2)
 * @returns {Promise<Object>} Tactics data
 */
export async function fetchTactics(minScore = 0.2) {
  try {
    const url = `${API_BASE_URL}/model/tactics?minScore=${minScore}`;
    const response = await fetch(url, {
      method: 'GET',
      headers: {
        'Accept': 'application/json',
      },
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    return await response.json();
  } catch (error) {
    console.error('Error fetching tactics:', error);
    throw error;
  }
}

/**
 * Fetches the hierarchical tactics taxonomy (categories -> design/implementation tactics)
 * @returns {Promise<Object>} Taxonomy data ({ metadata, categories: [{ id, type, tactics }] })
 */
export async function fetchTacticsTaxonomy() {
  try {
    const response = await fetch(`${API_BASE_URL}/model/tactics/taxonomy`, {
      method: 'GET',
      headers: {
        'Accept': 'application/json',
      },
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    return await response.json();
  } catch (error) {
    console.error('Error fetching tactics taxonomy:', error);
    throw error;
  }
}

/**
 * Fetches the hierarchical quality-attributes taxonomy (characteristics -> sub-characteristics)
 * @returns {Promise<Object>} Taxonomy data ({ metadata, "quality-attributes": [{ id, name, definition, definitionReferences, subCharacteristics }] })
 */
export async function fetchQualityAttributesTaxonomy() {
  try {
    const response = await fetch(`${API_BASE_URL}/model/quality-attributes/taxonomy`, {
      method: 'GET',
      headers: {
        'Accept': 'application/json',
      },
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    return await response.json();
  } catch (error) {
    console.error('Error fetching quality-attributes taxonomy:', error);
    throw error;
  }
}

/**
 * Fetches a single tactic by ID
 * @param {string} tacticId - Tactic identifier
 * @returns {Promise<Object>} Tactic details
 */
export async function fetchTactic(tacticId) {
  try {
    const response = await fetch(`${API_BASE_URL}/model/tactics/${tacticId}`, {
      method: 'GET',
      headers: {
        'Accept': 'application/json',
      },
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    return await response.json();
  } catch (error) {
    console.error(`Error fetching tactic ${tacticId}:`, error);
    throw error;
  }
}

/**
 * Fetches a single quality attribute by ID
 * @param {string} qaId - Quality attribute identifier
 * @returns {Promise<Object>} Quality attribute details
 */
export async function fetchQualityAttribute(qaId) {
  try {
    const response = await fetch(`${API_BASE_URL}/model/quality-attributes/${qaId}`, {
      method: 'GET',
      headers: {
        'Accept': 'application/json',
      },
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    return await response.json();
  } catch (error) {
    console.error(`Error fetching quality attribute ${qaId}:`, error);
    throw error;
  }
}

/**
 * Builds an Error carrying the parsed response body and HTTP status,
 * so callers can branch on error.status (e.g. 404 vs 400) without re-parsing.
 */
async function buildResponseError(response) {
  const data = await response.json().catch(() => null);
  const message = data?.detail || data?.error || `HTTP error! status: ${response.status}`;
  const error = new Error(message);
  error.status = response.status;
  return error;
}

/**
 * Uploads a semantic model update (4 required .xlsx files + update_id) to
 * POST /api/admin/model/update. See semantic_model_data_receptor/api.py for
 * the exact multipart field names expected by the API.
 * @param {FormData} formData - must contain 'update_id' and the 4 file fields
 * @returns {Promise<Object>} UpdateResponse ({ status, update_id, message, queues_published })
 */
export async function uploadModelUpdate(formData) {
  const response = await fetch(`${API_BASE_URL}/admin/model/update`, {
    method: 'POST',
    body: formData,
  });

  if (!response.ok) {
    throw await buildResponseError(response);
  }

  return await response.json();
}

/**
 * Fetches the processing status of a model update by its update_id.
 * @param {string} updateId
 * @returns {Promise<Object>} StatusResponse ({ overall_status, events, has_errors, ... })
 */
export async function fetchUpdateStatus(updateId) {
  const response = await fetch(`${API_BASE_URL}/admin/model/update/status?update_id=${encodeURIComponent(updateId)}`, {
    method: 'GET',
    headers: {
      'Accept': 'application/json',
    },
  });

  if (!response.ok) {
    throw await buildResponseError(response);
  }

  return await response.json();
}

/**
 * Fetches the latest model score CSV files (base64-encoded content).
 * @returns {Promise<Object>} { response: { metadata, files: [{ filename, content }] } }
 */
export async function fetchModelCsv() {
  const response = await fetch(`${API_BASE_URL}/admin/model/csv`, {
    method: 'GET',
    headers: {
      'Accept': 'application/json',
    },
  });

  if (!response.ok) {
    throw await buildResponseError(response);
  }

  return await response.json();
}

/**
 * Checks API health status
 * @returns {Promise<Object>} Health status
 */
export async function checkHealth() {
  try {
    const response = await fetch(`${API_BASE_URL}/health`, {
      method: 'GET',
      headers: {
        'Accept': 'application/json',
      },
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    return await response.json();
  } catch (error) {
    console.error('Error checking API health:', error);
    throw error;
  }
}
