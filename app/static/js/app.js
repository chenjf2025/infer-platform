// ─── API client ───────────────────────────────────────────────────────────────
const API = {
  base: '/api/v1',

  async call(method, path, body, token) {
    const headers = { 'Content-Type': 'application/json' };
    if (token) headers['Authorization'] = `Bearer ${token}`;
    const res = await fetch(`${this.base}${path}`, {
      method,
      headers,
      body: body ? JSON.stringify(body) : undefined,
    });
    if (res.status === 401) {
      localStorage.removeItem('token');
      localStorage.removeItem('user');
      if (location.pathname !== '/login.html') location.href = '/login.html';
      throw new Error('Unauthorized');
    }
    const data = await res.json().catch(() => ({ detail: res.statusText }));
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
    return data;
  },

  auth: {
    register: (data) => API.call('POST', '/auth/register', data),
    login: (data) => API.call('POST', '/auth/login', data),
    me: (token) => API.call('GET', '/customers/me', null, token),
  },
  apiKeys: {
    create: (data, token) => API.call('POST', '/api-keys', data, token),
    list: (token) => API.call('GET', '/api-keys', null, token),
    delete: (id, token) => API.call('DELETE', `/api-keys/${id}`, null, token),
  },
  usage: {
    summary: (token) => API.call('GET', '/usage/summary', null, token),
    logs: (token) => API.call('GET', '/usage/logs', null, token),
  },
  models: () => API.call('GET', '/v1/models'),
  recharge: {
    mock: (amount, token) => API.call('POST', '/customers/me/balance', { amount }, token),
  },
};

// ─── Token & User ────────────────────────────────────────────────────────────
let TOKEN = localStorage.getItem('token') || null;
let USER = JSON.parse(localStorage.getItem('user') || 'null');

// ─── Toast ───────────────────────────────────────────────────────────────────
function showToast(msg, type = 'success') {
  let container = document.querySelector('.toast-container');
  if (!container) {
    container = document.createElement('div');
    container.className = 'toast-container';
    document.body.appendChild(container);
  }
  const toast = document.createElement('div');
  toast.className = `toast ${type}`;
  toast.textContent = msg;
  container.appendChild(toast);
  setTimeout(() => toast.remove(), 3000);
}

// ─── Global loading overlay ───────────────────────────────────────────────────
function showLoading(text = '加载中...') {
  let overlay = document.querySelector('.loading-overlay');
  if (!overlay) {
    overlay = document.createElement('div');
    overlay.className = 'loading-overlay';
    overlay.innerHTML = '<div class="loading-spinner"></div><div class="loading-text"></div>';
    document.body.appendChild(overlay);
  }
  overlay.querySelector('.loading-text').textContent = text;
  overlay.classList.add('show');
}
function hideLoading() {
  document.querySelector('.loading-overlay')?.classList.remove('show');
}

// ─── Msg bar ─────────────────────────────────────────────────────────────────
function showMsg(elId, msg, type = 'error') {
  const el = document.getElementById(elId);
  if (!el) return;
  el.className = `msg msg-${type} show`;
  el.textContent = msg;
}
function hideMsg(elId) {
  const el = document.getElementById(elId);
  if (el) el.className = 'msg';
}

// ─── Auth guard ───────────────────────────────────────────────────────────────
function requireAuth() {
  if (!TOKEN || !USER) {
    location.href = '/login.html';
    throw new Error('No auth');
  }
  return { token: TOKEN, user: USER };
}

// ─── Render sidebar ───────────────────────────────────────────────────────────
function renderSidebar() {
  const initials = (USER?.name || 'U').substring(0, 2).toUpperCase();
  document.getElementById('sidebar-user-avatar').textContent = initials;
  document.getElementById('sidebar-user-name').textContent = USER?.name || '';
  document.getElementById('sidebar-user-email').textContent = USER?.email || '';
}

// ─── Nav active ─────────────────────────────────────────────────────────────
function setActiveNav(page) {
  document.querySelectorAll('.nav-item').forEach(el => {
    el.classList.toggle('active', el.dataset.page === page);
  });
}

// ─── Dashboard ───────────────────────────────────────────────────────────────
async function loadDashboard() {
  requireAuth();
  renderSidebar();
  setActiveNav('dashboard');

  try {
    const [summary, user] = await Promise.all([
      API.usage.summary(TOKEN),
      API.auth.me(TOKEN),
    ]);
    document.getElementById('stat-balance').textContent = `¥${summary.balance.toFixed(4)}`;
    document.getElementById('stat-calls').textContent = summary.total_calls.toLocaleString();
    document.getElementById('stat-input').textContent = (summary.total_input_tokens / 1000).toFixed(1) + 'K';
    document.getElementById('stat-output').textContent = (summary.total_output_tokens / 1000).toFixed(1) + 'K';
    document.getElementById('stat-cost').textContent = `¥${summary.total_cost.toFixed(4)}`;

    const models = await API.models();
    document.getElementById('models-count').textContent = models.data.length;
  } catch (e) {
    if (e.message !== 'No auth') showToast(e.message, 'error');
  }
}

