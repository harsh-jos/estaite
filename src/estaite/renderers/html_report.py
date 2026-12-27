"""Self-contained Jinja2 static HTML portfolio comparison dashboard (estaite report)."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

from jinja2 import Environment, select_autoescape

_REPORT_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>estaite — Portfolio Spatial Comparison Report</title>
  <style>
    :root {
      --bg: #f6f7f9;
      --surface: #ffffff;
      --surface-2: #f1f5f9;
      --ink: #0f172a;
      --muted: #475569;
      --border: #dbe2ea;
      --accent: #0f766e;
      --accent-soft: #ccfbf1;
      --pass-bg: #dcfce7; --pass-ink: #166534;
      --warn-bg: #fef3c7; --warn-ink: #92400e;
      --fail-bg: #fee2e2; --fail-ink: #991b1b;
      --radius: 12px;
      --font-sans: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", Roboto, sans-serif;
      --font-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: var(--font-sans);
      color: var(--ink);
      background: var(--bg);
      line-height: 1.5;
    }
    .sr-only {
      position: absolute;
      width: 1px; height: 1px;
      clip-path: inset(50%);
      overflow: hidden;
      white-space: nowrap;
    }
    header.hero {
      background: linear-gradient(135deg, #0f172a 0%, #134e4a 100%);
      color: #fff;
      padding: 1.75rem 2rem;
      border-bottom: 1px solid #0f172a;
    }
    .hero-inner {
      max-width: 1380px;
      margin: 0 auto;
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 1rem;
    }
    .hero h1 { margin: 0; font-size: 1.5rem; letter-spacing: -0.02em; }
    .hero p { margin: 0.25rem 0 0; color: #cbd5e1; font-size: 0.92rem; }
    main { max-width: 1380px; margin: 0 auto; padding: 1.5rem 2rem 3rem; display: grid; gap: 1.5rem; }
    .kpi-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(185px, 1fr));
      gap: 0.9rem;
    }
    .kpi-card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 1rem 1.15rem;
    }
    .kpi-label { font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.04em; color: var(--muted); font-weight: 600; }
    .kpi-val { font-size: 1.65rem; font-weight: 700; margin-top: 0.2rem; color: var(--ink); }
    .kpi-sub { font-size: 0.8rem; color: var(--muted); margin-top: 0.15rem; }

    section.card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 1.25rem 1.4rem;
    }
    section.card h2 { margin: 0 0 0.25rem; font-size: 1.12rem; }
    .section-sub { margin: 0 0 1rem; color: var(--muted); font-size: 0.88rem; }

    .badge {
      display: inline-flex;
      align-items: center;
      padding: 0.18rem 0.55rem;
      border-radius: 999px;
      font-size: 0.74rem;
      font-weight: 700;
      letter-spacing: 0.02em;
    }
    .badge-PASS { background: var(--pass-bg); color: var(--pass-ink); }
    .badge-WARN { background: var(--warn-bg); color: var(--warn-ink); }
    .badge-FAIL { background: var(--fail-bg); color: var(--fail-ink); }

    .filters {
      display: flex;
      flex-wrap: wrap;
      gap: 0.75rem;
      align-items: end;
      margin-bottom: 1rem;
      padding: 0.85rem;
      background: var(--surface-2);
      border-radius: 10px;
    }
    .filter-field { display: flex; flex-direction: column; gap: 0.25rem; min-width: 120px; }
    .filter-field label { font-size: 0.76rem; font-weight: 600; color: var(--muted); }
    .filter-field input, .filter-field select {
      padding: 0.42rem 0.6rem;
      border: 1px solid var(--border);
      border-radius: 7px;
      background: #fff;
      font: inherit;
      font-size: 0.88rem;
    }
    .btn {
      padding: 0.46rem 0.85rem;
      border-radius: 7px;
      border: 1px solid var(--border);
      background: #fff;
      color: var(--ink);
      font-weight: 600;
      font-size: 0.85rem;
      cursor: pointer;
    }
    .btn-primary { background: var(--accent); color: #fff; border-color: var(--accent); }
    .btn:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }

    .table-wrap { overflow-x: auto; border: 1px solid var(--border); border-radius: 10px; }
    table { width: 100%; min-inline-size: 760px; border-collapse: collapse; font-size: 0.88rem; }
    caption { text-align: left; font-weight: 600; padding: 0.65rem 0.85rem; background: var(--surface-2); border-bottom: 1px solid var(--border); font-size: 0.85rem; color: var(--muted); }
    th, td { padding: 0.6rem 0.75rem; border-bottom: 1px solid var(--border); text-align: left; }
    th { background: #f8fafc; font-weight: 600; font-size: 0.8rem; color: var(--muted); white-space: nowrap; }
    th:has(> button) { padding: 0; }
    th > button {
      width: 100%;
      min-height: 36px;
      padding: 0.6rem 0.75rem;
      background: transparent;
      border: 0;
      font: inherit;
      color: inherit;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 0.35rem;
      text-align: left;
    }
    th > button:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
    th > button .sort-icon::after { content: "↕"; opacity: 0.4; font-size: 0.75rem; }
    th[aria-sort="ascending"] > button .sort-icon::after { content: "↑"; opacity: 1; color: var(--accent); }
    th[aria-sort="descending"] > button .sort-icon::after { content: "↓"; opacity: 1; color: var(--accent); }
    tbody tr:hover { background: #f8fafc; }
    .num { text-align: right; font-variant-numeric: tabular-nums; }
    .mono { font-family: var(--font-mono); font-size: 0.82rem; }

    .compare-controls { display: flex; flex-wrap: wrap; gap: 0.75rem; margin-bottom: 1rem; }
    .compare-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(340px, 1fr));
      gap: 1rem;
    }
    .compare-card {
      border: 1px solid var(--border);
      border-radius: 10px;
      overflow: hidden;
      background: #fff;
      display: flex;
      flex-direction: column;
    }
    .compare-card img {
      width: 100%;
      height: auto;
      display: block;
      background: #f8fafc;
      border-bottom: 1px solid var(--border);
      cursor: zoom-in;
    }
    .compare-meta { padding: 0.9rem 1rem; }
    .compare-meta h3 { margin: 0 0 0.4rem; font-size: 1rem; display: flex; justify-content: space-between; align-items: center; }
    .metric-pills { display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.45rem; margin-top: 0.6rem; }
    .metric-pill { background: var(--surface-2); padding: 0.45rem 0.55rem; border-radius: 8px; }
    .metric-pill span { display: block; font-size: 0.72rem; color: var(--muted); }
    .metric-pill strong { font-size: 0.92rem; }

    .qa-list { display: grid; gap: 0.7rem; }
    .qa-item {
      border: 1px solid var(--border);
      border-radius: 9px;
      padding: 0.8rem 1rem;
      background: #fff;
    }
    .qa-item summary { cursor: pointer; font-weight: 600; display: flex; justify-content: space-between; align-items: center; }
    .qa-warnings { margin: 0.6rem 0 0; padding-left: 1.2rem; font-size: 0.86rem; }
    .qa-warnings li { margin-bottom: 0.25rem; }

    dialog {
      max-width: min(94vw, 1180px);
      width: 100%;
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 1.1rem 1.25rem;
      box-shadow: 0 25px 50px -12px rgba(15, 23, 42, 0.35);
    }
    dialog:modal { overscroll-behavior: contain; }
    dialog::backdrop { background: rgba(15, 23, 42, 0.65); overflow: hidden; overscroll-behavior: contain; }
    dialog img { width: 100%; height: auto; border-radius: 8px; border: 1px solid var(--border); }
    .dialog-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.75rem; }
    .dialog-head h1 { margin: 0; font-size: 1.05rem; }
  </style>
</head>
<body>
  <header class="hero">
    <div class="hero-inner">
      <div>
        <h1>estaite — Portfolio Spatial Comparison Report</h1>
        <p>Deterministic architectural geometry benchmarks, Vastu &amp; sun-exposure screening, and QA verification</p>
      </div>
      <div class="mono">Generated offline • Zero external dependencies</div>
    </div>
  </header>

  <main>
    <div class="kpi-grid">
      <div class="kpi-card">
        <div class="kpi-label">Indexed Projects</div>
        <div class="kpi-val">{{ projects | length }}</div>
        <div class="kpi-sub">PASS: {{ qa_counts.PASS }} · WARN: {{ qa_counts.WARN }} · FAIL: {{ qa_counts.FAIL }}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Typical Floor Plates</div>
        <div class="kpi-val">{{ benchmark.portfolio_summary.typical_floorplates }}</div>
        <div class="kpi-sub">Median Efficiency: {{ benchmark.portfolio_summary.floor_efficiency_pct.median or '—' }}%</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Indexed Units</div>
        <div class="kpi-val">{{ units | length }}</div>
        <div class="kpi-sub">Median Loading: {{ benchmark.portfolio_summary.loading_pct.median or '—' }}%</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Median Core / Corridor</div>
        <div class="kpi-val">{{ benchmark.portfolio_summary.core_ratio_pct.median or '—' }}% / {{ benchmark.portfolio_summary.corridor_ratio_pct.median or '—' }}%</div>
        <div class="kpi-sub">Across typical plates</div>
      </div>
    </div>

    <section class="card">
      <h2>Side-by-Side Floor Plate Visual Comparison</h2>
      <p class="section-sub">Select any 2–3 projects to inspect annotated floor plates and core/efficiency KPIs side by side. Click any floor plan to zoom.</p>
      <div class="compare-controls">
        {% for slot in [0, 1, 2] %}
        <div class="filter-field">
          <label for="cmp-{{ slot }}">Compare Slot {{ slot + 1 }}</label>
          <select id="cmp-{{ slot }}" data-compare-slot="{{ slot }}">
            <option value="">— None —</option>
            {% for p in projects %}
            <option value="{{ p.project_id }}" {% if loop.index0 == slot %}selected{% endif %}>{{ p.name }} ({{ p.city or '—' }})</option>
            {% endfor %}
          </select>
        </div>
        {% endfor %}
      </div>
      <div id="compare-grid" class="compare-grid"></div>
    </section>

    <section class="card">
      <h2>Unit Explorer &amp; Vastu / Efficiency Filter</h2>
      <p class="section-sub">Filter portfolio units by BHK, carpet area (sq ft), loading %, entry facing, corner status, and West-sun exclusion. Click column headers to sort.</p>
      <div class="filters">
        <div class="filter-field">
          <label for="f-bhk">BHK</label>
          <select id="f-bhk">
            <option value="">Any</option>
            <option value="1">1 BHK</option>
            <option value="2">2 BHK</option>
            <option value="3">3 BHK</option>
            <option value="4">4 BHK</option>
          </select>
        </div>
        <div class="filter-field">
          <label for="f-min-sqft">Min Carpet (sq ft)</label>
          <input id="f-min-sqft" type="number" placeholder="e.g. 800">
        </div>
        <div class="filter-field">
          <label for="f-max-sqft">Max Carpet (sq ft)</label>
          <input id="f-max-sqft" type="number" placeholder="e.g. 2500">
        </div>
        <div class="filter-field">
          <label for="f-max-load">Max Loading %</label>
          <input id="f-max-load" type="number" step="0.5" placeholder="e.g. 45">
        </div>
        <div class="filter-field">
          <label for="f-entry">Entry Facing</label>
          <select id="f-entry">
            <option value="">Any</option>
            <option value="N">N</option><option value="NE">NE</option><option value="E">E</option>
            <option value="SE">SE</option><option value="S">S</option><option value="SW">SW</option>
            <option value="W">W</option><option value="NW">NW</option>
          </select>
        </div>
        <div class="filter-field">
          <label for="f-kitchen">Kitchen Vastu</label>
          <select id="f-kitchen">
            <option value="">Any</option>
            <option value="SE">SE (Agni)</option><option value="NW">NW</option>
            <option value="E">E</option><option value="S">S</option>
          </select>
        </div>
        <label style="display:flex;align-items:center;gap:0.35rem;font-size:0.84rem;padding-bottom:0.45rem;">
          <input id="f-corner" type="checkbox"> Corner only
        </label>
        <label style="display:flex;align-items:center;gap:0.35rem;font-size:0.84rem;padding-bottom:0.45rem;">
          <input id="f-nowest" type="checkbox"> Exclude West beds
        </label>
        <button id="f-reset" type="button" class="btn">Reset</button>
      </div>

      <div id="table-status" class="sr-only" role="status"></div>
      <div class="table-wrap" role="region" tabindex="0" aria-labelledby="units-caption">
        <table id="units-table">
          <caption id="units-caption">Portfolio Units (<span id="visible-count">{{ units | length }}</span> shown)</caption>
          <thead>
            <tr>
              <th scope="col" data-type="text"><button type="button" commandfor="units-table" command="--sort" aria-description="Sortable"><span>Project</span><span class="sort-icon" aria-hidden="true"></span></button></th>
              <th scope="col" data-type="text"><button type="button" commandfor="units-table" command="--sort" aria-description="Sortable"><span>Unit</span><span class="sort-icon" aria-hidden="true"></span></button></th>
              <th scope="col" data-type="number"><button type="button" commandfor="units-table" command="--sort" aria-description="Sortable"><span>BHK</span><span class="sort-icon" aria-hidden="true"></span></button></th>
              <th scope="col" data-type="number"><button type="button" commandfor="units-table" command="--sort" aria-description="Sortable"><span>Carpet (sq ft)</span><span class="sort-icon" aria-hidden="true"></span></button></th>
              <th scope="col" data-type="number"><button type="button" commandfor="units-table" command="--sort" aria-description="Sortable"><span>Loading %</span><span class="sort-icon" aria-hidden="true"></span></button></th>
              <th scope="col" data-type="number"><button type="button" commandfor="units-table" command="--sort" aria-description="Sortable"><span>Floor Eff %</span><span class="sort-icon" aria-hidden="true"></span></button></th>
              <th scope="col" data-type="text"><button type="button" commandfor="units-table" command="--sort" aria-description="Sortable"><span>Entry</span><span class="sort-icon" aria-hidden="true"></span></button></th>
              <th scope="col">Vastu (Kit / MBed)</th>
              <th scope="col">Corner</th>
              <th scope="col">QA</th>
            </tr>
          </thead>
          <tbody>
            {% for u in units %}
            <tr
              data-bhk="{{ u.bhk or '' }}"
              data-sqft="{{ u.unit_carpet_sqft or 0 }}"
              data-load="{{ u.loading_pct if u.loading_pct is not none else 999 }}"
              data-entry="{{ u.entry_facing or '' }}"
              data-kitchen="{{ u.vastu_highlights.get('kitchen', '') }}"
              data-corner="{{ '1' if u.is_corner_unit else '0' }}"
              data-westbeds="{{ u.west_facing_bedrooms or 0 }}"
            >
              <td><strong>{{ u.project_name }}</strong><br><span style="color:var(--muted);font-size:0.78rem">{{ u.city or '—' }} · {{ u.level_label }}</span></td>
              <td class="mono">{{ u.label }}</td>
              <td class="num" data-value="{{ u.bhk or 0 }}">{{ u.bhk or '—' }}</td>
              <td class="num" data-value="{{ u.unit_carpet_sqft or 0 }}">{{ "%.0f"|format(u.unit_carpet_sqft or 0) }}</td>
              <td class="num" data-value="{{ u.loading_pct if u.loading_pct is not none else 999 }}">{{ "%.1f%%"|format(u.loading_pct) if u.loading_pct is not none else '—' }}</td>
              <td class="num" data-value="{{ u.floor_efficiency_pct or 0 }}">{{ "%.1f%%"|format(u.floor_efficiency_pct or 0) }}</td>
              <td>{{ u.entry_facing }}</td>
              <td class="mono">{{ u.vastu_highlights.get('kitchen', '—') }} / {{ u.vastu_highlights.get('master_bedroom', '—') }}</td>
              <td>{{ 'Yes' if u.is_corner_unit else 'No' }}</td>
              <td><span class="badge badge-{{ u.qa_status }}">{{ u.qa_status }}</span></td>
            </tr>
            {% endfor %}
          </tbody>
        </table>
      </div>
    </section>

    <section class="card">
      <h2>QA Verification &amp; RERA Delta Audit</h2>
      <p class="section-sub">Inspect extraction warnings and declared RERA area deltas before underwriting.</p>
      <div class="qa-list">
        {% for item in qa_audit %}
        <details class="qa-item" {% if item.qa_status != 'PASS' %}open{% endif %}>
          <summary>
            <span>{{ item.name }} <span class="mono" style="color:var(--muted)">({{ item.project_id }})</span></span>
            <span><span class="badge badge-{{ item.qa_status }}">{{ item.qa_status }}</span> ({{ item.warning_count }} warnings)</span>
          </summary>
          {% if item.warnings %}
          <ul class="qa-warnings">
            {% for w in item.warnings %}
            <li><strong>[{{ w.severity }}] <code>{{ w.code }}</code>:</strong> {{ w.message }}</li>
            {% endfor %}
          </ul>
          {% else %}
          <p style="margin:0.5rem 0 0;font-size:0.86rem;color:var(--pass-ink)">Zero QA warnings. All polygons, labels, and RERA checks passed.</p>
          {% endif %}
        </details>
        {% endfor %}
      </div>
    </section>
  </main>

  <dialog id="lightbox" closedby="any" aria-labelledby="lightbox-title">
    <div class="dialog-head">
      <h1 id="lightbox-title">Floor Plate Inspection</h1>
      <form method="dialog"><button class="btn" autofocus>Close</button></form>
    </div>
    <img id="lightbox-img" alt="Annotated floor plate QA render">
  </dialog>

  <script>
    const PROJECT_DATA = {{ projects_json | safe }};
    const compareGrid = document.getElementById('compare-grid');
    const lightbox = document.getElementById('lightbox');
    const lightboxImg = document.getElementById('lightbox-img');
    const lightboxTitle = document.getElementById('lightbox-title');

    // Light dismiss fallback when closedby is unsupported
    if (!('closedBy' in HTMLDialogElement.prototype)) {
      const outside = (e, d) => {
        const r = d.getBoundingClientRect();
        return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
      };
      let downOut = false;
      lightbox.addEventListener('pointerdown', (e) => { downOut = outside(e, lightbox); });
      lightbox.addEventListener('pointerup', (e) => { if (downOut && outside(e, lightbox)) lightbox.close(); });
    }

    function renderComparison() {
      const selectedIds = [...document.querySelectorAll('[data-compare-slot]')]
        .map(s => s.value).filter(Boolean);
      compareGrid.innerHTML = '';
      for (const pid of selectedIds) {
        const p = PROJECT_DATA.find(x => x.project_id === pid);
        if (!p) continue;
        const card = document.createElement('article');
        card.className = 'compare-card';
        const imgHtml = p.image_data_uri
          ? `<img src="${p.image_data_uri}" alt="Floor plate QA render for ${p.name}">`
          : `<div style="padding:2rem;text-align:center;color:var(--muted)">No QA image available</div>`;
        card.innerHTML = `
          ${imgHtml}
          <div class="compare-meta">
            <h3><span>${p.name}</span><span class="badge badge-${p.qa_status}">${p.qa_status}</span></h3>
            <div style="font-size:0.82rem;color:var(--muted)">${p.city || '—'} · ${p.year || '—'} · ${Object.entries(p.unit_mix || {}).map(([k,v]) => v + '× ' + k).join(', ') || '—'}</div>
            <div class="metric-pills">
              <div class="metric-pill"><span>Efficiency</span><strong>${p.typical_efficiency_pct != null ? p.typical_efficiency_pct + '%' : '—'}</strong></div>
              <div class="metric-pill"><span>Core Ratio</span><strong>${p.typical_core_ratio_pct != null ? p.typical_core_ratio_pct + '%' : '—'}</strong></div>
              <div class="metric-pill"><span>Corridor</span><strong>${p.typical_corridor_ratio_pct != null ? p.typical_corridor_ratio_pct + '%' : '—'}</strong></div>
            </div>
          </div>`;
        const img = card.querySelector('img');
        if (img) {
          img.addEventListener('click', () => {
            lightboxTitle.textContent = `${p.name} — Annotated QA Floor Plate`;
            lightboxImg.src = p.image_data_uri;
            lightbox.showModal();
          });
        }
        compareGrid.appendChild(card);
      }
    }
    document.querySelectorAll('[data-compare-slot]').forEach(sel => sel.addEventListener('change', renderComparison));
    renderComparison();

    // Sortable Table (following Modern Web Guidance: move existing TRs, Intl.Collator, invoker commands + click fallback)
    const table = document.getElementById('units-table');
    const tbody = table.tBodies[0];
    const statusEl = document.getElementById('table-status');
    const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: 'base' });

    function sortBy(button) {
      const th = button.closest('th');
      const direction = th.getAttribute('aria-sort') === 'ascending' ? 'descending' : 'ascending';
      for (const h of table.tHead.rows[0].cells) h.removeAttribute('aria-sort');
      th.setAttribute('aria-sort', direction);
      const factor = direction === 'ascending' ? 1 : -1;
      const idx = th.cellIndex;
      const type = th.dataset.type || 'text';
      const val = (row) => row.cells[idx].dataset.value ?? row.cells[idx].textContent.trim();
      const rows = [...tbody.rows].sort((a, b) =>
        factor * (type === 'number' ? Number(val(a)) - Number(val(b)) : collator.compare(val(a), val(b)))
      );
      for (const r of rows) {
        if (typeof tbody.moveBefore === 'function') tbody.moveBefore(r, null);
        else tbody.appendChild(r);
      }
      statusEl.textContent = `Sorted by ${button.textContent.trim()}, ${direction}, ${rows.length} rows`;
    }

    table.addEventListener('command', (e) => { if (e.command === '--sort') sortBy(e.source); });
    if (!('commandForElement' in HTMLButtonElement.prototype)) {
      for (const btn of table.tHead.querySelectorAll('button[command="--sort"]')) {
        btn.addEventListener('click', () => sortBy(btn));
      }
    }

    // Filters
    const filterEls = ['f-bhk','f-min-sqft','f-max-sqft','f-max-load','f-entry','f-kitchen','f-corner','f-nowest']
      .map(id => document.getElementById(id));
    function applyFilters() {
      const bhk = document.getElementById('f-bhk').value;
      const minSqft = parseFloat(document.getElementById('f-min-sqft').value);
      const maxSqft = parseFloat(document.getElementById('f-max-sqft').value);
      const maxLoad = parseFloat(document.getElementById('f-max-load').value);
      const entry = document.getElementById('f-entry').value;
      const kitchen = document.getElementById('f-kitchen').value;
      const corner = document.getElementById('f-corner').checked;
      const noWest = document.getElementById('f-nowest').checked;
      let shown = 0;
      for (const row of tbody.rows) {
        let ok = true;
        if (bhk && row.dataset.bhk !== bhk) ok = false;
        if (!Number.isNaN(minSqft) && Number(row.dataset.sqft) < minSqft) ok = false;
        if (!Number.isNaN(maxSqft) && Number(row.dataset.sqft) > maxSqft) ok = false;
        if (!Number.isNaN(maxLoad) && Number(row.dataset.load) > maxLoad) ok = false;
        if (entry && row.dataset.entry !== entry) ok = false;
        if (kitchen && row.dataset.kitchen !== kitchen) ok = false;
        if (corner && row.dataset.corner !== '1') ok = false;
        if (noWest && Number(row.dataset.westbeds) > 0) ok = false;
        row.hidden = !ok;
        if (ok) shown++;
      }
      document.getElementById('visible-count').textContent = String(shown);
    }
    filterEls.forEach(el => el.addEventListener('input', applyFilters));
    filterEls.forEach(el => el.addEventListener('change', applyFilters));
    document.getElementById('f-reset').addEventListener('click', () => {
      filterEls.forEach(el => { if (el.type === 'checkbox') el.checked = false; else el.value = ''; });
      applyFilters();
    });
  </script>
</body>
</html>
"""


