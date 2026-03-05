/* ────────────────────────────────────────────────────────────────────────────
   DataSentinel — Dashboard Application Logic
   ────────────────────────────────────────────────────────────────────────── */

const API = '';  // Same origin
let currentTenantId = null;
let currentTab = 'overview';
let refreshInterval = null;

// ── Initialization ───────────────────────────────────────────────────────────

document.addEventListener('DOMContentLoaded', () => {
    loadStats();
    loadTenants();
    startAutoRefresh();
});

function startAutoRefresh() {
    if (refreshInterval) clearInterval(refreshInterval);
    refreshInterval = setInterval(() => {
        loadStats();
        if (currentTab === 'incidents' && currentTenantId) loadIncidents();
    }, 15000); // Refresh every 15s
}

// ── Tab Navigation ───────────────────────────────────────────────────────────

function switchTab(tab) {
    currentTab = tab;

    // Update nav items
    document.querySelectorAll('.nav-item').forEach(item => {
        item.classList.toggle('active', item.dataset.tab === tab);
    });

    // Update tab content
    document.querySelectorAll('.tab-content').forEach(content => {
        content.classList.toggle('active', content.id === `tab-${tab}`);
    });

    // Update header
    const titles = {
        overview: ['Overview', 'Real-time data quality monitoring'],
        incidents: ['Incidents', 'Track and investigate data quality issues'],
        profiles: ['Data Profiles', 'Column-level quality metrics'],
        agent: ['Agent Activity', 'AI investigation runs and results'],
        tenants: ['Tenants', 'Manage data warehouse tenants'],
    };
    const [title, subtitle] = titles[tab] || ['', ''];
    document.getElementById('page-title').textContent = title;
    document.getElementById('page-subtitle').textContent = subtitle;

    // Load tab data
    if (tab === 'incidents' && currentTenantId) loadIncidents();
    if (tab === 'profiles' && currentTenantId) loadProfiles();
    if (tab === 'agent' && currentTenantId) loadAgentRuns();
    if (tab === 'tenants') loadTenantsManagement();
}

// ── Tenant Selection ─────────────────────────────────────────────────────────

function onTenantChange() {
    const select = document.getElementById('tenant-select');
    currentTenantId = select.value || null;

    if (currentTab === 'incidents') loadIncidents();
    if (currentTab === 'profiles') loadProfiles();
    if (currentTab === 'agent') loadAgentRuns();
}

// ── API Helpers ──────────────────────────────────────────────────────────────

async function apiFetch(path, options = {}) {
    const headers = options.headers || {};
    if (currentTenantId) {
        headers['X-Tenant-Id'] = currentTenantId;
    }

    try {
        const response = await fetch(`${API}${path}`, {
            ...options,
            headers: {
                'Content-Type': 'application/json',
                ...headers,
            },
        });

        if (!response.ok) {
            const err = await response.json().catch(() => ({}));
            throw new Error(err.detail || `HTTP ${response.status}`);
        }

        return await response.json();
    } catch (error) {
        console.error(`API Error [${path}]:`, error);
        throw error;
    }
}

// ── Dashboard Stats ──────────────────────────────────────────────────────────

async function loadStats() {
    try {
        const stats = await apiFetch('/api/stats');
        animateValue('stat-tenants', stats.total_tenants);
        animateValue('stat-open-incidents', stats.open_incidents);
        animateValue('stat-critical', stats.critical_incidents);
        animateValue('stat-profiles', stats.total_profiles);
        animateValue('stat-scans', stats.recent_scans);
        animateValue('stat-investigations', stats.active_investigations);

        // Update incident badge
        const badge = document.getElementById('incident-badge');
        badge.textContent = stats.open_incidents;
        badge.style.display = stats.open_incidents > 0 ? 'inline' : 'none';
    } catch (e) {
        console.warn('Failed to load stats:', e);
    }
}

function animateValue(elementId, target) {
    const el = document.getElementById(elementId);
    const current = parseInt(el.textContent) || 0;
    if (current === target) return;

    const duration = 500;
    const start = performance.now();

    function update(now) {
        const progress = Math.min((now - start) / duration, 1);
        const eased = 1 - Math.pow(1 - progress, 3); // ease-out cubic
        const value = Math.round(current + (target - current) * eased);
        el.textContent = value.toLocaleString();
        if (progress < 1) requestAnimationFrame(update);
    }

    requestAnimationFrame(update);
}