// ─── API Keys page ───────────────────────────────────────────────────────────
async function loadApiKeys() {
  const { token } = requireAuth();
  renderSidebar();
  setActiveNav('apikey');

  await loadApiKeyList(token);

  // Create key form
  document.getElementById('create-key-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const name = document.getElementById('key-name').value.trim();
    const btn = e.target.querySelector('button');
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span> 创建中...';
    try {
      const result = await API.apiKeys.create({ name }, token);
      showToast('API Key 创建成功！', 'success');
      document.getElementById('key-name').value = '';
      await loadApiKeyList(token);

      // Show newly created key
      const modal = document.getElementById('show-key-modal');
      document.getElementById('show-key-value').textContent = result.key;
      document.getElementById('show-key-name').textContent = result.name;
      modal.classList.add('show');
    } catch (e) {
      showToast(e.message, 'error');
    } finally {
      btn.disabled = false;
      btn.innerHTML = '创建 Key';
    }
  });

  // Copy key
  document.getElementById('copy-key-btn').addEventListener('click', () => {
    const key = document.getElementById('show-key-value').textContent;
    navigator.clipboard.writeText(key).then(() => showToast('已复制到剪贴板', 'success'));
  });

  // Modal close
  document.getElementById('show-key-modal-close').addEventListener('click', () => {
    document.getElementById('show-key-modal').classList.remove('show');
  });
  document.getElementById('show-key-modal').addEventListener('click', (e) => {
    if (e.target === e.currentTarget) e.currentTarget.classList.remove('show');
  });
}

async function loadApiKeyList(token) {
  const keys = await API.apiKeys.list(token);
  const tbody = document.getElementById('api-keys-tbody');
  if (keys.length === 0) {
    tbody.innerHTML = `<tr><td colspan="5" class="empty-state"><p>还没有 API Key，点击上方「创建 Key」新建一个</p></td></tr>`;
    return;
  }
  tbody.innerHTML = keys.map(k => `
    <tr>
      <td><strong>${escHtml(k.name)}</strong></td>
      <td><span class="badge ${k.is_active ? 'badge-success' : 'badge-danger'}">${k.is_active ? '活跃' : '已禁用'}</span></td>
      <td>${k.used_quota.toLocaleString()}</td>
      <td>${k.last_used_at ? new Date(k.last_used_at).toLocaleString() : '从未使用'}</td>
      <td>
        <button class="btn btn-danger btn-sm" onclick="deleteApiKey(${k.id})">删除</button>
      </td>
    </tr>
  `).join('');
}

async function deleteApiKey(id) {
  if (!confirm('确定删除此 API Key？此操作不可恢复。')) return;
  try {
    await API.apiKeys.delete(id, TOKEN);
    showToast('已删除', 'success');
    await loadApiKeyList(TOKEN);
  } catch (e) {
    showToast(e.message, 'error');
  }
}

// ─── Recharge page ────────────────────────────────────────────────────────────
function loadRecharge() {
  const { token, user } = requireAuth();
  renderSidebar();
  setActiveNav('recharge');

  // Load user balance
  API.auth.me(token).then(u => {
    document.getElementById('recharge-balance').textContent = `当前余额：¥${u.balance.toFixed(4)}`;
  }).catch(() => {});

  // Amount buttons
  let selectedAmount = null;
  document.querySelectorAll('.amount-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      selectedAmount = parseFloat(btn.dataset.amount);
      document.querySelectorAll('.amount-btn').forEach(b => b.classList.remove('selected'));
      btn.classList.add('selected');
    });
  });

  // Pay method
  let selectedPay = 'mock';
  document.querySelectorAll('.pay-method').forEach(btn => {
    btn.addEventListener('click', () => {
      selectedPay = btn.dataset.method;
      document.querySelectorAll('.pay-method').forEach(b => b.classList.remove('selected'));
      btn.classList.add('selected');
    });
  });

  // Submit recharge
  document.getElementById('recharge-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!selectedAmount) { showToast('请选择充值金额', 'error'); return; }

    const btn = e.target.querySelector('button');
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span> 处理中...';

    // Simulate payment flow
    showToast('正在唤起支付...', 'info');

    await new Promise(r => setTimeout(r, 1000));

    try {
      await API.recharge.mock(selectedAmount, token);
      showToast(`充值成功！+¥${selectedAmount}`, 'success');
      // Update balance display
      const u = await API.auth.me(token);
      document.getElementById('recharge-balance').textContent = `当前余额：¥${u.balance.toFixed(4)}`;
      selectedAmount = null;
      document.querySelectorAll('.amount-btn').forEach(b => b.classList.remove('selected'));
    } catch (e) {
      showToast(e.message, 'error');
    } finally {
      btn.disabled = false;
      btn.innerHTML = '立即充值';
    }
  });
}

