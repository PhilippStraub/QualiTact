// Admin "Model Update" page: upload form + status polling + CSV export

import { uploadModelUpdate, fetchUpdateStatus, fetchModelCsv } from './modules/apiClient.js';
import { applyBackendOnlyNavState } from './modules/backendAvailability.js';

applyBackendOnlyNavState();

// Multipart field names below must match the FastAPI File(alias=...) values
// expected by semantic_model_data_receptor/api.py exactly.
const EXPECTED_FILES = [
  { inputId: 'qaClassificationFile', fieldName: 'quality-attribute-classification-overview.xlsx' },
  { inputId: 'tacticClassificationFile', fieldName: 'tactic-classification-overview.xlsx' },
  { inputId: 'qaDataFile', fieldName: 'data-quality-attributes.xlsx' },
  { inputId: 'tacticDataFile', fieldName: 'data-tactics.xlsx' },
];

const POLL_INTERVAL_MS = 4000;
let pollTimer = null;

function validateFile(inputId, expectedName) {
  const input = document.getElementById(inputId);
  const statusEl = document.getElementById(`${inputId}Status`);
  const file = input.files[0];

  if (!file) {
    statusEl.textContent = '';
    statusEl.className = 'file-check';
    return false;
  }

  if (file.name === expectedName) {
    statusEl.textContent = `✓ ${file.name}`;
    statusEl.className = 'file-check file-check-ok';
    return true;
  }

  statusEl.textContent = `✗ "${file.name}" does not match required filename "${expectedName}"`;
  statusEl.className = 'file-check file-check-error';
  return false;
}

function updateSubmitState() {
  const allFilesValid = EXPECTED_FILES
    .map(f => validateFile(f.inputId, f.fieldName))
    .every(Boolean);
  const updateId = document.getElementById('updateIdInput').value.trim();
  document.getElementById('submitUpdateBtn').disabled = !(allFilesValid && updateId);
}

function showFormMessage(message, kind) {
  const el = document.getElementById('updateFormMessage');
  el.textContent = message;
  el.className = `admin-form-message ${kind}`;
}

function setSubmitting(isSubmitting) {
  document.getElementById('submitUpdateBtn').disabled = isSubmitting;
}

async function handleSubmit(event) {
  event.preventDefault();

  const updateId = document.getElementById('updateIdInput').value.trim();
  const formData = new FormData();
  formData.append('update_id', updateId);
  EXPECTED_FILES.forEach(f => {
    const file = document.getElementById(f.inputId).files[0];
    formData.append(f.fieldName, file, file.name);
  });

  setSubmitting(true);
  showFormMessage('Uploading and dispatching update…', 'success');

  try {
    const result = await uploadModelUpdate(formData);
    showFormMessage(result.message || `Update "${result.update_id}" dispatched successfully.`, 'success');
    startStatusPolling(result.update_id);
  } catch (error) {
    showFormMessage(`Upload failed: ${error.message}`, 'error');
  } finally {
    updateSubmitState();
  }
}

function startStatusPolling(updateId) {
  clearInterval(pollTimer);
  document.getElementById('updateStatusPanel').hidden = false;
  document.getElementById('statusUpdateId').textContent = updateId;

  pollStatus(updateId);
  pollTimer = setInterval(() => pollStatus(updateId), POLL_INTERVAL_MS);
}

async function pollStatus(updateId) {
  try {
    const statusData = await fetchUpdateStatus(updateId);
    renderStatus(statusData);
    if (statusData.overall_status === 'completed' || statusData.overall_status === 'failed') {
      clearInterval(pollTimer);
    }
  } catch (error) {
    if (error.status === 404) {
      // Status not indexed yet (event still propagating) — keep polling.
      return;
    }
    console.error('Error polling update status:', error);
    clearInterval(pollTimer);
  }
}

function renderStatus(statusData) {
  const badge = document.getElementById('statusBadge');
  badge.textContent = statusData.overall_status;
  badge.className = `status-badge status-badge-${statusData.overall_status}`;

  document.getElementById('statusTimestamps').textContent =
    `Initiated: ${new Date(statusData.initiated_at).toLocaleString()} · Last updated: ${new Date(statusData.last_updated).toLocaleString()}`;

  const currentServiceEl = document.getElementById('statusCurrentService');
  currentServiceEl.textContent = statusData.current_service
    ? `Currently processing: ${statusData.current_service}`
    : '';

  const errorEl = document.getElementById('statusErrorDetails');
  errorEl.textContent = statusData.has_errors ? (statusData.error_details || 'An error occurred.') : '';

  const timeline = document.getElementById('statusEventTimeline');
  timeline.innerHTML = '';
  statusData.events.forEach(evt => {
    const li = document.createElement('li');
    const label = document.createElement('span');
    label.className = 'event-service';
    label.textContent = `${evt.event_type} · ${evt.service}${evt.error_details ? ` — ${evt.error_details}` : ''}`;
    const time = document.createElement('span');
    time.className = 'event-time';
    time.textContent = new Date(evt.timestamp).toLocaleTimeString();
    li.appendChild(label);
    li.appendChild(time);
    timeline.appendChild(li);
  });
}

function base64ToBlob(base64Content, mimeType) {
  const byteChars = atob(base64Content);
  const byteNumbers = new Array(byteChars.length);
  for (let i = 0; i < byteChars.length; i++) {
    byteNumbers[i] = byteChars.charCodeAt(i);
  }
  return new Blob([new Uint8Array(byteNumbers)], { type: mimeType });
}

function downloadBlob(filename, blob) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

async function handleCsvDownload() {
  const btn = document.getElementById('downloadCsvBtn');
  const metaEl = document.getElementById('csvMeta');
  btn.disabled = true;
  metaEl.textContent = 'Fetching latest CSV files…';

  try {
    const data = await fetchModelCsv();
    const { metadata, files } = data.response;

    files.forEach(file => {
      downloadBlob(file.filename, base64ToBlob(file.content, 'text/csv'));
    });

    metaEl.textContent = `Downloaded ${files.length} file(s) for update_id "${metadata.update_id}" (as of ${new Date(metadata.timestamp).toLocaleString()}).`;
  } catch (error) {
    metaEl.textContent = error.status === 404
      ? 'No CSV files found yet — push a model update first.'
      : `Error fetching CSV files: ${error.message}`;
  } finally {
    btn.disabled = false;
  }
}

function handleClearFile(event) {
  const button = event.currentTarget;
  const input = document.getElementById(button.dataset.target);
  input.value = '';
  input.dispatchEvent(new Event('change', { bubbles: true }));
}

function init() {
  EXPECTED_FILES.forEach(f => {
    document.getElementById(f.inputId).addEventListener('change', updateSubmitState);
  });
  document.querySelectorAll('.file-clear-btn').forEach(btn => {
    btn.addEventListener('click', handleClearFile);
  });
  document.getElementById('updateIdInput').addEventListener('input', updateSubmitState);
  document.getElementById('modelUpdateForm').addEventListener('submit', handleSubmit);
  document.getElementById('downloadCsvBtn').addEventListener('click', handleCsvDownload);
}

document.addEventListener('DOMContentLoaded', init);
