/**
 * Escape from Tarkov Tactical Offline Assistant
 * AI Tactical Screen Scanner + DELTA Fixed Screenshot Directory Manager
 */
(function () {
  'use strict';

  class ScannerController {
    constructor() {
      this.modal = document.getElementById('scanner-modal-overlay');
      this.closeBtn = document.getElementById('scanner-modal-close');
      this.triggerBtn = document.getElementById('header-scanner-btn');
      this.dropzone = document.getElementById('scanner-dropzone');
      this.fileInput = document.getElementById('scanner-file-input');
      this.browseBtn = document.getElementById('scanner-browse-btn');
      this.loadingEl = document.getElementById('scanner-loading');
      this.resultsEl = document.getElementById('scanner-results');

      // Watcher UI elements
      this.watcherStatusPill = document.getElementById('watcher-status-pill');
      this.watcherAutoToggle = document.getElementById('watcher-autowatch-toggle');
      this.watcherDirList = document.getElementById('watcher-dir-list');
      this.watcherAddInput = document.getElementById('watcher-add-input');
      this.watcherAddBtn = document.getElementById('watcher-add-btn');
      this.watcherScanAllBtn = document.getElementById('watcher-scan-all-btn');
      this.watcherScanNewBtn = document.getElementById('watcher-scan-new-btn');
      this.watcherProgressText = document.getElementById('watcher-progress-text');
      this.watcherRecentList = document.getElementById('watcher-recent-list');

      this.watcherState = null;
      this.pollTimer = null;
      this.lastKnownScanTime = null;
      this.currentMatches = null;

      this.bindEvents();
    }

    bindEvents() {
      if (this.triggerBtn) {
        this.triggerBtn.addEventListener('click', () => this.open());
      }
      if (this.closeBtn) {
        this.closeBtn.addEventListener('click', () => this.close());
      }
      if (this.modal) {
        this.modal.addEventListener('click', (e) => {
          if (e.target === this.modal) this.close();
        });
      }

      // Watcher directory controls
      if (this.watcherAutoToggle) {
        this.watcherAutoToggle.addEventListener('change', () => {
          this.saveWatcherConfig({ autoWatch: !!this.watcherAutoToggle.checked });
        });
      }
      if (this.watcherAddBtn && this.watcherAddInput) {
        const doAdd = () => this.addDirectoryFromInput();
        this.watcherAddBtn.addEventListener('click', doAdd);
        this.watcherAddInput.addEventListener('keydown', (e) => {
          if (e.key === 'Enter') {
            e.preventDefault();
            doAdd();
          }
        });
      }
      if (this.watcherScanAllBtn) {
        this.watcherScanAllBtn.addEventListener('click', () => this.triggerScan('all'));
      }
      if (this.watcherScanNewBtn) {
        this.watcherScanNewBtn.addEventListener('click', () => this.triggerScan('new'));
      }

      // Single-file browse
      if (this.browseBtn && this.fileInput) {
        this.browseBtn.addEventListener('click', () => this.fileInput.click());
        this.fileInput.addEventListener('change', (e) => {
          const file = e.target.files && e.target.files[0];
          if (file) this.processFile(file);
        });
      }

      // Drag and drop
      if (this.dropzone) {
        this.dropzone.addEventListener('dragover', (e) => {
          e.preventDefault();
          this.dropzone.classList.add('is-dragover');
        });
        this.dropzone.addEventListener('dragleave', () => {
          this.dropzone.classList.remove('is-dragover');
        });
        this.dropzone.addEventListener('drop', (e) => {
          e.preventDefault();
          this.dropzone.classList.remove('is-dragover');
          const file = e.dataTransfer.files && e.dataTransfer.files[0];
          if (file && file.type.startsWith('image/')) {
            this.processFile(file);
          }
        });
      }

      // Global clipboard image paste (still works seamlessly without cluttering header)
      window.addEventListener('paste', (e) => {
        const items = e.clipboardData && e.clipboardData.items;
        if (!items) return;
        for (let i = 0; i < items.length; i++) {
          if (items[i].type.indexOf('image') !== -1) {
            e.preventDefault();
            const file = items[i].getAsFile();
            if (file) {
              this.open();
              this.processFile(file);
              break;
            }
          }
        }
      });

      window.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && this.modal && this.modal.style.display !== 'none') {
          this.close();
        }
      });
    }

    open() {
      if (this.modal) {
        this.modal.classList.add('is-open');
        this.modal.style.display = 'flex';
        this.fetchWatcherStatus();
        this.startPolling();
      }
    }

    close() {
      if (this.modal) {
        this.modal.classList.remove('is-open');
        this.modal.style.display = 'none';
      }
      this.stopPolling();
    }

    startPolling() {
      this.stopPolling();
      this.pollTimer = setInterval(() => {
        this.fetchWatcherStatus();
      }, 2500);
    }

    stopPolling() {
      if (this.pollTimer) {
        clearInterval(this.pollTimer);
        this.pollTimer = null;
      }
    }

    getAuthHeaders() {
      const headers = { 'Content-Type': 'application/json' };
      const token = localStorage.getItem('tarkov_offline_server_sync_token') || '';
      if (token) headers['X-Sync-Token'] = token;
      return headers;
    }

    async fetchWatcherStatus() {
      try {
        const res = await fetch('./api/watcher/status', {
          headers: this.getAuthHeaders(),
          cache: 'no-store'
        });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        if (!data || !data.ok) return;

        // Detect newly ingested screenshot and refresh either save or stateless box audit smoothly
        const latest = data.recentScans && data.recentScans[0];
        if (latest && latest.time && latest.time !== this.lastKnownScanTime) {
          const hadPrev = this.lastKnownScanTime !== null;
          this.lastKnownScanTime = latest.time;
          if (hadPrev && latest.saveUpdated && window.app?.serverSync) {
            window.app.serverSync.pull({ silent: true });
          }
          if (hadPrev && latest.screenType === 'container' && window.app?.boxAudit) {
            window.app.boxAudit.loadList(latest.auditId || '');
          }
        }

        this.watcherState = data;
        this.renderWatcherPanel(data);
      } catch (_) {
        if (this.watcherStatusPill) {
          this.watcherStatusPill.textContent = '未连接后端';
          this.watcherStatusPill.style.color = '#94a3b8';
        }
      }
    }

    renderWatcherPanel(state) {
      if (!state) return;

      if (this.watcherStatusPill) {
        if (state.online) {
          this.watcherStatusPill.textContent = state.status === 'scanning'
            ? `${state.host || 'DELTA'} 扫描中`
            : `${state.host || 'DELTA'} 在线`;
          this.watcherStatusPill.style.background = state.status === 'scanning'
            ? 'rgba(56, 189, 248, 0.14)'
            : 'rgba(52, 211, 153, 0.14)';
          this.watcherStatusPill.style.color = state.status === 'scanning' ? '#38bdf8' : '#34d399';
          this.watcherStatusPill.style.borderColor = state.status === 'scanning'
            ? 'rgba(56, 189, 248, 0.35)'
            : 'rgba(52, 211, 153, 0.35)';
        } else {
          this.watcherStatusPill.textContent = 'DELTA 监听未启动';
          this.watcherStatusPill.style.background = 'rgba(148, 163, 184, 0.12)';
          this.watcherStatusPill.style.color = '#94a3b8';
          this.watcherStatusPill.style.borderColor = 'rgba(148, 163, 184, 0.25)';
        }
      }

      if (this.watcherAutoToggle) {
        this.watcherAutoToggle.checked = !!state.autoWatch;
      }

      if (this.watcherScanAllBtn) {
        this.watcherScanAllBtn.disabled = !state.online || state.status === 'scanning';
      }
      if (this.watcherScanNewBtn) {
        this.watcherScanNewBtn.disabled = !state.online || state.status === 'scanning';
      }

      if (this.watcherProgressText) {
        if (state.status === 'scanning' && state.progress) {
          const p = state.progress;
          this.watcherProgressText.textContent = p.total > 0
            ? `正在识图 ${p.current}/${p.total}：${p.file || ''}`
            : (p.file || '准备扫描...');
          this.watcherProgressText.style.color = '#38bdf8';
        } else if (state.pendingScan) {
          this.watcherProgressText.textContent = '已下发扫描指令，等待 DELTA 响应...';
          this.watcherProgressText.style.color = '#cbb27c';
        } else {
          this.watcherProgressText.textContent = '';
        }
      }

      if (this.watcherDirList) {
        const dirs = state.directories || [];
        if (dirs.length === 0) {
          this.watcherDirList.innerHTML = `<div class="watcher-empty">尚未配置截图目录</div>`;
        } else {
          this.watcherDirList.innerHTML = dirs.map((d, idx) => {
            let countTag = '';
            if (state.online) {
              if (d.exists === false) {
                countTag = `<span class="watcher-dir-meta is-missing">目录尚未创建</span>`;
              } else if (typeof d.count === 'number') {
                countTag = `<span class="watcher-dir-meta">${d.count} 张</span>`;
              }
            }
            return `
              <div class="watcher-dir-item ${d.enabled ? '' : 'is-disabled'}">
                <label class="watcher-dir-check">
                  <input type="checkbox" data-dir-toggle="${idx}" ${d.enabled ? 'checked' : ''}>
                  <div class="watcher-dir-info">
                    <div class="watcher-dir-top">
                      <span class="watcher-dir-label">${this.escapeHtml(d.label || '截图目录')}</span>
                      ${d.fixed ? '<span class="watcher-fixed-tag">固定</span>' : ''}
                      ${countTag}
                    </div>
                    <div class="watcher-dir-path" title="${this.escapeHtml(d.path)}">${this.escapeHtml(d.path)}</div>
                  </div>
                </label>
                ${d.fixed ? '' : `<button type="button" class="watcher-dir-del" data-dir-del="${idx}" title="移除目录">&times;</button>`}
              </div>
            `;
          }).join('');

          this.watcherDirList.querySelectorAll('[data-dir-toggle]').forEach((chk) => {
            chk.addEventListener('change', () => {
              const i = parseInt(chk.dataset.dirToggle, 10);
              const nextDirs = (this.watcherState?.directories || []).map((x, idx) => ({
                id: x.id, label: x.label, path: x.path, fixed: x.fixed,
                enabled: idx === i ? chk.checked : x.enabled
              }));
              this.saveWatcherConfig({ directories: nextDirs });
            });
          });

          this.watcherDirList.querySelectorAll('[data-dir-del]').forEach((btn) => {
            btn.addEventListener('click', () => {
              const i = parseInt(btn.dataset.dirDel, 10);
              const nextDirs = (this.watcherState?.directories || [])
                .filter((_, idx) => idx !== i)
                .map((x) => ({ id: x.id, label: x.label, path: x.path, fixed: x.fixed, enabled: x.enabled }));
              this.saveWatcherConfig({ directories: nextDirs });
            });
          });
        }
      }

      if (this.watcherRecentList) {
        const scans = state.recentScans || [];
        if (scans.length === 0) {
          this.watcherRecentList.style.display = 'none';
        } else {
          this.watcherRecentList.style.display = 'block';
          const rows = scans.slice(0, 5).map((s) => {
            const tm = s.time ? new Date(s.time).toLocaleTimeString() : '';
            const details = [];
            let actionHtml = '';
            if (s.screenType === 'hideout' && s.hideoutCount) {
              details.push(`藏身处 · ${s.hideoutCount} 设施`);
            } else if (s.screenType === 'container') {
              const t = s.auditTotals || {};
              const clearable = (t.sellTraderCount || 0) + (t.sellFleaCount || 0) + (t.excessCount || 0);
              details.push(`${s.containerName || '容器'} · 识别 ${t.recognizedItems || s.containerPieces || 0} 件 · 可清 ${clearable} 件`);
              if (s.auditId) {
                actionHtml = `<button type="button" class="watcher-audit-link" data-open-audit="${this.escapeHtml(s.auditId)}">清仓图 →</button>`;
              }
            } else {
              if (s.trader) details.push(s.trader);
              if (s.activeCount) details.push(`进行中 ${s.activeCount}`);
              if (s.completedCount) details.push(`已完成 ${s.completedCount}`);
              if (s.matchedItems && s.matchedItems.length) details.push(`物品 ${s.matchedItems.length}`);
            }
            if (details.length === 0) details.push(s.screenType || '已识别');
            return `
              <div class="watcher-recent-row">
                <span class="watcher-recent-file" title="${this.escapeHtml(s.file)}">${this.escapeHtml(s.file)}</span>
                <span class="watcher-recent-meta">${this.escapeHtml(details.join(' · '))}</span>
                ${actionHtml}
                <span class="watcher-recent-time">${tm}</span>
              </div>
            `;
          }).join('');
          this.watcherRecentList.innerHTML = `<div class="watcher-recent-head">最近自动识图</div>${rows}`;
          this.watcherRecentList.querySelectorAll('[data-open-audit]').forEach((btn) => {
            btn.addEventListener('click', () => {
              const aid = btn.dataset.openAudit;
              this.close();
              if (window.app) {
                window.app.switchTab('view-collection');
                window.app.collectionViewer?.setSubview('audit');
                window.app.boxAudit?.loadList(aid);
              }
            });
          });
        }
      }
    }

    async saveWatcherConfig(patch) {
      try {
        const res = await fetch('./api/watcher/config', {
          method: 'POST',
          headers: this.getAuthHeaders(),
          body: JSON.stringify(patch)
        });
        const data = await res.json();
        if (res.ok && data.ok) {
          this.watcherState = data;
          this.renderWatcherPanel(data);
        }
      } catch (err) {
        console.warn('Failed to save watcher config:', err);
      }
    }

    addDirectoryFromInput() {
      if (!this.watcherAddInput) return;
      let raw = this.watcherAddInput.value.trim().replace(/^["']|["']$/g, '');
      if (!raw) return;

      const desktopBase = (this.watcherState?.desktopBase || 'C:\\Users\\ASUS\\Desktop').replace(/[\\/]+$/, '');
      let fullPath = raw;
      let label = '';

      // If user typed a relative folder name (no drive letter & no leading slash), expand under DELTA Desktop
      if (!/^[a-zA-Z]:[\\/]/.test(raw) && !raw.startsWith('\\\\') && !raw.startsWith('/')) {
        const cleanSub = raw.replace(/^[\\/]+/, '').replace(/\//g, '\\');
        fullPath = `${desktopBase}\\${cleanSub}`;
        label = `桌面 · ${cleanSub}`;
      } else {
        const parts = raw.replace(/[\\/]+$/, '').split(/[\\/]/);
        label = parts[parts.length - 1] || '自定义目录';
      }

      const existing = (this.watcherState?.directories || []).map((x) => ({
        id: x.id, label: x.label, path: x.path, fixed: x.fixed, enabled: x.enabled
      }));
      existing.push({
        label,
        path: fullPath,
        enabled: true,
        fixed: false
      });

      this.watcherAddInput.value = '';
      this.saveWatcherConfig({ directories: existing });
    }

    async triggerScan(scope = 'all') {
      try {
        const mode = window.TarkovStore ? window.TarkovStore.getActiveMode() : 'pve';
        const res = await fetch('./api/watcher/scan', {
          method: 'POST',
          headers: this.getAuthHeaders(),
          body: JSON.stringify({ scope, mode })
        });
        const data = await res.json();
        if (res.ok && data.ok && data.status) {
          this.watcherState = data.status;
          this.renderWatcherPanel(data.status);
        }
      } catch (err) {
        if (this.watcherProgressText) {
          this.watcherProgressText.textContent = `触发扫描失败：${err.message}`;
          this.watcherProgressText.style.color = '#f87171';
        }
      }
    }

    escapeHtml(str) {
      return String(str || '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
    }

    processFile(file) {
      const reader = new FileReader();
      reader.onload = async (e) => {
        const dataUrl = e.target.result;
        const compressed = await this.compressDataUrl(dataUrl, file.size || 0);
        this.sendToOCR(compressed);
      };
      reader.readAsDataURL(file);
    }

    compressDataUrl(dataUrl, rawSize) {
      // Compress large PNGs (e.g. PixPin 2K/4K screenshots > 1.2 MB) to crisp JPEG before upload
      if (rawSize > 0 && rawSize < 1200000 && dataUrl.startsWith('data:image/jpeg')) {
        return Promise.resolve(dataUrl);
      }
      return new Promise((resolve) => {
        const img = new Image();
        img.onload = () => {
          try {
            const maxSide = 2560;
            let w = img.naturalWidth || img.width;
            let h = img.naturalHeight || img.height;
            if (w > maxSide || h > maxSide) {
              const ratio = Math.min(maxSide / w, maxSide / h);
              w = Math.round(w * ratio);
              h = Math.round(h * ratio);
            }
            const canvas = document.createElement('canvas');
            canvas.width = w;
            canvas.height = h;
            const ctx = canvas.getContext('2d');
            ctx.drawImage(img, 0, 0, w, h);
            const jpeg = canvas.toDataURL('image/jpeg', 0.88);
            resolve(jpeg.length < dataUrl.length ? jpeg : dataUrl);
          } catch (_) {
            resolve(dataUrl);
          }
        };
        img.onerror = () => resolve(dataUrl);
        img.src = dataUrl;
      });
    }

    async sendToOCR(base64Image) {
      if (!this.loadingEl || !this.resultsEl) return;
      this.loadingEl.style.display = 'block';
      this.resultsEl.style.display = 'none';
      this.resultsEl.innerHTML = '';

      try {
        const mode = window.TarkovStore ? window.TarkovStore.getActiveMode() : 'pve';
        const res = await fetch('./api/scanner/recognize', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ image: base64Image, mode })
        });

        const json = await res.json();
        this.loadingEl.style.display = 'none';

        if (json.code === 0 && json.data) {
          if (json.data.screen_type === 'container' && json.data.audit) {
            this.close();
            if (window.app) {
              window.app.switchTab('view-collection');
              window.app.collectionViewer?.setSubview('audit');
              window.app.boxAudit?.showAuditFromResult(json.data.audit);
            }
            return;
          }
          this.currentMatches = json.data;
          this.renderResults(json.data, base64Image);
        } else {
          this.resultsEl.style.display = 'block';
          this.resultsEl.innerHTML = `
            <div style="color:#f87171;text-align:center;padding:14px;font-size:13px;">
              识别失败: ${this.escapeHtml(json.error || '未识别到有效文字')}
            </div>
          `;
        }
      } catch (err) {
        this.loadingEl.style.display = 'none';
        this.resultsEl.style.display = 'block';
        this.resultsEl.innerHTML = `
          <div style="color:#f87171;text-align:center;padding:14px;font-size:13px;">
            请求 OCR 服务失败 (${this.escapeHtml(err.message)})
          </div>
        `;
      }
    }

    renderResults(data, previewSrc) {
      const { full_text, matched_items, matched_tasks } = data;
      this.resultsEl.style.display = 'block';

      let tasksHtml = '';
      if (matched_tasks && matched_tasks.length > 0) {
        const taskCards = matched_tasks.map(t => {
          const isDone = window.app?.taskViewer?.isTaskCompleted(t.id);
          return `
            <div class="scanner-match-card" style="border-left: 3px solid ${isDone ? '#34d399' : '#cbb27c'};">
              <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
                <div style="display:flex;align-items:center;gap:8px;min-width:0;">
                  <img src="${t.trader_avatar}" style="width:22px;height:22px;border-radius:50%;" onerror="this.style.display='none'">
                  <strong style="color:#f1f5f9;font-size:13.5px;">${this.escapeHtml(t.title)}</strong>
                  <span class="badge-tag badge-level">${this.escapeHtml(t.trader)}</span>
                  <span class="badge-tag badge-level">${this.escapeHtml(t.level || 'Lv.1')}</span>
                  ${t.is_kappa ? '<span class="badge-tag badge-kappa">Kappa</span>' : ''}
                </div>
                <label style="display:flex;align-items:center;gap:6px;font-size:12.5px;cursor:pointer;color:${isDone ? '#34d399' : '#cbd5e1'};flex-shrink:0;">
                  <input type="checkbox" class="scanner-task-check" data-task-id="${t.id}" ${isDone ? 'checked' : ''}>
                  ${isDone ? '已完成' : '标记完成'}
                </label>
              </div>
              <div style="font-size:12px;color:#94a3b8;margin-top:4px;">
                ${this.escapeHtml(t.objectives?.[0] || '目标已定位')}
              </div>
            </div>
          `;
        }).join('');

        tasksHtml = `
          <div style="margin-top:14px;">
            <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px;">
              <div style="font-weight:600;color:#cbd5e1;font-size:13px;">匹配到任务 (${matched_tasks.length})</div>
              <button type="button" id="scanner-batch-complete-btn" class="btn-primary" style="padding:5px 11px;font-size:12px;">
                批量标记已完成
              </button>
            </div>
            <div style="display:flex;flex-direction:column;gap:8px;">${taskCards}</div>
          </div>
        `;
      }

      let itemsHtml = '';
      if (matched_items && matched_items.length > 0) {
        const itemCards = matched_items.map(it => {
          const sourcesHtml = (it.sources || []).map(s => `
            <span class="mat-source-tag">${this.escapeHtml(s.title)} ${this.escapeHtml(s.sub || '')} ×${s.needed}</span>
          `).join('');
          const g = it.guide;
          const fmtR = (v) => (!v || v <= 0) ? '—' : (v >= 10000 ? `${(v / 1000).toFixed(1)}k ₽` : `${v.toLocaleString()} ₽`);
          const priceLine = g
            ? `<div style="font-size:11.5px;color:#cbd5e1;margin-top:4px;display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
                 <span style="color:#c4b5fd;">${g.noFlea ? '禁跳蚤' : `跳蚤 ${fmtR(g.flea)}`}</span>
                 ${g.trader ? `<span style="color:#6ee7b7;">${this.escapeHtml(g.trader.name)} ${fmtR(g.trader.price)}</span>` : ''}
                 ${g.barters > 0 ? `<span class="ac-chip is-barter">兑换×${g.barters}</span>` : ''}
                 ${g.crafts > 0 ? `<span class="ac-chip is-craft">制造×${g.crafts}</span>` : ''}
               </div>`
            : '';

          return `
            <div class="scanner-match-card" style="border-left: 3px solid #38bdf8;">
              <div style="display:flex;align-items:center;gap:12px;">
                <div class="req-item-thumb">
                  <img src="${it.icon}" alt="${this.escapeHtml(it.name)}" onerror="this.src='./favicon.ico'">
                </div>
                <div style="flex:1;min-width:0;">
                  <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;justify-content:space-between;">
                    <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                      <strong style="color:#f1f5f9;font-size:13.5px;">${this.escapeHtml(it.name)}</strong>
                      <span style="font-size:12px;font-weight:600;color:${it.requires_fir ? '#f87171' : '#34d399'};">
                        ${it.requires_fir ? '需战局带出 (FIR)' : '可跳蚤购买'}
                      </span>
                      <span style="font-size:12px;color:#94a3b8;">共需 ${it.total_need} 件</span>
                    </div>
                    <button type="button" class="audit-detail-btn" data-scanner-item-id="${this.escapeHtml(it.id)}" data-scanner-item-name="${this.escapeHtml(it.name)}">全部渠道 →</button>
                  </div>
                  ${priceLine}
                  <div class="mat-source-tags" style="margin-top:6px;">${sourcesHtml}</div>
                </div>
              </div>
            </div>
          `;
        }).join('');

        itemsHtml = `
          <div style="margin-top:14px;">
            <div style="font-weight:600;color:#cbd5e1;font-size:13px;margin-bottom:8px;">匹配到必留物品 (${matched_items.length})</div>
            <div style="display:flex;flex-direction:column;gap:8px;">${itemCards}</div>
          </div>
        `;
      }

      let emptyHtml = '';
      if ((!matched_tasks || matched_tasks.length === 0) && (!matched_items || matched_items.length === 0)) {
        emptyHtml = `
          <div style="text-align:center;padding:14px;color:#94a3b8;background:var(--bg-recessed);border-radius:8px;margin-top:12px;font-size:12.5px;">
            <div>已识别画面文字，但未命中特定任务或必留物品。</div>
            <div style="font-size:11.5px;color:#64748b;margin-top:6px;word-break:break-all;">
              ${this.escapeHtml(full_text || '无文本')}
            </div>
          </div>
        `;
      }

      this.resultsEl.innerHTML = `
        <div style="display:flex;gap:12px;align-items:flex-start;background:var(--bg-recessed);padding:10px;border-radius:8px;border:1px solid var(--border);">
          <img src="${previewSrc}" style="max-width:130px;max-height:84px;object-fit:contain;border-radius:5px;border:1px solid var(--border);">
          <div style="flex:1;font-size:12px;color:#94a3b8;">
            <div style="color:#34d399;font-weight:600;margin-bottom:4px;">截图解析完成</div>
            <div>${this.escapeHtml((full_text || '').slice(0, 120))}${(full_text || '').length > 120 ? '...' : ''}</div>
          </div>
        </div>
        ${tasksHtml}
        ${itemsHtml}
        ${emptyHtml}
      `;

      const batchBtn = document.getElementById('scanner-batch-complete-btn');
      if (batchBtn && matched_tasks && matched_tasks.length > 0) {
        batchBtn.addEventListener('click', () => {
          const checks = this.resultsEl.querySelectorAll('.scanner-task-check');
          let count = 0;
          checks.forEach(chk => {
            const taskId = chk.dataset.taskId;
            if (taskId && window.app?.taskViewer) {
              window.app.taskViewer.progress.completed[taskId] = true;
              chk.checked = true;
              count++;
            }
          });

          if (window.app?.taskViewer) {
            window.app.taskViewer.saveProgress();
            window.app.taskViewer.render();
          }
          if (window.app?.collectionViewer) {
            window.app.collectionViewer.refresh();
          }

          batchBtn.textContent = `已勾选 ${count} 个任务`;
          batchBtn.classList.add('is-done-action');
        });
      }

      this.resultsEl.querySelectorAll('[data-scanner-item-id]').forEach((btn) => {
        btn.addEventListener('click', () => {
          if (window.ItemDetailModal) {
            window.ItemDetailModal.open(btn.dataset.scannerItemId, btn.dataset.scannerItemName || '');
          }
        });
      });

      this.resultsEl.querySelectorAll('.scanner-task-check').forEach(chk => {
        chk.addEventListener('change', () => {
          const taskId = chk.dataset.taskId;
          if (taskId && window.app?.taskViewer) {
            window.app.taskViewer.progress.completed[taskId] = chk.checked;
            window.app.taskViewer.saveProgress();
            window.app.taskViewer.render();
            if (window.app?.collectionViewer) window.app.collectionViewer.refresh();
          }
        });
      });
    }
  }

  window.ScannerController = ScannerController;
})();
