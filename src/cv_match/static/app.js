const state = {
  resumeId: null,
  methods: [],
  evaluationRequestId: 0,
};

const $ = (id) => document.getElementById(id);

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

async function api(path, options = {}) {
  const response = await fetch(`/api/v1${path}`, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      message = body?.error?.message || body?.detail || message;
    } catch (_) {
      /* keep default */
    }
    throw new Error(message);
  }
  if (response.status === 204) return null;
  return response.json();
}

function setMessage(id, text, kind = "") {
  const node = $(id);
  node.textContent = text || "";
  node.className = `message ${kind}`.trim();
}

async function loadHealth() {
  try {
    const [health, methods] = await Promise.all([api("/health"), api("/methods")]);
    state.methods = methods.methods;
    const badges = [
      `<span class="pill ${health.status === "ok" ? "good" : "warn"}">API ${escapeHtml(health.status)}</span>`,
      ...methods.methods.map(
        (method) =>
          `<span class="pill ${method.status === "ready" || method.status === "lazy" ? "" : "warn"}">${escapeHtml(
            method.name,
          )}: ${escapeHtml(method.status)}</span>`,
      ),
    ];
    $("health").innerHTML = badges.join("");
  } catch (error) {
    $("health").innerHTML = `<span class="pill warn">API unavailable</span>`;
  }
}

async function loadOffers() {
  try {
    const data = await api("/offers?limit=100");
    $("offer-count").textContent = `${data.total} offer${data.total === 1 ? "" : "s"}`;
    if (!data.items.length) {
      $("offers").innerHTML = `<p class="muted">No offers yet. Add one above.</p>`;
      return;
    }
    $("offers").innerHTML = data.items
      .map(
        (offer) => `
        <article class="offer">
          <h3>${escapeHtml(offer.title)}</h3>
          <p>${escapeHtml(offer.description.slice(0, 180))}${offer.description.length > 180 ? "…" : ""}</p>
          <div class="skills">${(offer.must_have_skills || [])
            .map((skill) => `<span class="skill shared">${escapeHtml(skill)}</span>`)
            .join("")}</div>
          <div class="meta">${[offer.company, offer.location, offer.seniority]
            .filter(Boolean)
            .map(escapeHtml)
            .join(" · ")}</div>
        </article>`,
      )
      .join("");
  } catch (error) {
    $("offers").innerHTML = `<p class="message error">${escapeHtml(error.message)}</p>`;
  }
}

async function saveResume() {
  const text = $("resume-text").value.trim();
  if (!text) {
    setMessage("resume-message", "Paste a CV first.", "error");
    return;
  }
  setMessage("resume-message", "Saving CV…");
  try {
    const resume = await api("/resumes/text", {
      method: "POST",
      body: JSON.stringify({
        candidate_name: $("candidate-name").value.trim() || null,
        text,
      }),
    });
    state.resumeId = resume.id;
    $("resume-state").textContent = `CV ready · ${resume.skills.length} skills`;
    $("resume-state").className = "pill good";
    $("rank").disabled = false;
    setMessage(
      "resume-message",
      `Saved as ${resume.id}. Detected: ${resume.skills.join(", ") || "no known skills"}.`,
      "ok",
    );
  } catch (error) {
    setMessage("resume-message", error.message, "error");
  }
}

async function uploadResume() {
  const file = $("resume-file").files[0];
  if (!file) return;
  setMessage("resume-message", "Uploading and parsing…");
  const form = new FormData();
  form.append("file", file);
  const name = $("candidate-name").value.trim();
  const query = name ? `?candidate_name=${encodeURIComponent(name)}` : "";
  try {
    const response = await fetch(`/api/v1/resumes${query}`, {
      method: "POST",
      body: form,
    });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error(body?.error?.message || `Upload failed (${response.status})`);
    }
    const resume = await response.json();
    state.resumeId = resume.id;
    $("resume-text").value = resume.text;
    $("resume-state").textContent = `CV ready · ${resume.skills.length} skills`;
    $("resume-state").className = "pill good";
    $("rank").disabled = false;
    setMessage("resume-message", `Parsed ${resume.filename}. Detected: ${resume.skills.join(", ")}.`, "ok");
  } catch (error) {
    setMessage("resume-message", error.message, "error");
  }
}