// ── Tenants ──────────────────────────────────────────────────────────────────

async function loadTenants() {
    try {
        const tenants = await apiFetch('/api/tenants');
        const select = document.getElementById('tenant-select');

        // Preserve current selection
        const currentValue = select.value;
        select.innerHTML = '<option value="">All Tenants</option>';

        tenants.forEach(t => {
            const opt = document.createElement('option');
            opt.value = t.id;
            opt.textContent = t.name;
            select.appendChild(opt);
        });

        if (currentValue) select.value = currentValue;

        // Load recent incidents for overview
        if (tenants.length > 0 && !currentTenantId) {
            loadRecentIncidentsOverview(tenants);
        }
    } catch (e) {
        console.warn('Failed to load tenants:', e);
    }
}

async function loadTenantsManagement() {
    try {
        const tenants = await apiFetch('/api/tenants');
        const container = document.getElementById('tenants-container');

        if (tenants.length === 0) {
            container.innerHTML = '<div class="empty-state">No tenants configured. Click "Add Tenant" to create one.</div>';
            return;
        }

        container.innerHTML = `<div class="tenants-grid">${tenants.map(t => `
            <div class="tenant-card" onclick="selectTenant(${t.id})">
                <div class="tenant-name">${escapeHtml(t.name)}</div>
                <div style="font-size:0.78rem;color:var(--text-muted);font-family:var(--font-mono)">${escapeHtml(t.warehouse_dsn)}</div>
                <div class="tenant-stats">
                    <div class="tenant-stat">
                        <span class="tenant-stat-val">${t.incident_count}</span>
                        <span class="tenant-stat-label">Incidents</span>
                    </div>
                    <div class="tenant-stat">
                        <span class="tenant-stat-val">${t.profile_count}</span>
                        <span class="tenant-stat-label">Profiles</span>
                    </div>
                </div>
            </div>
        `).join('')}</div>`;
    } catch (e) {
        document.getElementById('tenants-container').innerHTML = '<div class="empty-state">Failed to load tenants.</div>';
    }
}

function selectTenant(id) {
    document.getElementById('tenant-select').value = id;
    currentTenantId = id;
    switchTab('incidents');
}

function showCreateTenant() {
    document.getElementById('create-tenant-modal').classList.add('active');
}

function closeCreateTenant() {
    document.getElementById('create-tenant-modal').classList.remove('active');
}

async function createTenant(e) {
    e.preventDefault();
    const name = document.getElementById('tenant-name').value.trim();
    const dsn = document.getElementById('tenant-dsn').value.trim() || 'auto';

    try {
        await apiFetch('/api/tenants', {
            method: 'POST',
            body: JSON.stringify({ name, warehouse_dsn: dsn, config: {} }),
        });
        showToast(`Tenant "${name}" created successfully!`, 'success');
        closeCreateTenant();
        loadTenants();
        loadTenantsManagement();
        loadStats();
    } catch (e) {
        showToast(`Error: ${e.message}`, 'error');
    }
}

// ── Incidents ────────────────────────────────────────────────────────────────

async function loadIncidents() {
    if (!currentTenantId) {
        document.getElementById('incidents-container').innerHTML =
            '<div class="empty-state">Select a tenant to view incidents.</div>';
        return;
    }

    const severity = document.getElementById('severity-filter')?.value || '';
    const status = document.getElementById('status-filter')?.value || '';

    let path = '/api/incidents?limit=50';
    if (severity) path += `&severity=${severity}`;
    if (status) path += `&status=${status}`;

    try {
        const incidents = await apiFetch(path);
        const container = document.getElementById('incidents-container');

        if (incidents.length === 0) {
            container.innerHTML = '<div class="empty-state">No incidents found. Run a scan to detect issues.</div>';
            return;
        }

        container.innerHTML = incidents.map(inc => `
            <div class="incident-item" onclick="viewIncident(${inc.id})">
                <span class="severity-dot ${inc.severity}"></span>
                <div class="incident-info">
                    <div class="incident-title">${escapeHtml(inc.title)}</div>
                    <div class="incident-meta">${formatTimestamp(inc.created_at)}</div>
                </div>
                <span class="severity-badge ${inc.severity}">${inc.severity}</span>
                <span class="status-badge ${inc.status}">${inc.status}</span>
            </div>
        `).join('');
    } catch (e) {
        document.getElementById('incidents-container').innerHTML =
            `<div class="empty-state">Error loading incidents: ${e.message}</div>`;
    }
}

