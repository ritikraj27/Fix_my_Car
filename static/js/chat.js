'use strict';
/* ── Fix My Car — chat.js ────────────────────────────────────────────────── */

let socket         = null;
let socketReady    = false;
let isGenerating   = false;
let currentSession = null;
let pendingMessage = null;
let reconnectTimer = null;
let initSent       = false;

const welcomeScreen        = document.getElementById('welcomeScreen');
const messagesEl           = document.getElementById('messages');
const messageInput         = document.getElementById('messageInput');
const sendBtn              = document.getElementById('sendBtn');
const newChatBtn           = document.getElementById('newChatBtn');
const hamburgerBtn         = document.getElementById('hamburgerBtn');
const sidebar              = document.getElementById('sidebar');
const sidebarOverlay       = document.getElementById('sidebarOverlay');
const closeSidebarBtn      = document.getElementById('closeSidebarBtn');
const newChatSidebarBtn    = document.getElementById('newChatSidebarBtn');
const chatHistoryList      = document.getElementById('chatHistoryList');
const vehicleModalBackdrop = document.getElementById('vehicleModalBackdrop');
const skipVehicleBtn       = document.getElementById('skipVehicleBtn');
const sendWithVehicleBtn   = document.getElementById('sendWithVehicleBtn');
const chatContainer        = document.getElementById('chatContainer');

function getVehicleInfo() {
    const info = { brand: document.getElementById('brand').value.trim(), model: document.getElementById('model').value.trim(), year: document.getElementById('year').value.trim(), fuel: document.getElementById('fuel').value, transmission: document.getElementById('transmission').value, location: document.getElementById('location').value.trim() };
    return Object.values(info).some(Boolean) ? info : null;
}
function clearVehicleForm() { ['brand','model','year','fuel','transmission','location'].forEach(id => { document.getElementById(id).value = ''; }); }
function vehicleBadgeText(info) {
    if (!info) return null;
    const p = [];
    if (info.year && info.brand) p.push(`${info.year} ${info.brand} ${info.model || ''}`.trim());
    else if (info.brand) p.push(`${info.brand} ${info.model || ''}`.trim());
    if (info.fuel) p.push(info.fuel);
    if (info.transmission) p.push(info.transmission);
    if (info.location) p.push(info.location);
    return p.length ? p.join(' · ') : null;
}

const CAR_KW = ['noise','sound','vibrat','leak','smoke','smell','light','start','brake','steer','gear','clutch','engine','battery','tyre','tire','exhaust','coolant','oil','transmission','accelerat','rpm','check engine','overheat','shudder','judder','car is','my car','vehicle','problem','issue','repair','fix','broken','not working','not starting','stall','shake','jerk','warning','dashboard','fluid','mileage','service','maintenance','horn','air condition','wiper','headlight','indicator','suspension','shock','idle','crank','gear box','alternator','fuse','spark','radiator'];
function looksLikeCar(msg) { return CAR_KW.some(k => msg.toLowerCase().includes(k)); }

function connect(sessionIdToResume) {
    if (reconnectTimer) { clearTimeout(reconnectTimer); reconnectTimer = null; }
    const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
    socket = new WebSocket(`${proto}//${location.host}/ws/chat/`);
    socketReady = false; initSent = false;
    socket.onopen = () => { socketReady = true; if (!initSent) { initSent = true; socket.send(JSON.stringify({ type: 'init_session', session_id: sessionIdToResume || null })); } };
    socket.onmessage = e => { try { handleMsg(JSON.parse(e.data)); } catch(err) { console.error(err); } };
    socket.onerror = err => console.error('WS:', err);
    socket.onclose = () => { socketReady = false; if (!window._noReconnect) reconnectTimer = setTimeout(() => connect(currentSession?.session_id), 3000); window._noReconnect = false; };
}
function ws(data) { if (socketReady && socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify(data)); }