function renderResults(data) {
  if (!data.results.length) {
    $("results").className = "results empty";
    $("results").textContent = "No results.";
    return;
  }
  $("results").className = "results";
  $("results").innerHTML = data.results
    .map((result) => {
      const components = Object.entries(result.components || {})
        .filter(([, value]) => value !== null && value !== undefined)
        .map(([key, value]) => `<span class="component">${escapeHtml(key)} ${Number(value).toFixed(2)}</span>`)
        .join("");
      const shared = (result.shared_skills || [])
        .map((skill) => `<span class="skill shared">✓ ${escapeHtml(skill)}</span>`)
        .join("");
      const missing = (result.missing_skills || [])
        .map((skill) => `<span class="skill missing">✗ ${escapeHtml(skill)}</span>`)
        .join("");
      const evidence = (result.explanation?.evidence || [])
        .map(
          (item) =>
            `<li><strong>${escapeHtml(item.source)}:</strong> ${escapeHtml(item.text)}</li>`,
        )
        .join("");
      return `
        <article class="result">
          <div class="result-head">
            <div>
              <h3>#${result.rank} ${escapeHtml(result.offer_title)}</h3>
              <div class="muted">${escapeHtml(result.offer_id)}</div>
            </div>
            <div class="score">${(result.score * 100).toFixed(0)}%</div>
          </div>
          <div class="components">${components}</div>
          <div class="skills">${shared}${missing}</div>
          ${
            result.explanation
              ? `<div class="explanation">${escapeHtml(result.explanation.summary)}
                   ${evidence ? `<ul class="evidence">${evidence}</ul>` : ""}
                 </div>`
              : ""
          }
        </article>`;
    })
    .join("");
}

async function rankOffers() {
  if (!state.resumeId) {
    setMessage("resume-message", "Load a CV first.", "error");
    return;
  }
  $("rank").disabled = true;
  $("results").className = "results empty";
  $("results").textContent = "Scoring offers…";
  try {
    const data = await api("/match/rank", {
      method: "POST",
      body: JSON.stringify({
        resume_id: state.resumeId,
        method: $("method").value,
        top_k: 10,
        include_explanation: true,
      }),
    });
    renderResults(data);
  } catch (error) {
    $("results").innerHTML = `<p class="message error">${escapeHtml(error.message)}</p>`;
  } finally {
    $("rank").disabled = false;
  }
}

async function addOffer(event) {
  event.preventDefault();
  setMessage("offer-message", "Adding…");
  const skills = $("offer-must")
    .value.split(",")
    .map((item) => item.trim())
    .filter(Boolean);
  try {
    await api("/offers", {
      method: "POST",
      body: JSON.stringify({
        title: $("offer-title").value.trim(),
        description: $("offer-description").value.trim(),
        company: $("offer-company").value.trim() || null,
        location: $("offer-location").value.trim() || null,
        seniority: $("offer-seniority").value || null,
        must_have_skills: skills,
      }),
    });
    setMessage("offer-message", "Offer added.", "ok");
    event.target.reset();
    loadOffers();
  } catch (error) {
    setMessage("offer-message", error.message, "error");
  }
}