async function loadRecentIncidentsOverview(tenants) {
    const container = document.getElementById('recent-incidents-list');
    const activityContainer = document.getElementById('activity-log');
    let allIncidents = [];

    for (const tenant of tenants) {
        try {
            const incidents = await apiFetch('/api/incidents?limit=5', {
                headers: { 'X-Tenant-Id': tenant.id }
            });
            incidents.forEach(i => {
                i.tenant_name = tenant.name;
            });
            allIncidents.push(...incidents);
        } catch (e) { /* skip */ }
    }

    // Sort by time, take latest 10
    allIncidents.sort((a, b) => new Date(b.created_at) - new Date(a.created_at));
    allIncidents = allIncidents.slice(0, 10);

    if (allIncidents.length === 0) {
        container.innerHTML = '<div class="empty-state">No incidents yet. Run a scan to detect issues.</div>';
    } else {
        container.innerHTML = allIncidents.map(inc => `
            <div class="incident-item" onclick="selectTenantAndView(${inc.tenant_id}, ${inc.id})">
                <span class="severity-dot ${inc.severity}"></span>
                <div class="incident-info">
                    <div class="incident-title">${escapeHtml(inc.title)}</div>
                    <div class="incident-meta">${escapeHtml(inc.tenant_name)} · ${formatTimestamp(inc.created_at)}</div>
                </div>
                <span class="severity-badge ${inc.severity}">${inc.severity}</span>
            </div>
        `).join('');
    }

    // Activity feed
    const activities = allIncidents.map(inc => {
        return `
            <div class="activity-item">
                <div class="activity-icon"></div>
                <div>
                    <div class="activity-text">${escapeHtml(inc.title)}</div>
                    <div class="activity-time">${escapeHtml(inc.tenant_name)} · ${formatTimestamp(inc.created_at)}</div>
                </div>
            </div>
        `;
    });
    activityContainer.innerHTML = activities.join('') || '<div class="empty-state">No activity yet.</div>';
}

function selectTenantAndView(tenantId, incidentId) {
    currentTenantId = tenantId;
    document.getElementById('tenant-select').value = tenantId;
    switchTab('incidents');
    setTimeout(() => viewIncident(incidentId), 300);
}

async function viewIncident(incidentId) {
    try {
        const incident = await apiFetch(`/api/incidents/${incidentId}`);
        const content = document.getElementById('incident-detail-content');

        // Render markdown report
        const reportHtml = incident.report_md ? simpleMarkdown(incident.report_md) : '';

        content.innerHTML = `
            <div class="markdown-content">
                ${reportHtml || `<h2>${escapeHtml(incident.title)}</h2><p>${escapeHtml(incident.description_md)}</p>`}
            </div>
            <div style="display:flex;gap:0.75rem;margin-top:1.5rem;flex-wrap:wrap">
                <button class="btn btn-primary" onclick="investigateIncident(${incident.id})">
                    Investigate
                </button>
                <button class="btn btn-secondary" onclick="acknowledgeIncident(${incident.id})">
                    Acknowledge
                </button>
                <button class="btn btn-secondary" onclick="resolveIncident(${incident.id})">
                    Resolve
                </button>
            </div>
            ${incident.agent_steps && incident.agent_steps.length > 0 ? `
                <hr style="margin:1.5rem 0;border:none;border-top:1px solid var(--border)">
                <h3 style="margin-bottom:1rem">Agent Investigation Steps</h3>
                ${renderAgentSteps(incident.agent_steps)}
            ` : ''}
        `;

        document.getElementById('incident-modal').classList.add('active');
    } catch (e) {
        showToast(`Error: ${e.message}`, 'error');
    }
}

function closeModal() {
    document.getElementById('incident-modal').classList.remove('active');
}

async function investigateIncident(incidentId) {
    showToast('Starting AI investigation...', 'info');
    try {
        const result = await apiFetch('/api/agent/investigate', {
            method: 'POST',
            body: JSON.stringify({ incident_id: incidentId }),
        });
        showToast(`Investigation complete! ${result.steps_count} steps executed.`, 'success');
        closeModal();
        loadIncidents();
        loadStats();
        // Reopen with updated data
        setTimeout(() => viewIncident(incidentId), 500);
    } catch (e) {
        showToast(`Investigation error: ${e.message}`, 'error');
    }
}