function handleMsg(data) {
    switch (data.type) {
        case 'session_created': currentSession = { session_id: data.session_id, title: data.title }; localStorage.setItem('fmc_sid', data.session_id); markActive(); break;
        case 'session_resumed':
            currentSession = { session_id: data.session_id, title: data.title }; localStorage.setItem('fmc_sid', data.session_id);
            if (data.messages?.length) { hideWelcome(); data.messages.forEach(m => m.role === 'user' ? addUserMsg(m.content, m.vehicle_info, false) : addAssistantMsg(m.content, true)); scrollBottom(); }
            markActive(); break;
        case 'sessions_list': renderSidebar(data.sessions); break;
        case 'session_deleted': removeSidebarItem(data.session_id); if (currentSession?.session_id === data.session_id) _resetUI(); break;
        case 'session_title_updated': if (currentSession) currentSession.title = data.title; updateSidebarTitle(data.session_id, data.title); break;
        case 'assistant_start': isGenerating = true; sendBtn.disabled = true; hideWelcome(); addAssistantMsg('', false); break;
        case 'assistant_token': appendToken(data.token); break;
        case 'assistant_end': isGenerating = false; sendBtn.disabled = false; formatLast(); scrollBottom(); messageInput.focus(); break;
        case 'error': isGenerating = false; sendBtn.disabled = false; if (data.message?.includes('session') || data.message?.includes('Database')) localStorage.removeItem('fmc_sid'); showError(data.message); break;
    }
}

function trySend() {
    const msg = messageInput.value.trim();
    if (!msg || isGenerating) return;
    if (looksLikeCar(msg) && !getVehicleInfo()) { pendingMessage = msg; showVehicleModal(); return; }
    dispatch(msg, getVehicleInfo());
}
function dispatch(text, vehicleInfo) { messageInput.value = ''; messageInput.style.height = 'auto'; addUserMsg(text, vehicleInfo); ws({ type: 'user_message', message: text, vehicle_info: vehicleInfo }); }

function showVehicleModal() { vehicleModalBackdrop.classList.add('visible'); }
function hideVehicleModal() { vehicleModalBackdrop.classList.remove('visible'); }
skipVehicleBtn.addEventListener('click', () => { hideVehicleModal(); if (pendingMessage) { dispatch(pendingMessage, null); pendingMessage = null; } });
sendWithVehicleBtn.addEventListener('click', () => { hideVehicleModal(); if (pendingMessage) { dispatch(pendingMessage, getVehicleInfo()); pendingMessage = null; } });
vehicleModalBackdrop.addEventListener('click', e => { if (e.target === vehicleModalBackdrop) { hideVehicleModal(); if (pendingMessage) { dispatch(pendingMessage, null); pendingMessage = null; } } });

function openSidebar() { sidebar.classList.add('open'); sidebarOverlay.classList.add('visible'); ws({ type: 'list_sessions' }); }
function closeSidebar() { sidebar.classList.remove('open'); sidebarOverlay.classList.remove('visible'); }
hamburgerBtn.addEventListener('click', openSidebar);
closeSidebarBtn.addEventListener('click', closeSidebar);
sidebarOverlay.addEventListener('click', closeSidebar);
newChatBtn.addEventListener('click', startNewChat);
newChatSidebarBtn.addEventListener('click', () => { closeSidebar(); startNewChat(); });

function startNewChat() { _resetUI(); clearVehicleForm(); window._noReconnect = true; if (socket) socket.close(); currentSession = null; localStorage.removeItem('fmc_sid'); connect(null); }
function _resetUI() { messagesEl.innerHTML = ''; welcomeScreen.style.display = 'flex'; messageInput.value = ''; messageInput.style.height = 'auto'; }

