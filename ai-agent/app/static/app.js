'use strict';

const state = {
  models: [],
  currentModel: '',
  sessionId: null,
  messages: [],
  streaming: false,
};

const $ = (sel) => document.querySelector(sel);

/* ---------- 工具 ---------- */
function fmtSize(bytes) {
  if (bytes === null || bytes === undefined) return '—';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  let i = 0;
  let n = bytes;
  while (n >= 1024 && i < units.length - 1) { n /= 1024; i += 1; }
  return `${n.toFixed(n >= 100 ? 0 : 1)} ${units[i]}`;
}

function escapeHtml(s) {
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
}

async function api(path, opts = {}) {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json' },
    ...opts,
  });
  if (!res.ok) {
    let msg = res.statusText;
    try { const j = await res.json(); msg = j.detail || msg; } catch (_) {}
    throw new Error(msg);
  }
  return res;
}

/* ---------- 模型 ---------- */
async function loadModels() {
  const res = await api('/api/models');
  const data = await res.json();
  state.models = data.models || [];
  const sel = $('#modelSelect');
  sel.innerHTML = '';
  state.models.forEach((m) => {
    const opt = document.createElement('option');
    opt.value = m.name;
    opt.textContent = `${m.name} (${fmtSize(m.size)})`;
    sel.appendChild(opt);
  });
  if (!state.currentModel && state.models.length) {
    state.currentModel = state.models[0].name;
  }
  sel.value = state.currentModel || '';
}

/* ---------- 会话 ---------- */
async function loadSessions() {
  const res = await api('/api/sessions');
  const data = await res.json();
  renderSessions(data.sessions || []);
}

function renderSessions(list) {
  const el = $('#sessionList');
  el.innerHTML = '';
  list.forEach((s) => {
    const item = document.createElement('div');
    item.className = 'session-item' + (s.id === state.sessionId ? ' active' : '');
    const title = document.createElement('span');
    title.className = 'session-title';
    title.textContent = s.title;
    item.appendChild(title);
    const del = document.createElement('button');
    del.className = 'session-del';
    del.textContent = '×';
    del.onclick = (e) => { e.stopPropagation(); deleteSession(s.id); };
    item.appendChild(del);
    item.onclick = () => openSession(s.id);
    el.appendChild(item);
  });
}

async function createSession() {
  const res = await api('/api/sessions', {
    method: 'POST',
    body: JSON.stringify({ model: state.currentModel }),
  });
  const s = await res.json();
  state.sessionId = s.id;
  state.messages = [];
  renderMessages();
  await loadSessions();
}

async function openSession(id) {
  const res = await api(`/api/sessions/${id}`);
  const s = await res.json();
  state.sessionId = s.id;
  state.messages = s.messages || [];
  if (s.model) state.currentModel = s.model;
  $('#modelSelect').value = state.currentModel || '';
  renderMessages();
  await loadSessions();
}

async function deleteSession(id) {
  if (!confirm('删除该会话？')) return;
  await api(`/api/sessions/${id}`, { method: 'DELETE' });
  if (state.sessionId === id) {
    state.sessionId = null;
    state.messages = [];
    renderMessages();
  }
  await loadSessions();
}

async function saveSession() {
  if (!state.sessionId) return;
  const firstUser = state.messages.find((m) => m.role === 'user');
  const title = firstUser ? firstUser.content.slice(0, 20) : '新会话';
  await api(`/api/sessions/${state.sessionId}`, {
    method: 'PUT',
    body: JSON.stringify({
      title,
      model: state.currentModel,
      messages: state.messages,
    }),
  });
  await loadSessions();
}

/* ---------- 渲染消息 ---------- */
function renderMessages() {
  const box = $('#messages');
  const empty = $('#emptyState');
  box.innerHTML = '';
  if (state.messages.length === 0) {
    empty.hidden = false;
    return;
  }
  empty.hidden = true;
  state.messages.forEach((m) => {
    const el = document.createElement('div');
    el.className = `msg ${m.role}`;
    const content = document.createElement('div');
    content.className = 'content';
    if (m.role === 'assistant' && m.content === '') {
      content.classList.add('typing');
      content.textContent = '…';
    } else {
      content.innerHTML = escapeHtml(m.content).replace(/\n/g, '<br>');
    }
    el.appendChild(content);
    box.appendChild(el);
  });
  scrollToBottom();
}