async function acknowledgeIncident(id) {
    try {
        await apiFetch(`/api/incidents/${id}/acknowledge`, { method: 'POST' });
        showToast('Incident acknowledged', 'success');
        closeModal();
        loadIncidents();
        loadStats();
    } catch (e) {
        showToast(`Error: ${e.message}`, 'error');
    }
}

async function resolveIncident(id) {
    try {
        await apiFetch(`/api/incidents/${id}/resolve`, { method: 'POST' });
        showToast('Incident resolved', 'success');
        closeModal();
        loadIncidents();
        loadStats();
    } catch (e) {
        showToast(`Error: ${e.message}`, 'error');
    }
}

// ── Profiles ─────────────────────────────────────────────────────────────────

async function loadProfiles() {
    if (!currentTenantId) {
        document.getElementById('profiles-container').innerHTML =
            '<div class="empty-state">Select a tenant to view profiles.</div>';
        return;
    }

    try {
        const profiles = await apiFetch('/api/profiles');
        const container = document.getElementById('profiles-container');

        if (profiles.length === 0) {
            container.innerHTML = '<div class="empty-state">No profiles yet. Run a scan first.</div>';
            return;
        }

        // Group by table
        const grouped = {};
        profiles.forEach(p => {
            const key = p.table_name;
            if (!grouped[key]) grouped[key] = [];
            grouped[key].push(p);
        });

        let html = '';
        for (const [table, tableProfiles] of Object.entries(grouped)) {
            html += `
                <h3 class="table-section-header">${escapeHtml(table)}</h3>
                <table class="profiles-table">
                    <thead>
                        <tr>
                            <th>Column</th>
                            <th>Metric</th>
                            <th>Value</th>
                            <th>Scanned At</th>
                        </tr>
                    </thead>
                    <tbody>
                        ${tableProfiles.map(p => `
                            <tr>
                                <td><code>${escapeHtml(p.column_name)}</code></td>
                                <td>${escapeHtml(p.metric_name)}</td>
                                <td class="metric-value">${p.metric_value !== null ? formatMetric(p.metric_name, p.metric_value) : '—'}</td>
                                <td style="color:var(--text-muted)">${formatTimestamp(p.scanned_at)}</td>
                            </tr>
                        `).join('')}
                    </tbody>
                </table>
            `;
        }

        container.innerHTML = html;
    } catch (e) {
        document.getElementById('profiles-container').innerHTML =
            `<div class="empty-state">Error loading profiles: ${e.message}</div>`;
    }
}

function formatMetric(name, value) {
    if (name === 'null_rate') return `${value.toFixed(2)}%`;
    if (name === 'freshness_seconds') return `${Math.round(value).toLocaleString()}s`;
    if (name === 'row_count' || name === 'distinct_count') return Math.round(value).toLocaleString();
    if (typeof value === 'number') return value.toFixed(2);
    return String(value);
}

// ── Agent Runs ───────────────────────────────────────────────────────────────

async function loadAgentRuns() {
    if (!currentTenantId) {
        document.getElementById('agent-runs-container').innerHTML =
            '<div class="empty-state">Select a tenant to view agent activity.</div>';
        return;
    }

    // We'll load incidents that have agent steps
    try {
        const incidents = await apiFetch('/api/incidents?limit=20');
        const container = document.getElementById('agent-runs-container');

        let hasRuns = false;
        let html = '';

        for (const inc of incidents) {
            try {
                const detail = await apiFetch(`/api/incidents/${inc.id}`);
                if (detail.agent_steps && detail.agent_steps.length > 0) {
                    hasRuns = true;
                    html += `
                        <div style="margin-bottom:1.5rem">
                            <div style="display:flex;align-items:center;gap:0.75rem;margin-bottom:0.75rem">
                                <span class="severity-dot ${inc.severity}"></span>
                                <strong>${escapeHtml(inc.title)}</strong>
                                <span class="status-badge ${inc.status}">${inc.status}</span>
                            </div>
                            ${renderAgentSteps(detail.agent_steps)}
                        </div>
                    `;
                }
            } catch (e) { /* skip */ }
        }

        container.innerHTML = hasRuns ? html :
            '<div class="empty-state">No investigations yet. Trigger one from the Incidents tab.</div>';
    } catch (e) {
        document.getElementById('agent-runs-container').innerHTML =
            `<div class="empty-state">Error: ${e.message}</div>`;
    }
}