function renderSidebar(sessions) {
    if (!sessions?.length) { chatHistoryList.innerHTML = '<div class="history-empty">No previous chats</div>'; return; }
    chatHistoryList.innerHTML = '';
    sessions.forEach(s => chatHistoryList.appendChild(makeHistoryItem(s)));
    markActive();
}
function makeHistoryItem(s) {
    const div = document.createElement('div'); div.className = 'history-item'; div.dataset.sessionId = s.session_id;
    div.innerHTML = `<div class="history-item-icon"><svg width="13" height="13" viewBox="0 0 24 24" fill="none"><path d="M19 17h2c.6 0 1-.4 1-1v-3c0-.9-.7-1.7-1.5-1.9C18.7 10.6 16 10 16 10l-1.5-3h-9L4 10c-.6.3-1 .8-1 1.5V16c0 .6.4 1 1 1h2" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/><circle cx="7" cy="17" r="2" stroke="currentColor" stroke-width="2"/><circle cx="17" cy="17" r="2" stroke="currentColor" stroke-width="2"/></svg></div><div class="history-item-text"><div class="history-item-title">${esc(s.title || 'Chat')}</div></div><button class="history-item-delete" title="Delete"><svg viewBox="0 0 24 24" fill="none"><path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg></button>`;
    div.addEventListener('click', e => { if (e.target.closest('.history-item-delete')) return; loadSession(s.session_id); closeSidebar(); });
    div.querySelector('.history-item-delete').addEventListener('click', e => { e.stopPropagation(); if (confirm(`Delete "${s.title}"?`)) ws({ type: 'delete_session', session_id: s.session_id }); });
    return div;
}
function markActive() { document.querySelectorAll('.history-item').forEach(el => el.classList.toggle('active', el.dataset.sessionId === currentSession?.session_id)); }
function removeSidebarItem(id) { document.querySelector(`[data-session-id="${id}"]`)?.remove(); if (!chatHistoryList.querySelector('.history-item')) chatHistoryList.innerHTML = '<div class="history-empty">No previous chats</div>'; }
function updateSidebarTitle(id, title) { const el = chatHistoryList.querySelector(`[data-session-id="${id}"] .history-item-title`); if (el) el.textContent = title; }
function loadSession(sessionId) { _resetUI(); clearVehicleForm(); window._noReconnect = true; if (socket) socket.close(); localStorage.setItem('fmc_sid', sessionId); currentSession = null; connect(sessionId); }

function hideWelcome() { welcomeScreen.style.display = 'none'; }
function addUserMsg(content, vehicleInfo = null, scroll = true) {
    hideWelcome();
    const badge = vehicleInfo ? vehicleBadgeText(vehicleInfo) : null;
    const d = document.createElement('div'); d.className = 'message user';
    d.innerHTML = `<div class="msg-bubble user-bubble">${badge ? `<div class="vehicle-badge">🚗 ${esc(badge)}</div>` : ''}<div class="msg-text">${esc(content)}</div></div><div class="msg-avatar user-av"><svg viewBox="0 0 24 24" fill="none"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/><circle cx="12" cy="7" r="4" stroke="currentColor" stroke-width="2"/></svg></div>`;
    messagesEl.appendChild(d); if (scroll) scrollBottom();
}
function addAssistantMsg(content, formatted = false) {
    const d = document.createElement('div'); d.className = 'message assistant';
    const body = content ? (formatted ? fmtContent(content) : esc(content)) : `<div class="typing-indicator"><div class="typing-dot"></div><div class="typing-dot"></div><div class="typing-dot"></div></div>`;
    d.innerHTML = `<div class="msg-avatar bot-av"><svg viewBox="0 0 24 24" fill="none"><path d="M19 17h2c.6 0 1-.4 1-1v-3c0-.9-.7-1.7-1.5-1.9C18.7 10.6 16 10 16 10l-1.5-3h-9L4 10c-.6.3-1 .8-1 1.5V16c0 .6.4 1 1 1h2" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/><circle cx="7" cy="17" r="2" stroke="currentColor" stroke-width="2"/><circle cx="17" cy="17" r="2" stroke="currentColor" stroke-width="2"/></svg></div><div class="msg-bubble bot-bubble">${body}</div>`;
    messagesEl.appendChild(d); scrollBottom();
}
function appendToken(token) {
    const last = messagesEl.querySelector('.message.assistant:last-child .bot-bubble');
    if (!last) return;
    const ind = last.querySelector('.typing-indicator');
    if (ind) { ind.remove(); last.dataset.raw = ''; }
    last.dataset.raw = (last.dataset.raw || '') + token;
    last.textContent = last.dataset.raw;
    scrollBottom();
}
function formatLast() {
    const last = messagesEl.querySelector('.message.assistant:last-child .bot-bubble');
    if (!last) return;
    last.innerHTML = fmtContent(last.dataset.raw || last.textContent || '');
}

