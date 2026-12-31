/**
 * Escape from Tarkov Tactical Offline Assistant
 * Lightweight Private Server Sync (Aliyun Tailscale / Self-hosted server.py)
 */
(function () {
  'use strict';

  const TOKEN_KEY = 'tarkov_offline_server_sync_token';
  const AUTOSYNC_KEY = 'tarkov_offline_server_autosync';
  const LAST_SYNC_TS_KEY = 'tarkov_offline_server_last_sync_ts';
  const LOCAL_DIRTY_TS_KEY = 'tarkov_offline_local_dirty_ts';

  class ServerSync {
    constructor(options = {}) {
      this.token = localStorage.getItem(TOKEN_KEY) || '';
      this.autoSync = localStorage.getItem(AUTOSYNC_KEY) === 'true';
      this.available = false;
      this.authRequired = false;
      this.syncTimer = null;
      this.isBusy = false;

      this.cacheDOM();
      this.bindEvents();
      if (!options.deferHealth) {
        this.checkHealth();
      }
    }

    cacheDOM() {
      this.card = document.getElementById('server-sync-card');
      this.badge = document.getElementById('server-sync-badge');
      this.tokenRow = document.getElementById('server-token-row');
      this.tokenInput = document.getElementById('server-token-input');
      this.saveTokenBtn = document.getElementById('server-save-token-btn');
      this.pushBtn = document.getElementById('server-push-btn');
      this.pullBtn = document.getElementById('server-pull-btn');
      this.autoSyncToggle = document.getElementById('server-autosync-toggle');
      this.metaEl = document.getElementById('server-sync-meta');
      this.statusEl = document.getElementById('server-sync-status');
    }

    bindEvents() {
      if (this.tokenInput) this.tokenInput.value = this.token;

      if (this.saveTokenBtn) {
        this.saveTokenBtn.addEventListener('click', () => {
          const val = (this.tokenInput?.value || '').trim();
          this.token = val;
          if (val) {
            localStorage.setItem(TOKEN_KEY, val);
            this.setStatus('同步令牌已保存至本地浏览器，正在验证连接...', '#f59e0b');
          } else {
            localStorage.removeItem(TOKEN_KEY);
            this.setStatus('已清空同步令牌。', '#9ca3af');
          }
          this.checkHealth();
        });
      }

      if (this.pushBtn) {
        this.pushBtn.addEventListener('click', () => this.push({ silent: false }));
      }
      if (this.pullBtn) {
        this.pullBtn.addEventListener('click', () => this.pull());
      }
      if (this.autoSyncToggle) {
        this.autoSyncToggle.checked = this.autoSync;
        this.autoSyncToggle.addEventListener('change', (e) => {
          this.autoSync = !!e.target.checked;
          localStorage.setItem(AUTOSYNC_KEY, this.autoSync ? 'true' : 'false');
          this.setStatus(
            this.autoSync
              ? '已开启自动同步：每次修改进度 3 秒后自动上传到私人服务器。'
              : '已关闭自动同步，你仍可手动上传/拉取。',
            '#f59e0b'
          );
        });
      }

      window.addEventListener('tarkov:progress-changed', (e) => {
        if (e.detail && e.detail.source === 'server-pull') return;
        localStorage.setItem(LOCAL_DIRTY_TS_KEY, String(Date.now()));
        if (!this.autoSync || !this.available) return;
        if (this.authRequired && !this.token) return;

        clearTimeout(this.syncTimer);
        this.syncTimer = setTimeout(() => {
          this.push({ silent: true });
        }, 3000);
      });
    }

    setStatus(msg, color = '#10b981') {
      if (this.statusEl) {
        this.statusEl.textContent = msg;
        this.statusEl.style.color = color;
      }
    }

    setBadge(text, type) {
      if (!this.badge) return;
      this.badge.textContent = text;
      if (type === 'ok') {
        this.badge.style.background = 'rgba(16, 185, 129, 0.16)';
        this.badge.style.color = '#10b981';
        this.badge.style.borderColor = 'rgba(16, 185, 129, 0.4)';
      } else if (type === 'warn') {
        this.badge.style.background = 'rgba(245, 158, 11, 0.16)';
        this.badge.style.color = '#f59e0b';
        this.badge.style.borderColor = 'rgba(245, 158, 11, 0.4)';
      } else {
        this.badge.style.background = 'rgba(156, 163, 175, 0.14)';
        this.badge.style.color = '#9ca3af';
        this.badge.style.borderColor = 'rgba(156, 163, 175, 0.3)';
      }
    }

    renderMeta(meta) {
      if (!this.metaEl) return;
      if (!this.available) {
        this.metaEl.textContent = '当前环境未检测到自建同步服务（仅支持本地 JSON 导入导出或 Google Drive）。';
        return;
      }
      if (meta && meta.hasSave) {
        const dt = meta.updatedAt ? new Date(meta.updatedAt).toLocaleString() : '未知';
        const kb = ((Number(meta.bytes) || 0) / 1024).toFixed(1);
        this.metaEl.textContent = `🖥️ 服务器存档已就绪 (${kb} KB · 最近更新: ${dt})`;
      } else {
        this.metaEl.textContent = '🖥️ 服务器尚无存档记录，点击「上传到服务器」即可创建。';
      }
    }

    updateButtons() {
      const usable = this.available && (!this.authRequired || !!this.token) && !this.isBusy;
      if (this.pushBtn) this.pushBtn.disabled = !usable;
      if (this.pullBtn) this.pullBtn.disabled = !usable;
      if (this.autoSyncToggle) this.autoSyncToggle.disabled = !this.available || (this.authRequired && !this.token);
      if (this.tokenRow) this.tokenRow.style.display = this.authRequired ? 'flex' : 'none';
    }

    async checkHealth() {
      try {
        const res = await fetch('./api/health', { cache: 'no-store' });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        if (!data || !data.ok) throw new Error('invalid health payload');

        this.available = true;
        this.authRequired = !!data.authRequired;
        this.renderMeta(data);

        if (this.authRequired && !this.token) {
          this.setBadge('需填写同步令牌', 'warn');
        } else {
          this.setBadge(data.ocr ? '已连接（含 OCR）' : '已连接（轻量模式）', 'ok');
        }

        // Hide OCR button cleanly when server disables OCR
        const scannerBtn = document.getElementById('header-scanner-btn');
        if (scannerBtn && data.ocr === false) {
          scannerBtn.style.display = 'none';
        }

        // Auto-pull when local browser is empty OR server save is newer than last synced/local edit
        if (data.hasSave && (!this.authRequired || !!this.token)) {
          const remoteMs = data.updatedAt ? Date.parse(data.updatedAt) : 0;
          const lastSyncMs = Number(localStorage.getItem(LAST_SYNC_TS_KEY) || '0');
          const localDirtyMs = Number(localStorage.getItem(LOCAL_DIRTY_TS_KEY) || '0');
          const serverIsFresher = remoteMs > lastSyncMs + 1000 && remoteMs > localDirtyMs;
          if (this.isLocalProgressEmpty() || serverIsFresher) {
            await this.pull({ silent: true });
          }
        }
      } catch (_) {
        this.available = false;
        this.setBadge('未检测到后端', 'muted');
        this.renderMeta(null);
      }
      this.updateButtons();
    }

    isLocalProgressEmpty() {
      if (window.TarkovStore && typeof window.TarkovStore.hasAnyProgress === 'function') {
        return !window.TarkovStore.hasAnyProgress();
      }
      try {
        const raw = localStorage.getItem('tarkov_offline_task_progress_v2');
        if (!raw) return true;
        const parsed = JSON.parse(raw);
        const doneCount = Object.values(parsed?.completed || {}).filter(Boolean).length;
        const activeCount = Object.values(parsed?.active || {}).filter(Boolean).length;
        return doneCount === 0 && activeCount === 0;
      } catch (_) {
        return true;
      }
    }

    getAuthHeaders() {
      const headers = { 'Content-Type': 'application/json' };
      if (this.token) headers['X-Sync-Token'] = this.token;
      return headers;
    }

    async push({ silent = false } = {}) {
      if (!window.app?.exportBackupData) return;
      this.isBusy = true;
      this.updateButtons();
      if (!silent) this.setStatus('正在上传本地进度至私人服务器...', '#94a3b8');

      try {
        const payload = window.app.exportBackupData();
        const res = await fetch('./api/sync', {
          method: 'POST',
          headers: this.getAuthHeaders(),
          body: JSON.stringify(payload)
        });
        const json = await res.json().catch(() => ({}));
        if (!res.ok || !json.ok) {
          throw new Error(json.error || `HTTP ${res.status}`);
        }
        this.renderMeta(json.meta);
        const syncedMs = json.meta?.updatedAt ? Date.parse(json.meta.updatedAt) : Date.now();
        localStorage.setItem(LAST_SYNC_TS_KEY, String(syncedMs));
        localStorage.removeItem(LOCAL_DIRTY_TS_KEY);
        this.setStatus(`[已同步] 已保存至私人服务器 · ${new Date().toLocaleTimeString()}`, '#34d399');
      } catch (err) {
        this.setStatus(`上传失败: ${err.message}`, '#ef4444');
      } finally {
        this.isBusy = false;
        this.updateButtons();
      }
    }

    async pull({ silent = false } = {}) {
      if (!window.app?.applyBackupData) return;
      this.isBusy = true;
      this.updateButtons();
      if (!silent) this.setStatus('正在从私人服务器拉取存档...', '#94a3b8');

      try {
        const res = await fetch('./api/sync', {
          method: 'GET',
          headers: this.getAuthHeaders(),
          cache: 'no-store'
        });
        const json = await res.json().catch(() => ({}));
        if (!res.ok || !json.ok || !json.data) {
          throw new Error(json.error || `HTTP ${res.status}`);
        }
        window.app.applyBackupData(json.data, { source: 'server-pull' });
        this.renderMeta(json.meta);
        const syncedMs = json.meta?.updatedAt ? Date.parse(json.meta.updatedAt) : Date.now();
        localStorage.setItem(LAST_SYNC_TS_KEY, String(syncedMs));
        localStorage.removeItem(LOCAL_DIRTY_TS_KEY);
        const dt = json.meta?.updatedAt ? new Date(json.meta.updatedAt).toLocaleString() : '刚刚';
        this.setStatus(
          silent
            ? `已自动加载服务器存档（${dt}）`
            : `已同步服务器存档（存档时间：${dt}）`,
          '#34d399'
        );
      } catch (err) {
        if (!silent) this.setStatus(`拉取失败: ${err.message}`, '#ef4444');
      } finally {
        this.isBusy = false;
        this.updateButtons();
      }
    }
  }

  window.ServerSync = ServerSync;
})();