function scrollToBottom() {
  const sc = $('#chatScroll');
  sc.scrollTop = sc.scrollHeight;
}

function currentAssistantContentEl() {
  return $('#messages .msg.assistant:last-child .content');
}

/* ---------- 发送消息（流式 Agent） ---------- */
async function sendMessage() {
  const input = $('#input');
  const text = input.value.trim();
  if (!text || state.streaming) return;
  input.value = '';
  autoResize(input);

  if (!state.sessionId) await createSession();

  state.messages.push({ role: 'user', content: text });
  const assistant = { role: 'assistant', content: '' };
  state.messages.push(assistant);
  renderMessages();

  const model = $('#modelSelect').value || state.currentModel;
  state.currentModel = model;

  const trace = []; // 执行过程步骤（模型调用 / 工具调用）
  let answer = '';  // 最终回答文本

  const renderAssistant = () => {
    const combined = trace.length
      ? trace.join('\n') + (answer ? '\n\n' + answer : '')
      : answer;
    setAssistantBubble(combined);
  };

  state.streaming = true;
  setComposerDisabled(true);

  try {
    const res = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ model, thread_id: state.sessionId, message: text }),
    });
    if (!res.ok) {
      let msg = res.statusText;
      try { const j = await res.json(); msg = j.detail || msg; } catch (_) {}
      throw new Error(msg);
    }
    await consumeSSE(res.body, (data) => {
      let ev;
      try { ev = JSON.parse(data); } catch (_) { return; }
      if (ev.type === 'model') {
        trace.push(`🤖 调用模型（${ev.name}）`);
      } else if (ev.type === 'token') {
        answer += ev.content;
      } else if (ev.type === 'tool') {
        trace.push(`🔧 调用工具：${ev.name}\n   输入：${ev.input}`);
      } else if (ev.type === 'tool_result') {
        trace.push(`   → ${ev.output}`);
      } else if (ev.type === 'error') {
        throw new Error(ev.message);
      }
      renderAssistant();
    });
    assistant.content = trace.length
      ? trace.join('\n') + (answer ? '\n\n' + answer : '')
      : answer;
  } catch (e) {
    assistant.content = `⚠️ ${e.message}`;
    setAssistantBubble(assistant.content);
  } finally {
    state.streaming = false;
    setComposerDisabled(false);
    await saveSession();
    $('#input').focus();
  }
}

function setAssistantBubble(text) {
  const el = currentAssistantContentEl();
  if (el) {
    el.classList.remove('typing');
    el.innerHTML = escapeHtml(text).replace(/\n/g, '<br>');
  }
  scrollToBottom();
}

/* 消费 text/event-stream：按 data 行回调 */
async function consumeSSE(body, onData) {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let idx;
    while ((idx = buffer.indexOf('\n\n')) !== -1) {
      const raw = buffer.slice(0, idx);
      buffer = buffer.slice(idx + 2);
      const dataLine = raw.split('\n').find((l) => l.startsWith('data: '));
      if (!dataLine) continue;
      onData(dataLine.slice(6).trim());
    }
  }
}

/* ---------- 输入框 ---------- */
function autoResize(el) {
  el.style.height = 'auto';
  el.style.height = Math.min(el.scrollHeight, 200) + 'px';
}

function setComposerDisabled(disabled) {
  $('#sendBtn').disabled = disabled;
  $('#sendBtn').textContent = disabled ? '生成中…' : '发送';
}

/* ---------- 知识库 ---------- */
async function loadKnowledgeStats() {
  try {
    const res = await api('/api/knowledge/stats');
    const data = await res.json();
    $('#kbCount').textContent = `${data.count} 段`;
  } catch (_) {
    $('#kbCount').textContent = '—';
  }
}

