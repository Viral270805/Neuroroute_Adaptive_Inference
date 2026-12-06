const api = '/api';
let toastTimer;
let imageDataUrl = null;

const percent = (value) => `${Math.round(Number(value || 0) * 100)}%`;
const money = (value) => `$${Number(value || 0).toFixed(4)}`;
const title = (value) => String(value || '').replace(/_/g, ' ').replace(/\b\w/g, (letter) => letter.toUpperCase());
const escapeHtml = (value) => String(value ?? '').replace(/[&<>'"]/g, (char) => ({ '&':'&amp;', '<':'&lt;', '>':'&gt;', "'":'&#39;', '"':'&quot;' }[char]));

async function request(path, options = {}) {
  const response = await fetch(`${api}${path}`, { headers: { 'Content-Type': 'application/json' }, ...options });
  if (!response.ok) throw new Error(`${path} returned ${response.status}`);
  return response.json();
}

function toast(message) {
  const element = document.getElementById('toast');
  element.innerHTML = `<b>NeuroRoute</b><br>${escapeHtml(message)}`;
  element.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => element.classList.remove('show'), 5200);
}

function syncVisionUpload() {
  const isImage = document.getElementById('input-type').value === 'image';
  document.getElementById('vision-upload').hidden = !isImage;
}

function clearImage() {
  imageDataUrl = null;
  document.getElementById('image-file').value = '';
  document.getElementById('image-ready').hidden = true;
  document.getElementById('image-preview').removeAttribute('src');
}

function setVisionProvider(vision) {
  const provider = document.getElementById('vision-provider');
  if (!vision) { provider.hidden = true; provider.textContent = ''; return; }
  provider.hidden = false;
  provider.textContent = vision.actual_api_analysis ? `Live vision · ${vision.model}` : `Local vision · ${vision.provider}`;
}

function renderGraph(nodes) {
  document.getElementById('graph').innerHTML = nodes.map((node, index) => `${index ? '<span class="arrow">→</span>' : ''}<div class="node ${node.kind}"><b>${escapeHtml(node.label)}</b><span>${escapeHtml(node.kind)}</span></div>`).join('');
}

function renderComponents(components) {
  document.getElementById('components').innerHTML = components.map((component) => `<article class="component ${component.category}"><div class="component-top"><span class="category">${escapeHtml(component.category)}</span><span class="status">${escapeHtml(component.status)}</span></div><h3>${escapeHtml(component.label)}</h3><p class="role">${escapeHtml(component.role)}</p><p class="output">${escapeHtml(component.output)}</p><div class="stats"><span>LATENCY<b>${component.latency_ms} ms</b></span><span>COST<b>${money(component.cost_usd)}</b></span><span>CONF.<b>${percent(component.confidence)}</b></span></div></article>`).join('');
}

function renderTrace(trace) {
  document.getElementById('trace').innerHTML = trace.map((entry) => `<li><b>${escapeHtml(entry.stage)}</b><span>${escapeHtml(entry.detail)}</span></li>`).join('');
}

function render(result, vision = null) {
  if (!result?.complexity || !result?.graph || !Array.isArray(result.components)) throw new Error('An older backend is still running.');
  const complexity = result.complexity;
  document.getElementById('run-id').textContent = String(result.run_id).padStart(3, '0');
  document.getElementById('route-title').textContent = `${title(complexity.tier)} route · ${title(complexity.risk)} risk`;
  document.getElementById('route-description').textContent = complexity.decision;
  document.getElementById('signals').innerHTML = complexity.signals.map((item) => `<span>${escapeHtml(item)}</span>`).join('');
  document.getElementById('confidence').textContent = percent(result.confidence);
  document.getElementById('confidence-note').innerHTML = result.escalated ? `<b>Verifier added</b> · ${escapeHtml(result.escalation_reason)}` : `Threshold ${percent(result.threshold)} met without escalation`;
  document.getElementById('latency').textContent = `${result.latency_ms} ms`;
  document.getElementById('latency-note').innerHTML = `<b>${result.saved_latency_pct}% faster</b> than fixed route`;
  document.getElementById('cost').textContent = money(result.cost_usd);
  document.getElementById('cost-note').innerHTML = `<b>${result.saved_cost_pct}% lower</b> than fixed route`;
  document.getElementById('route-badge').textContent = result.escalated ? 'VERIFIED ROUTE' : 'EFFICIENT STOP';
  document.getElementById('input-badge').textContent = `${title(result.input_type)} INPUT`;
  document.getElementById('final-answer').textContent = result.final_answer;
  document.getElementById('component-count').textContent = `${result.components.length} component${result.components.length === 1 ? '' : 's'} executed`;
  document.getElementById('escalation-state').textContent = result.escalated ? 'Independent verification complete' : 'No escalation required';
  document.getElementById('route-caption').textContent = result.escalated ? 'The confidence gate added a verifier because this route needed additional assurance.' : 'The system stopped as soon as the capable route met its confidence threshold.';
  document.getElementById('adaptive-latency').textContent = `${result.latency_ms} ms`;
  document.getElementById('fixed-latency').textContent = `${result.baseline_latency_ms} ms`;
  document.getElementById('adaptive-cost').textContent = money(result.cost_usd);
  document.getElementById('fixed-cost').textContent = money(result.baseline_cost_usd);
  document.getElementById('adaptive-latency-bar').style.width = `${Math.max(6, 100 - result.saved_latency_pct)}%`;
  document.getElementById('adaptive-cost-bar').style.width = `${Math.max(6, 100 - result.saved_cost_pct)}%`;
  renderGraph(result.graph.nodes);
  renderComponents(result.components);
  renderTrace(result.trace);
  setVisionProvider(vision);
}

function renderEvaluation(report) {
  document.getElementById('eval-latency').textContent = `${report.latency_saved_pct}%`;
  document.getElementById('eval-cost').textContent = `${report.cost_saved_pct}%`;
  document.getElementById('evaluation-body').innerHTML = report.rows.map((row) => `<tr><td>${escapeHtml(row.category)}</td><td>${row.adaptive_latency_ms} ms</td><td>${row.fixed_latency_ms} ms</td><td>${money(row.adaptive_cost_usd)}</td><td>${money(row.fixed_cost_usd)}</td><td>${percent(row.adaptive_quality)} / ${percent(row.fixed_quality)}</td></tr>`).join('');
  document.getElementById('methodology').textContent = report.methodology;
}

async function run(path, body) {
  const button = document.getElementById('run-button');
  button.disabled = true;
  button.innerHTML = 'Designing route…';
  try {
    const response = await request(path, { method: 'POST', body: JSON.stringify(body) });
    if (response.route && response.vision) {
      render(response.route, response.vision);
      const match = response.vision.reference_label ? ` Reference match: ${response.vision.reference_label} (${Math.round(response.vision.reference_confidence * 100)}%).` : '';
      toast(`${response.vision.notice}${match}`);
    } else {
      render(response);
    }
  } catch (error) { console.error(error); toast('Route failed. Restart with --reload and confirm the image is under 8 MB.'); }
  finally { button.disabled = false; button.innerHTML = 'Run adaptive route <span>→</span>'; }
}

document.getElementById('route-form').addEventListener('submit', (event) => {
  event.preventDefault();
  const prompt = document.getElementById('prompt').value.trim();
  if (prompt.length < 3) return toast('Enter a task with at least three characters.');
  const inputType = document.getElementById('input-type').value;
  if (inputType === 'image') {
    if (!imageDataUrl) return toast('Choose an image before starting a live vision route.');
    return run('/vision/analyze', { prompt, image_data_url: imageDataUrl });
  }
  run('/run', { prompt, input_type: inputType });
});
document.addEventListener('click', (event) => { const preset = event.target.closest('[data-preset]'); if (preset) run('/preset', { preset: preset.dataset.preset }); });
document.getElementById('input-type').addEventListener('change', syncVisionUpload);
document.getElementById('clear-image').addEventListener('click', clearImage);
document.getElementById('image-file').addEventListener('change', (event) => {
  const [file] = event.target.files;
  if (!file) return clearImage();
  if (file.size > 8 * 1024 * 1024) { clearImage(); return toast('Choose an image under 8 MB.'); }
  const reader = new FileReader();
  reader.onload = () => {
    imageDataUrl = reader.result;
    document.getElementById('image-preview').src = imageDataUrl;
    document.getElementById('image-name').textContent = file.name;
    document.getElementById('image-size').textContent = `${(file.size / 1024 / 1024).toFixed(2)} MB · ready for vision API`;
    document.getElementById('image-ready').hidden = false;
  };
  reader.readAsDataURL(file);
});

async function start() {
  const status = document.getElementById('service-status');
  const wrapper = status.parentElement;
  try {
    const health = await request('/health');
    if (health.service !== 'NeuroRoute') throw new Error('Incorrect service');
    const [state, evaluation] = await Promise.all([request('/state'), request('/evaluation')]);
    render(state); renderEvaluation(evaluation);
    status.textContent = `Engine ready · v${health.version}`; wrapper.classList.add('ready');
  } catch (error) {
    console.error(error);
    status.textContent = 'Restart required — old server detected';
    toast('Restart the backend: Ctrl+C, then run python -m uvicorn app.main:app --port 5174 --reload');
  }
}
start();