function renderAgentSteps(steps) {
    return steps.map(step => `
        <div class="agent-step">
            <span class="step-phase ${step.phase || 'plan'}">${step.phase || 'step'}</span>
            <div class="step-content">
                <div class="step-reasoning">${escapeHtml(step.reasoning || '')}</div>
                ${step.tool_name ? `<div class="step-tool">${escapeHtml(step.tool_name)}(${escapeHtml(step.tool_input || '')})</div>` : ''}
                ${step.tool_output ? `<div class="step-output">${escapeHtml(truncate(step.tool_output, 500))}</div>` : ''}
            </div>
        </div>
    `).join('');
}

// ── Scan Trigger ─────────────────────────────────────────────────────────────

async function triggerScan() {
    showToast('Starting data quality scan...', 'info');
    try {
        await apiFetch('/api/scan', { method: 'POST' });
        showToast('Scan triggered! Results will appear shortly.', 'success');
        setTimeout(() => {
            loadStats();
            loadIncidents();
        }, 3000);
    } catch (e) {
        showToast(`Scan error: ${e.message}`, 'error');
    }
}

// ── Utility Functions ────────────────────────────────────────────────────────

function escapeHtml(str) {
    if (!str) return '';
    const div = document.createElement('div');
    div.textContent = String(str);
    return div.innerHTML;
}

function formatTimestamp(ts) {
    if (!ts) return '';
    try {
        const date = new Date(ts);
        const now = new Date();
        const diffMs = now - date;
        const diffMin = Math.floor(diffMs / 60000);
        const diffHrs = Math.floor(diffMs / 3600000);
        const diffDays = Math.floor(diffMs / 86400000);

        if (diffMin < 1) return 'just now';
        if (diffMin < 60) return `${diffMin}m ago`;
        if (diffHrs < 24) return `${diffHrs}h ago`;
        if (diffDays < 7) return `${diffDays}d ago`;
        return date.toLocaleDateString();
    } catch {
        return String(ts);
    }
}

function truncate(str, maxLen) {
    if (!str || str.length <= maxLen) return str || '';
    return str.substring(0, maxLen) + '...';
}

function showToast(message, type = 'info') {
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.textContent = message;
    document.body.appendChild(toast);
    setTimeout(() => toast.remove(), 3500);
}

function simpleMarkdown(text) {
    if (!text) return '';
    let html = escapeHtml(text);

    // Headers
    html = html.replace(/^### (.+)$/gm, '<h3>$1</h3>');
    html = html.replace(/^## (.+)$/gm, '<h2>$1</h2>');
    html = html.replace(/^# (.+)$/gm, '<h1>$1</h1>');

    // Bold and italic
    html = html.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
    html = html.replace(/\*(.+?)\*/g, '<em>$1</em>');

    // Code blocks
    html = html.replace(/```(\w+)?\n([\s\S]*?)```/g, '<pre><code>$2</code></pre>');
    html = html.replace(/`([^`]+)`/g, '<code>$1</code>');

    // Horizontal rules
    html = html.replace(/^---$/gm, '<hr>');

    // Blockquotes
    html = html.replace(/^&gt; (.+)$/gm, '<blockquote style="border-left:3px solid var(--accent-indigo);padding-left:1rem;color:var(--text-secondary);margin:0.5rem 0">$1</blockquote>');

    // Unordered lists
    html = html.replace(/^- (.+)$/gm, '<li>$1</li>');
    html = html.replace(/(<li>.*<\/li>)/gs, '<ul>$1</ul>');

    // Numbered lists
    html = html.replace(/^\d+\. (.+)$/gm, '<li>$1</li>');

    // Line breaks → paragraphs
    html = html.replace(/\n\n/g, '</p><p>');
    html = html.replace(/\n/g, '<br>');

    // Wrap in paragraphs
    if (!html.startsWith('<')) html = `<p>${html}</p>`;

    return html;
}

// Close modal on escape
document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
        closeModal();
        closeCreateTenant();
    }
});

// Close modal on backdrop click
document.querySelectorAll('.modal-overlay').forEach(modal => {
    modal.addEventListener('click', (e) => {
        if (e.target === modal) {
            modal.classList.remove('active');
        }
    });
});