async function uploadKnowledge(files) {
  const fd = new FormData();
  files.forEach((f) => fd.append('files', f));
  const status = $('#kbStatus');
  status.className = 'kb-status';
  status.textContent = `上传中…（${files.length} 个文件）`;
  try {
    const res = await fetch('/api/knowledge/upload', { method: 'POST', body: fd });
    if (!res.ok) {
      let msg = res.statusText;
      try { const j = await res.json(); msg = j.detail || msg; } catch (_) {}
      throw new Error(msg);
    }
    const data = await res.json();
    const ok = (data.files || []).map((f) => `${f.source}：${f.chunks} 段`).join('；');
    const bad = (data.errors || []).map((e) => `${e.file} 失败（${e.error}）`).join('；');
    if (data.errors && data.errors.length) {
      status.className = 'kb-status error';
      status.textContent = [ok, bad].filter(Boolean).join('；');
    } else {
      status.className = 'kb-status ok';
      status.textContent = `${ok}，入库完成（共 ${data.count} 段）`;
    }
    await loadKnowledgeStats();
    await loadKnowledgeDocs();
  } catch (e) {
    status.className = 'kb-status error';
    status.textContent = `上传失败：${e.message}`;
  }
}

/* ---------- 知识库：文档列表 ---------- */
function renderKnowledgeDocs(docs) {
  const box = $('#kbDocs');
  box.innerHTML = '';
  $('#kbClearBtn').hidden = docs.length === 0;
  docs.forEach((d) => {
    const row = document.createElement('div');
    row.className = 'kb-doc';
    const name = document.createElement('span');
    name.className = 'kb-doc-name';
    name.textContent = d.source;
    name.title = d.source;
    const meta = document.createElement('span');
    meta.className = 'kb-doc-meta';
    meta.textContent = `${d.chunks} 段`;
    const del = document.createElement('button');
    del.className = 'kb-doc-del';
    del.textContent = '×';
    del.title = '删除该文档';
    del.onclick = (e) => { e.stopPropagation(); deleteKnowledgeDoc(d.source); };
    row.append(name, meta, del);
    row.onclick = () => openChunks(d.source);
    box.appendChild(row);
  });
}

async function loadKnowledgeDocs() {
  try {
    const res = await api('/api/knowledge/documents');
    const data = await res.json();
    renderKnowledgeDocs(data.documents || []);
  } catch (_) {
    /* 知识库未就绪时静默 */
  }
}

async function deleteKnowledgeDoc(source) {
  if (!confirm(`删除「${source}」的全部切片？`)) return;
  const status = $('#kbStatus');
  try {
    const res = await api(`/api/knowledge/documents?source=${encodeURIComponent(source)}`, { method: 'DELETE' });
    const data = await res.json();
    status.className = 'kb-status ok';
    status.textContent = `已删除 ${data.removed} 段，剩余 ${data.count} 段`;
  } catch (e) {
    status.className = 'kb-status error';
    status.textContent = `删除失败：${e.message}`;
  }
  await loadKnowledgeStats();
  await loadKnowledgeDocs();
}

async function clearKnowledge() {
  if (!confirm('清空整个知识库？此操作不可撤销。')) return;
  const status = $('#kbStatus');
  try {
    await api('/api/knowledge/all', { method: 'DELETE' });
    status.className = 'kb-status ok';
    status.textContent = '知识库已清空';
  } catch (e) {
    status.className = 'kb-status error';
    status.textContent = `清空失败：${e.message}`;
  }
  await loadKnowledgeStats();
  await loadKnowledgeDocs();
}

/* ---------- 知识库：切片浏览弹窗 ---------- */
const kbChunkState = { source: null, offset: 0, total: 0, loading: false };