def _encode_png_data_uri(path_str: str | None) -> str | None:
    if not path_str:
        return None
    p = Path(path_str)
    if not p.is_file():
        return None
    b64 = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def generate_static_html_report(compiled_dir: Path, output_path: Path) -> Path:
    """Render a standalone, offline-ready HTML comparison dashboard from compiled portfolio data."""
    from estaite.store.queries import PortfolioQueryEngine

    engine = PortfolioQueryEngine(compiled_dir)
    projects = engine.list_projects()
    units = engine.search_units(limit=500, include_failed=True)
    benchmark = engine.benchmark_efficiency(group_by="project", include_warn=True)
    qa_audit = engine.get_qa_audit()

    qa_counts = {"PASS": 0, "WARN": 0, "FAIL": 0}
    enriched_projects: list[dict[str, Any]] = []
    for p in projects:
        qa_counts[p["qa_status"]] = qa_counts.get(p["qa_status"], 0) + 1
        enriched_projects.append({**p, "image_data_uri": _encode_png_data_uri(p.get("qa_image_path"))})

    env = Environment(autoescape=select_autoescape(["html", "xml"]))
    tmpl = env.from_string(_REPORT_TEMPLATE)
    html = tmpl.render(
        projects=enriched_projects,
        projects_json=json.dumps(enriched_projects),
        units=units,
        benchmark=benchmark,
        qa_audit=qa_audit,
        qa_counts=qa_counts,
    )

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")
    return output_path