/* ═══════════════════════════════════════════════════════════════════════════
   FORMATTER
   ─────────────────────────────────────────────────────────────────────────
   Model outputs ONE continuous string. Example:
   "🔍 **What's Wrong** Car won't start. ⚠️ **Root Causes** * Battery dead. * Starter faulty. 🚦 **Is It Safe?** NO 🔧 **Owner Checks** 1. Check battery. 2. Check fuel. 🏭 **Do You Need a Mechanic?** YES 🛠️ **Workshop Plan** * Replace battery. 💰 **Estimated Cost** Local: ₹5,000"

   Approach: tokenize the string into [HEADING, CONTENT, HEADING, CONTENT, ...]
   using a state machine, then render each token correctly.
   ═══════════════════════════════════════════════════════════════════════════ */

// All heading text patterns (the part inside **)
// Order matters — more specific first
const HEADINGS = [
    { re: /what'?s?\s*wrong/i,                    label: "🔍 What's Wrong" },
    { re: /root\s*causes?|possible\s*root\s*causes?/i, label: "⚠️ Root Causes" },
    { re: /is\s*it\s*safe\s*to\s*drive/i,         label: "🚦 Is It Safe to Drive?" },
    { re: /owner\s*checks?\s*\(?step\s*by\s*step\)?/i, label: "🔧 Owner Checks (Step by Step)" },
    { re: /owner\s*checks?/i,                     label: "🔧 Owner Checks (Do These First)" },
    { re: /do\s*you\s*need\s*a?\s*mechanic/i,     label: "🏭 Do You Need a Mechanic?" },
    { re: /workshop\s*plan/i,                     label: "🛠️ Workshop Plan" },
    { re: /estimated\s*cost/i,                    label: "💰 Estimated Cost (India)" },
    { re: /stop\s*[&and]+\s*call\s*a\s*mechanic/i, label: "🚨 Stop & Call a Mechanic If:" },
    { re: /what\s*to\s*tell\s*the\s*mechanic/i,   label: "📋 What to Tell the Mechanic" },
    { re: /parts?\s*[&and]+\s*labour\s*involved/i, label: "🔩 Parts & Labour Involved" },
    { re: /what\s*affects?\s*the\s*cost/i,        label: "📊 What Affects the Cost" },
    { re: /service\s*intervals?/i,                label: "📅 Service Intervals" },
    { re: /what'?s?\s*done\s*at\s*each\s*service/i, label: "🔑 What's Done at Each Service" },
    { re: /tips?\s*for\s*indian\s*conditions?/i,  label: "💡 Tips for Indian Conditions" },
];

function fmtContent(raw) {
    if (!raw) return '';

    // ── Step 1: Tokenize into segments ───────────────────────────────────
    // Find all **...** occurrences and check if they match a known heading
    // Build array of tokens: { type: 'heading'|'content', text }
    const tokens = [];

    // Regex to find **anything** in the string
    const boldRe = /\*\*([^*]+)\*\*/g;
    let lastIndex = 0;
    let match;

    while ((match = boldRe.exec(raw)) !== null) {
        const innerText = match[1].trim();
        const headingDef = matchHeading(innerText);

        if (headingDef) {
            // Content before this heading
            const before = raw.slice(lastIndex, match.index).trim();
            if (before) tokens.push({ type: 'content', text: before });
            // The heading itself
            tokens.push({ type: 'heading', label: headingDef.label });
            lastIndex = match.index + match[0].length;
        }
        // If not a heading, leave it — we'll handle **bold** inline later
    }

    // Remaining content after last heading
    const remaining = raw.slice(lastIndex).trim();
    if (remaining) tokens.push({ type: 'content', text: remaining });

    // If no headings found at all → render as plain conversational text
    if (!tokens.some(t => t.type === 'heading')) {
        return renderPlain(raw);
    }

    // ── Step 2: Render tokens ────────────────────────────────────────────
    const html = [];

    for (let i = 0; i < tokens.length; i++) {
        const tok = tokens[i];

        if (tok.type === 'heading') {
            html.push(`<div class="sec-head">${esc(tok.label)}</div>`);
            continue;
        }

        if (tok.type === 'content') {
            // Split content into individual items
            // Content may contain inline bullets: "* item one. * item two. 1. step one. 2. step two."
            html.push(renderContentBlock(tok.text));
        }
    }

    return html.join('');
}

function matchHeading(text) {
    // Strip leading emoji characters before matching
    const stripped = text.replace(/^[\u{1F300}-\u{1FFFF}\u{2600}-\u{27FF}\s]+/u, '').trim();
    for (const h of HEADINGS) {
        if (h.re.test(stripped) || h.re.test(text)) return h;
    }
    return null;
}

function renderContentBlock(text) {
    // The model writes bullets as: "* item one. * item two." (no newlines)
    // And numbered steps as: "1. Step one. 2. Step two."
    // We need to split these into individual items.

    // Normalize: insert a special separator before each bullet/number marker
    // Use a marker that won't appear in normal text
    const SEP = '\x01';

    let t = text.trim();

    // Split on inline bullet markers: " * " (space-star-space)
    // Also handle "* " at the very start
    t = t.replace(/(?<=[.!?])\s+\*\s+/g, SEP + '* ');  // ". * next" → SEP
    t = t.replace(/^\*\s+/, '* ');                       // leading "* "

    // Split on numbered items: " 1. " or " 2. " etc (preceded by sentence end)
    t = t.replace(/(?<=[.!?])\s+(\d+)\.\s+/g, (_, n) => `${SEP}${n}. `);

    // Also split on numbered items that appear mid-sentence with capital letter
    t = t.replace(/\s+(\d+)\.\s+(?=[A-Z])/g, (_, n) => `${SEP}${n}. `);

    // Split on " * " that has content (catch remaining bullets)
    t = t.replace(/\s+\*\s+/g, SEP + '* ');

    const parts = t.split(SEP).map(s => s.trim()).filter(Boolean);
    const html  = [];

    for (const part of parts) {
        if (!part) continue;

        // Bullet
        const bm = part.match(/^\*\s+([\s\S]+)/);
        if (bm) { html.push(`<div class="bul">${renderInline(bm[1])}</div>`); continue; }

        // Numbered step
        const nm = part.match(/^(\d+)\.\s+([\s\S]+)/);
        if (nm) { html.push(`<div class="num-item"><span class="num-n">${nm[1]}.</span><span class="num-body">${renderInline(nm[2])}</span></div>`); continue; }

        // Plain text
        html.push(`<p class="sec-text">${renderInline(part)}</p>`);
    }

    return html.join('');
}

function renderPlain(text) {
    // For conversational responses — no headings, just paragraphs/bullets
    const t = text.replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>');
    const lines = t.split('\n');
    const html  = [];
    for (const rawLine of lines) {
        const line = rawLine.trim();
        if (!line) continue;
        const bm = line.match(/^\*\s+([\s\S]+)/);
        if (bm) { html.push(`<div class="bul">${renderInline(bm[1])}</div>`); continue; }
        const nm = line.match(/^(\d+)\.\s+([\s\S]+)/);
        if (nm) { html.push(`<div class="num-item"><span class="num-n">${nm[1]}.</span><span class="num-body">${renderInline(nm[2])}</span></div>`); continue; }
        html.push(`<p>${renderInline(line)}</p>`);
    }
    return html.join('');
}

function renderInline(text) {
    // Safety badges
    text = text.replace(/\b(YES|NO|DRIVE WITH CAUTION)\b/g, m => {
        const cls = /^YES$/i.test(m) ? 'sb-yes' : /CAUTION/i.test(m) ? 'sb-caution' : 'sb-no';
        return `<span class="safety-badge ${cls}">${esc(m)}</span>`;
    });
    // Bold
    text = text.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    return text;
}

function showError(msg) {
    const d = document.createElement('div'); d.className = 'message assistant';
    d.innerHTML = `<div class="msg-avatar bot-av" style="background:#ef4444"><svg viewBox="0 0 24 24" fill="none"><circle cx="12" cy="12" r="10" stroke="currentColor" stroke-width="2"/><path d="M12 8v4m0 4h.01" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg></div><div class="msg-bubble bot-bubble err-bubble"><strong>Error:</strong> ${esc(msg)}</div>`;
    messagesEl.appendChild(d); scrollBottom();
}

function esc(s) { const d = document.createElement('div'); d.textContent = String(s || ''); return d.innerHTML; }
function scrollBottom() { chatContainer.scrollTop = chatContainer.scrollHeight; }

sendBtn.addEventListener('click', trySend);
messageInput.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); trySend(); } });
messageInput.addEventListener('input', function() { this.style.height = 'auto'; this.style.height = Math.min(this.scrollHeight, 120) + 'px'; });

(function boot() { connect(localStorage.getItem('fmc_sid') || null); messageInput.focus(); })();