// ─── Logs page ────────────────────────────────────────────────────────────────
async function loadLogs() {
  const { token } = requireAuth();
  renderSidebar();
  setActiveNav('logs');

  await refreshLogs(token);
}

async function refreshLogs(token) {
  const logs = await API.usage.logs(token);
  const tbody = document.getElementById('logs-tbody');
  if (logs.length === 0) {
    tbody.innerHTML = `<tr><td colspan="6" class="empty-state"><p>暂无调用记录</p></td></tr>`;
    return;
  }
  tbody.innerHTML = logs.map(log => `
    <tr>
      <td><code style="font-size:11px">${escHtml(log.request_id)}</code></td>
      <td>${log.model_id}</td>
      <td>${log.input_tokens}</td>
      <td>${log.output_tokens}</td>
      <td><strong>¥${log.total_cost.toFixed(6)}</strong></td>
      <td><span class="badge ${log.is_success ? 'badge-success' : 'badge-danger'}">${log.is_success ? '成功' : '失败'}</span></td>
      <td>${new Date(log.created_at).toLocaleString()}</td>
    </tr>
  `).join('');
}

// ─── Test page ────────────────────────────────────────────────────────────────
async function loadTest() {
  const { token } = requireAuth();
  renderSidebar();
  setActiveNav('test');

  const models = await API.models();
  const select = document.getElementById('test-model');
  models.data.forEach(m => {
    const opt = document.createElement('option');
    opt.value = m.id;
    opt.textContent = m.id;
    select.appendChild(opt);
  });

  document.getElementById('test-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const model = document.getElementById('test-model').value;
    const prompt = document.getElementById('test-prompt').value.trim();
    const resultEl = document.getElementById('test-result');
    if (!prompt) { showToast('请输入测试内容', 'error'); return; }

    resultEl.className = 'test-result';
    resultEl.textContent = '正在调用...';

    try {
      const res = await fetch('/api/v1/v1/chat/completions', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-API-Key': token,
        },
        body: JSON.stringify({
          model,
          messages: [{ role: 'user', content: prompt }],
          stream: false,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      resultEl.textContent = data.choices?.[0]?.message?.content || JSON.stringify(data, null, 2);
    } catch (e) {
      resultEl.className = 'test-result error';
      resultEl.textContent = '错误: ' + e.message;
    }
  });
}

// ─── Auth pages ───────────────────────────────────────────────────────────────
function setupAuthPage() {
  // Tab switching
  document.querySelectorAll('.auth-tab').forEach(tab => {
    tab.addEventListener('click', () => {
      document.querySelectorAll('.auth-tab').forEach(t => t.classList.remove('active'));
      tab.classList.add('active');
      const isLogin = tab.dataset.tab === 'login';
      document.getElementById('form-register').style.display = isLogin ? 'none' : 'flex';
      document.getElementById('form-login').style.display = isLogin ? 'flex' : 'none';
    });
  });

  // Login
  document.getElementById('form-login').addEventListener('submit', async (e) => {
    e.preventDefault();
    hideMsg('login-msg');
    const btn = e.target.querySelector('button');
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span> 登录中...';
    try {
      const data = await API.auth.login({
        email: document.getElementById('login-email').value.trim(),
        password: document.getElementById('login-password').value,
      });
      // Get user info
      const user = await API.auth.me(data.access_token);
      localStorage.setItem('token', data.access_token);
      localStorage.setItem('user', JSON.stringify(user));
      showToast('登录成功！', 'success');
      setTimeout(() => location.href = '/dashboard.html', 500);
    } catch (e) {
      showMsg('login-msg', e.message, 'error');
    } finally {
      btn.disabled = false;
      btn.innerHTML = '登录';
    }
  });

  // Register
  document.getElementById('form-register').addEventListener('submit', async (e) => {
    e.preventDefault();
    hideMsg('register-msg');
    const btn = e.target.querySelector('button');
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span> 注册中...';
    try {
      const data = await API.auth.register({
        name: document.getElementById('reg-name').value.trim(),
        email: document.getElementById('reg-email').value.trim(),
        password: document.getElementById('reg-password').value,
      });
      // Auto login after register
      const loginData = await API.auth.login({
        email: document.getElementById('reg-email').value.trim(),
        password: document.getElementById('reg-password').value,
      });
      const user = await API.auth.me(loginData.access_token);
      localStorage.setItem('token', loginData.access_token);
      localStorage.setItem('user', JSON.stringify(user));
      showToast('注册成功！', 'success');
      setTimeout(() => location.href = '/dashboard.html', 500);
    } catch (e) {
      showMsg('register-msg', e.message, 'error');
    } finally {
      btn.disabled = false;
      btn.innerHTML = '注册';
    }
  });

  // Redirect if already logged in
  if (TOKEN) location.href = '/dashboard.html';
}

function logout() {
  localStorage.removeItem('token');
  localStorage.removeItem('user');
  location.href = '/login.html';
}

// ─── Helpers ─────────────────────────────────────────────────────────────────
function escHtml(s) {
  if (s == null) return '';
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}