async function openChunks(source) {
  if (!source) return;
  kbChunkState.source = source;
  kbChunkState.offset = 0;
  kbChunkState.total = 0;
  $('#kbModalTitle').textContent = source;
  $('#kbModalBody').innerHTML = '';
  $('#kbModalInfo').textContent = '加载中…';
  $('#kbMoreBtn').hidden = true;
  $('#kbModal').hidden = false;
  await loadChunkPage(true);
}

function renderChunkItem(item) {
  const el = document.createElement('div');
  el.className = 'chunk-item';
  const meta = document.createElement('div');
  meta.className = 'chunk-meta';
  const m = item.metadata || {};
  meta.textContent = `#${m.chunk ?? '?'} / ${m.total_chunks ?? '?'} · ${item.chars} 字 · ${String(item.id).slice(0, 8)}`;
  const text = document.createElement('div');
  text.className = 'chunk-text';
  text.textContent = item.text || '';
  el.append(meta, text);
  $('#kbModalBody').appendChild(el);
}

async function loadChunkPage(reset) {
  if (kbChunkState.loading || !kbChunkState.source) return;
  kbChunkState.loading = true;
  if (reset) {
    kbChunkState.offset = 0;
    $('#kbModalBody').innerHTML = '';
  }
  const qs = new URLSearchParams({
    source: kbChunkState.source,
    limit: '10',
    offset: String(kbChunkState.offset),
  });
  try {
    const res = await api(`/api/knowledge/chunks?${qs.toString()}`);
    const data = await res.json();
    kbChunkState.total = data.total || 0;
    (data.items || []).forEach(renderChunkItem);
    kbChunkState.offset += (data.items || []).length;
    $('#kbModalInfo').textContent = `已显示 ${kbChunkState.offset} / ${kbChunkState.total} 段`;
    $('#kbMoreBtn').hidden = kbChunkState.offset >= kbChunkState.total;
  } catch (e) {
    $('#kbModalInfo').textContent = `加载失败：${e.message}`;
  } finally {
    kbChunkState.loading = false;
  }
}

/* ---------- 技能（SKILL.md 增删改查） ---------- */
const skillEditor = { name: null };

async function loadSkills() {
  try {
    const res = await api('/api/skills');
    const data = await res.json();
    renderSkills(data.skills || [], data.count || 0);
  } catch (e) {
    $('#skillStatus').className = 'kb-status error';
    $('#skillStatus').textContent = `加载技能失败：${e.message}`;
  }
}

function renderSkills(list, count) {
  $('#skillCount').textContent = `${count} 个`;
  const box = $('#skillList');
  box.innerHTML = '';
  if (!list.length) {
    const empty = document.createElement('div');
    empty.className = 'kb-hint';
    empty.textContent = '还没有技能，点上面新建一个';
    box.appendChild(empty);
    return;
  }
  list.forEach((s) => {
    const row = document.createElement('div');
    row.className = 'kb-doc';
    const name = document.createElement('span');
    name.className = 'kb-doc-name';
    name.textContent = s.name;
    name.title = s.description || s.name;
    const meta = document.createElement('span');
    meta.className = 'kb-doc-meta';
    meta.textContent = `${s.chars} 字`;
    row.append(name, meta);
    row.onclick = () => openSkillEditor(s.name);
    box.appendChild(row);
  });
}

async function openSkillEditor(name) {
  skillEditor.name = name || null;
  $('#skillStatus').textContent = '';
  $('#skillModal').hidden = false;
  const nameEl = $('#skillName');
  $('#skillDesc').value = '';
  $('#skillTools').value = '';
  $('#skillBody').value = '';
  if (name) {
    $('#skillModalTitle').textContent = `编辑技能 · ${name}`;
    nameEl.value = name;
    nameEl.disabled = true;
    $('#skillDeleteBtn').hidden = false;
    $('#skillModalInfo').textContent = '加载中…';
    try {
      const res = await api(`/api/skills/${encodeURIComponent(name)}`);
      const d = await res.json();
      $('#skillDesc').value = d.description || '';
      $('#skillTools').value = d.tools || '';
      $('#skillBody').value = d.body || '';
      $('#skillModalInfo').textContent = d.path;
    } catch (e) {
      $('#skillModalInfo').textContent = `加载失败：${e.message}`;
    }
  } else {
    $('#skillModalTitle').textContent = '新建技能';
    nameEl.value = '';
    nameEl.disabled = false;
    $('#skillDeleteBtn').hidden = true;
    $('#skillModalInfo').textContent = '保存后立即生效，无需重启服务';
  }
  nameEl.focus();
}