function renderEvaluation(run) {
  if (run.status !== "completed") {
    $("evaluation").className = "results empty";
    $("evaluation").textContent = `Evaluation ${run.status}…`;
    return;
  }
  const metrics = run.metrics?.methods || {};
  const datasetLabel =
    run.metrics?.dataset_display_name || run.dataset;
  const datasetLine =
    datasetLabel && datasetLabel !== run.dataset
      ? `${datasetLabel} (${run.dataset})`
      : run.dataset;
  const rows = Object.entries(metrics)
    .map(
      ([method, values]) => `
        <tr>
          <td>${escapeHtml(method)}</td>
          <td>${values.precision_at_5 == null ? "—" : Number(values.precision_at_5).toFixed(3)}</td>
          <td>${Number(values.recall_at_k).toFixed(3)}</td>
          <td>${Number(values.mrr).toFixed(3)}</td>
          <td>${Number(values.ndcg_at_k).toFixed(3)}</td>
        </tr>`,
    )
    .join("");
  const pool = run.metrics?.candidate_pool;
  const poolLine = pool
    ? ` · pool: ${escapeHtml(pool.strategy)} (mean ${Number(pool.mean_pool_size).toFixed(1)} offers/CV, ${escapeHtml(pool.label_status_totals?.rule_positive ?? 0)} rule-positive / ${escapeHtml(pool.label_status_totals?.rule_negative ?? 0)} rule-negative)`
    : "";
  const random = run.metrics?.baselines?.random;
  const baselineLine = random
    ? `<p class="muted">Random baseline: Recall@${run.k} ${Number(random.recall_at_k).toFixed(3)} · MRR ${Number(random.mrr).toFixed(3)} · NDCG@${run.k} ${Number(random.ndcg_at_k).toFixed(3)}</p>`
    : "";
  $("evaluation").className = "results";
  $("evaluation").innerHTML = `
    <table>
      <thead><tr><th>Method</th><th>Precision@5</th><th>Recall@${run.k}</th><th>MRR</th><th>NDCG@${run.k}</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>
    <p class="muted">Dataset: ${escapeHtml(datasetLine)} · ${run.sample_size} queries · ${run.metrics?.offers ?? "—"} source offers${poolLine}</p>
    ${baselineLine}`;
}

function resetEvaluationForDataset() {
  state.evaluationRequestId += 1;
  const select = $("eval-dataset");
  const label = select.options[select.selectedIndex]?.textContent || select.value;
  $("evaluation").className = "results empty";
  $("evaluation").textContent = `Dataset selected: ${label}. Run evaluation to refresh results.`;
}

async function runEvaluation() {
  const requestId = ++state.evaluationRequestId;
  const dataset = $("eval-dataset").value;
  $("evaluate").disabled = true;
  $("evaluation").className = "results empty";
  $("evaluation").textContent = "Starting evaluation…";
  try {
    let run = await api("/evaluation/runs", {
      method: "POST",
      body: JSON.stringify({
        dataset,
        methods: ["tfidf", "embedding", "hybrid"],
        k: 10,
        sample_size: 200,
        pool_strategy: $("eval-strategy").value,
        max_offers_per_resume: 100,
      }),
    });
    if (requestId !== state.evaluationRequestId || $("eval-dataset").value !== dataset) {
      return;
    }
    renderEvaluation(run);
    for (let attempt = 0; attempt < 300; attempt += 1) {
      if (run.status === "completed" || run.status === "failed") break;
      await new Promise((resolve) => setTimeout(resolve, 1000));
      run = await api(`/evaluation/runs/${run.id}`);
      if (requestId !== state.evaluationRequestId || $("eval-dataset").value !== dataset) {
        return;
      }
      renderEvaluation(run);
    }
    if (run.status === "failed") {
      $("evaluation").innerHTML = `<p class="message error">${escapeHtml(run.error || "Evaluation failed")}</p>`;
    }
  } catch (error) {
    if (requestId !== state.evaluationRequestId || $("eval-dataset").value !== dataset) {
      return;
    }
    $("evaluation").innerHTML = `<p class="message error">${escapeHtml(error.message)}</p>`;
  } finally {
    if (requestId === state.evaluationRequestId) {
      $("evaluate").disabled = false;
    }
  }
}

$("save-resume").addEventListener("click", saveResume);
$("resume-file").addEventListener("change", uploadResume);
$("rank").addEventListener("click", rankOffers);
$("offer-form").addEventListener("submit", addOffer);
$("evaluate").addEventListener("click", runEvaluation);
$("eval-dataset").addEventListener("change", resetEvaluationForDataset);
$("eval-strategy").addEventListener("change", resetEvaluationForDataset);

loadHealth();
loadOffers();