async function saveSkill() {
  const name = $('#skillName').value.trim();
  const payload = {
    name,
    description: $('#skillDesc').value.trim(),
    tools: $('#skillTools').value.trim(),
    body: $('#skillBody').value,
  };
  const editing = !!skillEditor.name;
  const info = $('#skillModalInfo');
  info.textContent = '保存中…';
  try {
    const res = await api(
      editing ? `/api/skills/${encodeURIComponent(skillEditor.name)}` : '/api/skills',
      { method: editing ? 'PUT' : 'POST', body: JSON.stringify(payload) }
    );
    const d = await res.json();
    info.textContent = `已保存：${d.path}`;
    $('#skillStatus').className = 'kb-status ok';
    $('#skillStatus').textContent = `已保存技能「${d.name}」`;
    await loadSkills();
    if (!editing) {
      skillEditor.name = d.name;
      $('#skillName').disabled = true;
      $('#skillDeleteBtn').hidden = false;
      $('#skillModalTitle').textContent = `编辑技能 · ${d.name}`;
    }
  } catch (e) {
    info.textContent = `保存失败：${e.message}`;
  }
}

async function deleteSkill() {
  const name = skillEditor.name;
  if (!name) return;
  if (!confirm(`删除技能「${name}」？对应目录下的 SKILL.md 会被删除。`)) return;
  const info = $('#skillModalInfo');
  try {
    await api(`/api/skills/${encodeURIComponent(name)}`, { method: 'DELETE' });
    $('#skillModal').hidden = true;
    $('#skillStatus').className = 'kb-status ok';
    $('#skillStatus').textContent = `已删除技能「${name}」`;
    await loadSkills();
  } catch (e) {
    info.textContent = `删除失败：${e.message}`;
  }
}

/* ---------- 事件绑定 ---------- */
function bindEvents() {
  $('#sendBtn').onclick = sendMessage;
  $('#newSessionBtn').onclick = createSession;
  $('#kbUploadBtn').onclick = () => $('#kbFile').click();
  $('#kbFile').onchange = async (e) => {
    const files = Array.from(e.target.files || []);
    e.target.value = '';
    if (files.length) await uploadKnowledge(files);
  };
  $('#kbClearBtn').onclick = clearKnowledge;
  $('#kbModalClose').onclick = () => { $('#kbModal').hidden = true; };
  $('#kbModal').onclick = (e) => {
    if (e.target.id === 'kbModal') $('#kbModal').hidden = true;
  };
  $('#kbMoreBtn').onclick = () => loadChunkPage(false);
  $('#skillNewBtn').onclick = () => openSkillEditor(null);
  $('#skillSaveBtn').onclick = saveSkill;
  $('#skillDeleteBtn').onclick = deleteSkill;
  $('#skillModalClose').onclick = () => { $('#skillModal').hidden = true; };
  $('#skillModal').onclick = (e) => {
    if (e.target.id === 'skillModal') $('#skillModal').hidden = true;
  };
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && !$('#kbModal').hidden) $('#kbModal').hidden = true;
    if (e.key === 'Escape' && !$('#skillModal').hidden) $('#skillModal').hidden = true;
  });
  $('#modelSelect').onchange = (e) => {
    state.currentModel = e.target.value;
    if (state.sessionId) saveSession();
  };
  $('#input').addEventListener('input', (e) => autoResize(e.target));
  $('#input').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  });
}

/* ---------- 启动 ---------- */
async function init() {
  bindEvents();
  await loadModels();
  await loadSessions();
  await loadKnowledgeStats();
  await loadKnowledgeDocs();
  await loadSkills();
}

init();
