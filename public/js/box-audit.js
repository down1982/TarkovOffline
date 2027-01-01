/**
 * TarkovOffline - Stateless Container Box Audit & Global Item Channel Inspector
 * Powered by tarkov-guide-e039 live three-mode pricing, barters, crafts, tasks & hideout data.
 */
(function () {
  'use strict';

  function esc(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function fmtRub(val) {
    if (val == null || val <= 0) return '—';
    const n = Math.round(Number(val));
    if (n >= 1000000) return `${(n / 1000000).toFixed(2)}M ₽`;
    if (n >= 10000) return `${(n / 1000).toFixed(1)}k ₽`;
    return `${n.toLocaleString('en-US')} ₽`;
  }

  function fmtDuration(sec) {
    const s = Math.max(0, Number(sec) || 0);
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    if (h > 0 && m > 0) return `${h}h ${m}m`;
    if (h > 0) return `${h}h`;
    return `${Math.max(1, m)}m`;
  }

  function fmtTimeShort(iso) {
    if (!iso) return '';
    try {
      const d = new Date(iso);
      return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    } catch (_) {
      return '';
    }
  }

  function getAuthHeaders(withJson = false) {
    const headers = {};
    if (withJson) headers['Content-Type'] = 'application/json';
    const token = localStorage.getItem('tarkov_offline_server_sync_token') || '';
    if (token) headers['X-Sync-Token'] = token;
    return headers;
  }

  function getActiveMode() {
    return window.TarkovStore ? window.TarkovStore.getActiveMode() : 'pve';
  }

  const VERDICT_META = {
    sell_trader: { label: '直卖商人', short: '卖', cls: 'v-trader' },
    sell_flea: { label: '留跳蚤', short: '蚤', cls: 'v-flea' },
    excess: { label: '超额可清', short: '余', cls: 'v-excess' },
    keep_kappa: { label: 'Kappa 必留', short: 'K', cls: 'v-kappa' },
    keep_need: { label: '任务/藏身处', short: '留', cls: 'v-keep' },
    unknown: { label: '特殊/未收录', short: '?', cls: 'v-unknown' }
  };

  /* ------------------------------------------------------------------------
     1. Native <dialog closedby="any"> Global Item Usage & Price Inspector
     ------------------------------------------------------------------------ */
  class ItemDetailModal {
    constructor() {
      this.dialog = document.getElementById('item-detail-dialog');
      this.titleEl = document.getElementById('item-detail-title');
      this.subEl = document.getElementById('item-detail-sub');
      this.iconEl = document.getElementById('item-detail-icon');
      this.bodyEl = document.getElementById('item-detail-body');
      this.closeBtn = document.getElementById('item-detail-close');

      this.bindEvents();
    }

    bindEvents() {
      if (!this.dialog) return;
      if (this.closeBtn) {
        this.closeBtn.addEventListener('click', () => this.dialog.close('close'));
      }
      this.dialog.addEventListener('close', () => {
        this.dialog.returnValue = '';
      });

      // Fallback light-dismiss for browsers without native dialog closedby="any"
      if (!('closedBy' in HTMLDialogElement.prototype)) {
        const outside = (e) => {
          const r = this.dialog.getBoundingClientRect();
          return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
        };
        let pressedOutside = false;
        this.dialog.addEventListener('pointerdown', (e) => {
          pressedOutside = outside(e);
        });
        this.dialog.addEventListener('pointerup', (e) => {
          if (pressedOutside && outside(e)) this.dialog.close('backdrop');
        });
      }
    }

    async open(itemId, fallbackName = '') {
      if (!this.dialog || !itemId) return;
      const mode = getActiveMode();
      this.titleEl.textContent = fallbackName || '加载物品行情与用途...';
      this.subEl.textContent = `${mode.toUpperCase()} · tarkov-guide 底座`;
      this.iconEl.src = `./api/item-icon/${encodeURIComponent(itemId)}.webp`;
      this.iconEl.style.display = 'block';
      this.bodyEl.innerHTML = `<div class="item-modal-loading">正在从 tarkov-guide 聚合跳蚤行情、商人价、任务、藏身处、兑换与制造渠道...</div>`;

      if (!this.dialog.open) {
        this.dialog.showModal();
      }

      try {
        const res = await fetch(`./api/guide/item/${encodeURIComponent(itemId)}?mode=${encodeURIComponent(mode)}`, {
          headers: getAuthHeaders(false),
          cache: 'no-store'
        });
        const data = await res.json();
        if (!res.ok || !data.ok || !data.item) {
          throw new Error(data.error || `HTTP ${res.status}`);
        }
        this.renderItem(data.item, data.guideMeta);
      } catch (err) {
        this.bodyEl.innerHTML = `<div class="item-modal-error">加载失败：${esc(err.message)}</div>`;
      }
    }

    renderItem(it, guideMeta) {
      const p = it.pricing || {};
      const n = it.needs || {};
      const ch = it.channels || {};
      const modeLabel = (it.mode || 'pve').toUpperCase();

      this.titleEl.textContent = it.name || it.id;
      const subParts = [modeLabel];
      if (it.short) subParts.push(`短名: ${it.short}`);
      subParts.push(`${it.slots || 1} 格`);
      if (guideMeta && guideMeta.syncedAt) subParts.push(`行情同步 ${fmtTimeShort(guideMeta.syncedAt)}`);
      this.subEl.textContent = subParts.join(' · ');

      const fleaText = p.noFlea
        ? '禁跳蚤'
        : p.flea
          ? `${fmtRub(p.flea)}`
          : '暂无数据';
      const fleaSub = (!p.noFlea && p.fleaPerSlot) ? `${fmtRub(p.fleaPerSlot)}/格` : (p.noFlea ? '无法上架' : '—');
      const traderText = p.trader ? `${fmtRub(p.trader.price)}` : '—';
      const traderSub = p.trader ? `${p.trader.name} · ${fmtRub(p.traderPerSlot)}/格` : '不可直卖';
      const ratioTag = p.fleaRatio ? `跳蚤/商人 ${p.fleaRatio}x` : '';

      // 1. Collector / Tasks / Hideout / Keys
      const reqRows = [];
      (ch.collector || []).forEach((u) => {
        reqRows.push(`
          <div class="im-row ${u.done ? 'is-done' : ''}">
            <div class="im-row-main">
              <span class="im-tag tag-kappa">Kappa</span>
              <span class="im-row-name">${esc(u.name || '收藏家')}</span>
              <span class="im-tag tag-fir">FIR</span>
            </div>
            <span class="im-row-qty">${u.done ? '已完成' : `×${u.count}`}</span>
          </div>
        `);
      });
      (ch.tasks || []).forEach((u) => {
        reqRows.push(`
          <div class="im-row ${u.done ? 'is-done' : ''}">
            <div class="im-row-main">
              <span class="im-tag tag-task">任务</span>
              <span class="im-row-name">${esc(u.name)}</span>
              ${u.trader ? `<span class="im-row-meta">${esc(u.trader)}${u.level ? ` · Lv.${u.level}` : ''}</span>` : ''}
              ${u.fir ? '<span class="im-tag tag-fir">FIR</span>' : ''}
              ${u.optionalChoice ? `<span class="im-tag tag-opt">可选替代 (${u.choices}选)</span>` : ''}
            </div>
            <span class="im-row-qty">${u.done ? '已完成' : `×${u.count}`}</span>
          </div>
        `);
      });
      (ch.hideout || []).forEach((u) => {
        reqRows.push(`
          <div class="im-row ${u.done ? 'is-done' : ''}">
            <div class="im-row-main">
              <span class="im-tag tag-hideout">藏身处</span>
              <span class="im-row-name">${esc(u.name)} Lv.${u.level}</span>
              <span class="im-row-meta">当前 Lv.${u.currentLevel || 0}</span>
              ${u.fir ? '<span class="im-tag tag-fir">FIR</span>' : ''}
            </div>
            <span class="im-row-qty">${u.done ? '已建成' : `×${u.count}`}</span>
          </div>
        `);
      });
      (ch.keys || []).forEach((u) => {
        reqRows.push(`
          <div class="im-row ${u.done ? 'is-done' : ''}">
            <div class="im-row-main">
              <span class="im-tag tag-task">任务钥匙</span>
              <span class="im-row-name">${esc(u.name)}</span>
              ${u.trader ? `<span class="im-row-meta">${esc(u.trader)}</span>` : ''}
            </div>
            <span class="im-row-qty">${u.done ? '已完成' : '需保留'}</span>
          </div>
        `);
      });

      // 2. Barters (using this item as input)
      const barterRows = (ch.barters || []).map((b) => {
        const mats = (b.inputs || []).map((x) => `${esc(x.name)}×${x.count}`).join(' + ');
        return `
          <div class="im-recipe-row">
            <div class="im-recipe-top">
              <div class="im-row-main">
                <span class="im-tag tag-barter">${esc(b.trader)} LL${b.level}</span>
                <strong class="im-row-name">→ ${esc(b.outName)}${b.outCount > 1 ? ` ×${b.outCount}` : ''}</strong>
              </div>
              <span class="im-recipe-val">${b.outValue > 0 ? `估值 ${fmtRub(b.outValue)}` : ''}</span>
            </div>
            <div class="im-recipe-mats">配方：${mats}</div>
          </div>
        `;
      }).join('');

      // 3. Crafts (using this item as input)
      const craftRows = (ch.crafts || []).map((c) => {
        const mats = (c.inputs || []).map((x) => `${esc(x.name)}×${x.count}`).join(' + ');
        return `
          <div class="im-recipe-row">
            <div class="im-recipe-top">
              <div class="im-row-main">
                <span class="im-tag tag-craft">${esc(c.station)} Lv.${c.level}</span>
                <strong class="im-row-name">→ ${esc(c.outName)}${c.outCount > 1 ? ` ×${c.outCount}` : ''}</strong>
              </div>
              <span class="im-recipe-val">${fmtDuration(c.sec)}${c.outValue > 0 ? ` · 估值 ${fmtRub(c.outValue)}` : ''}</span>
            </div>
            <div class="im-recipe-mats">材料：${mats}</div>
          </div>
        `;
      }).join('');

      // 4. Obtainable via Hideout Craft (produces FIR!)
      const craftOutHtml = (ch.craftOutputs && ch.craftOutputs.length > 0)
        ? `
          <div class="im-fir-craft-banner">
            <strong>可自造获取 FIR：</strong>
            ${ch.craftOutputs.map((c) => `${esc(c.station)} Lv.${c.level}（${fmtDuration(c.sec)}，产出 ×${c.outCount}）`).join(' / ')}
          </div>
        `
        : '';

      this.bodyEl.innerHTML = `
        <div class="im-pricing-grid">
          <div class="im-price-card ${p.isFleaPremium ? 'is-best' : ''}">
            <div class="im-price-label">跳蚤市场 (${modeLabel})</div>
            <div class="im-price-val is-violet">${fleaText}</div>
            <div class="im-price-sub">${fleaSub}</div>
          </div>
          <div class="im-price-card ${p.sellChannel === 'trader' ? 'is-best' : ''}">
            <div class="im-price-label">最高商人收购</div>
            <div class="im-price-val is-emerald">${traderText}</div>
            <div class="im-price-sub">${esc(traderSub)}</div>
          </div>
          <div class="im-price-card">
            <div class="im-price-label">当前剩余必留</div>
            <div class="im-price-val ${n.remainingTotal > 0 ? 'is-rose' : 'is-muted'}">${n.remainingTotal > 0 ? `${n.remainingTotal} 件` : '0 件（无刚需）'}</div>
            <div class="im-price-sub">${n.remainingFir > 0 ? `其中 FIR ${n.remainingFir} 件` : (n.allNeedsDone ? '已完成全部任务/设施需求' : '无任务/藏身处刚需')}</div>
          </div>
        </div>

        <div class="im-advice-bar">
          <span>${esc(p.sellNote || '暂无价格建议')}</span>
          ${ratioTag ? `<span class="im-ratio-pill">${ratioTag}</span>` : ''}
        </div>

        ${craftOutHtml}

        <div class="im-section">
          <div class="im-section-head">
            <span>任务 · 藏身处 · 收藏家消耗</span>
            <span class="im-section-count">${reqRows.length} 项</span>
          </div>
          <div class="im-list">
            ${reqRows.length ? reqRows.join('') : '<div class="im-empty">当前模式无任务或藏身处升级消耗</div>'}
          </div>
        </div>

        <div class="im-section">
          <div class="im-section-head">
            <span>商人兑换渠道（Barters）</span>
            <span class="im-section-count">${ch.bartersTotal || 0} 个配方</span>
          </div>
          <div class="im-list">
            ${barterRows || '<div class="im-empty">无商人兑换配方使用该物品</div>'}
          </div>
        </div>

        <div class="im-section">
          <div class="im-section-head">
            <span>藏身处制造渠道（Crafts）</span>
            <span class="im-section-count">${ch.craftsTotal || 0} 个配方</span>
          </div>
          <div class="im-list">
            ${craftRows || '<div class="im-empty">无藏身处制造配方使用该物品</div>'}
          </div>
        </div>
      `;
    }
  }

  /* ------------------------------------------------------------------------
     2. Stateless Container Box Audit Controller (Option A)
     ------------------------------------------------------------------------ */
  class BoxAuditController {
    constructor() {
      this.audits = [];
      this.activeAudit = null;
      this.activeFilter = 'all'; // 'all' | 'sell_trader' | 'sell_flea' | 'excess' | 'keep' | 'channels'
      this.highlightedItemId = null;
      this.guideMeta = null;

      this.initElements();
      this.bindEvents();
    }

    initElements() {
      this.viewEl = document.getElementById('collection-audit-view');
      this.guidePillEl = document.getElementById('guide-foundation-pill');
      this.tabsEl = document.getElementById('audit-history-tabs');
      this.uploadBtn = document.getElementById('audit-upload-btn');
      this.fileInput = document.getElementById('audit-file-input');
      this.refreshBtn = document.getElementById('audit-refresh-btn');
      this.loadingEl = document.getElementById('audit-loading');
      this.emptyEl = document.getElementById('audit-empty');
      this.contentEl = document.getElementById('audit-content');

      this.statTraderEl = document.getElementById('audit-stat-trader');
      this.statFleaEl = document.getElementById('audit-stat-flea');
      this.statExcessEl = document.getElementById('audit-stat-excess');
      this.statKeepEl = document.getElementById('audit-stat-keep');
      this.filterBtns = document.querySelectorAll('[data-audit-filter]');

      this.stageHeadEl = document.getElementById('audit-stage-head');
      this.stageWrapEl = document.getElementById('audit-grid-stage');
      this.hoverInfoEl = document.getElementById('audit-hover-info');
      this.listEl = document.getElementById('audit-items-list');
    }

    bindEvents() {
      if (this.uploadBtn && this.fileInput) {
        this.uploadBtn.addEventListener('click', () => this.fileInput.click());
        this.fileInput.addEventListener('change', (e) => {
          const file = e.target.files && e.target.files[0];
          if (file) {
            this.analyzeUploadedFile(file);
            this.fileInput.value = '';
          }
        });
      }
      if (this.refreshBtn) {
        this.refreshBtn.addEventListener('click', () => this.loadList(this.activeAudit?.auditId || ''));
      }
      if (this.filterBtns) {
        this.filterBtns.forEach((btn) => {
          btn.addEventListener('click', () => {
            this.filterBtns.forEach((b) => b.classList.remove('is-active'));
            btn.classList.add('is-active');
            this.activeFilter = btn.dataset.auditFilter || 'all';
            this.renderActiveAudit();
          });
        });
      }
    }

    updateGuidePill(meta) {
      if (!this.guidePillEl || !meta) return;
      this.guideMeta = meta;
      if (meta.connected) {
        const tm = meta.syncedAt ? fmtTimeShort(meta.syncedAt) : '';
        this.guidePillEl.textContent = `Guide ${meta.gameVersion || '1.4'} 底座${tm ? ` · 行情 ${tm}` : ''}`;
        this.guidePillEl.classList.add('is-live');
      } else {
        this.guidePillEl.textContent = 'Guide 底座未连接';
        this.guidePillEl.classList.remove('is-live');
      }
    }

    async loadList(targetAuditId = '') {
      const mode = getActiveMode();
      try {
        const q = new URLSearchParams({ mode });
        if (targetAuditId) q.set('id', targetAuditId);
        const res = await fetch(`./api/audit/list?${q.toString()}`, {
          headers: getAuthHeaders(false),
          cache: 'no-store'
        });
        if (!res.ok) return;
        const data = await res.json();
        if (!data.ok) return;
        this.updateGuidePill(data.guideMeta);
        this.audits = data.audits || [];
        this.activeAudit = data.active || null;
        this.renderHistoryTabs();
        this.renderActiveAudit();
      } catch (err) {
        console.warn('Failed to load box audits:', err);
      }
    }

    async showAuditFromResult(auditObj) {
      if (!auditObj) return;
      this.activeAudit = auditObj;
      await this.loadList(auditObj.auditId || '');
    }

    async analyzeUploadedFile(file) {
      if (!this.loadingEl) return;
      this.loadingEl.style.display = 'flex';
      try {
        const dataUrl = await new Promise((resolve, reject) => {
          const r = new FileReader();
          r.onload = (ev) => resolve(ev.target.result);
          r.onerror = () => reject(new Error('读取图片失败'));
          r.readAsDataURL(file);
        });
        const mode = getActiveMode();
        const res = await fetch('./api/audit/analyze', {
          method: 'POST',
          headers: getAuthHeaders(true),
          body: JSON.stringify({ image: dataUrl, filename: file.name || 'upload.png', mode })
        });
        const json = await res.json();
        if (!res.ok || !json.ok) {
          throw new Error(json.error || `HTTP ${res.status}`);
        }
        await this.loadList(json.auditId);
      } catch (err) {
        if (this.hoverInfoEl) {
          this.hoverInfoEl.innerHTML = `<span style="color:#f87171;">体检失败：${esc(err.message)}</span>`;
        }
      } finally {
        this.loadingEl.style.display = 'none';
      }
    }

    renderHistoryTabs() {
      if (!this.tabsEl) return;
      if (!this.audits.length) {
        this.tabsEl.innerHTML = '';
        return;
      }
      this.tabsEl.innerHTML = this.audits.map((a) => {
        const isAct = this.activeAudit && this.activeAudit.auditId === a.auditId;
        const t = a.totals || {};
        const clearable = (t.sellTraderCount || 0) + (t.sellFleaCount || 0) + (t.excessCount || 0);
        const tm = fmtTimeShort(a.capturedAt);
        return `
          <button type="button" class="audit-tab-chip ${isAct ? 'is-active' : ''}" data-audit-id="${esc(a.auditId)}" title="${esc(a.file || '')}">
            <span class="audit-tab-name">${esc(a.containerName || '容器')}</span>
            <span class="audit-tab-meta">${clearable} 可清${tm ? ` · ${tm}` : ''}</span>
          </button>
        `;
      }).join('');

      this.tabsEl.querySelectorAll('[data-audit-id]').forEach((btn) => {
        btn.addEventListener('click', () => {
          this.loadList(btn.dataset.auditId);
        });
      });
    }

    matchesFilter(verdict, itemObj) {
      const f = this.activeFilter;
      if (f === 'all') return true;
      if (f === 'sell_trader') return verdict === 'sell_trader';
      if (f === 'sell_flea') return verdict === 'sell_flea';
      if (f === 'excess') return verdict === 'excess';
      if (f === 'keep') return verdict === 'keep_kappa' || verdict === 'keep_need';
      if (f === 'channels') return itemObj && ((itemObj.bartersTotal || 0) > 0 || (itemObj.craftsTotal || 0) > 0);
      return true;
    }

    renderActiveAudit() {
      if (!this.emptyEl || !this.contentEl) return;
      const a = this.activeAudit;
      if (!a) {
        this.emptyEl.style.display = 'flex';
        this.contentEl.style.display = 'none';
        return;
      }
      this.emptyEl.style.display = 'none';
      this.contentEl.style.display = 'block';

      const t = a.totals || {};
      if (this.statTraderEl) {
        this.statTraderEl.innerHTML = `${t.sellTraderCount || 0} <small>件 · ${fmtRub(t.estTraderRub)}</small>`;
      }
      if (this.statFleaEl) {
        this.statFleaEl.innerHTML = `${t.sellFleaCount || 0} <small>件 · ${fmtRub(t.estFleaRub)}</small>`;
      }
      if (this.statExcessEl) {
        this.statExcessEl.innerHTML = `${t.excessCount || 0} <small>件 · 腾 ${t.freeableCells || 0} 格</small>`;
      }
      if (this.statKeepEl) {
        this.statKeepEl.innerHTML = `${t.keepCount || 0} <small>件 · 共识别 ${t.recognizedItems || 0}/${t.totalItems || 0}</small>`;
      }

      const [cols, rows] = a.gridSize || [14, 14];
      if (this.stageHeadEl) {
        this.stageHeadEl.innerHTML = `
          <div class="audit-stage-title">
            <strong>${esc(a.containerName || '容器')}</strong>
            <span>${cols}×${rows} · ${esc(a.file || '')}</span>
          </div>
          <div class="audit-legend">
            <span><i class="lg-dot v-trader"></i>直卖商人</span>
            <span><i class="lg-dot v-flea"></i>留跳蚤</span>
            <span><i class="lg-dot v-excess"></i>超额</span>
            <span><i class="lg-dot v-kappa"></i>Kappa</span>
            <span><i class="lg-dot v-keep"></i>必留</span>
          </div>
        `;
      }

      // Build item lookup for channel filter
      const itemMap = new Map((a.items || []).map((it) => [it.id, it]));

      if (this.stageWrapEl) {
        const slotHtml = (a.slots || []).map((s) => {
          const vm = VERDICT_META[s.verdict] || VERDICT_META.unknown;
          const itemObj = s.itemId ? itemMap.get(s.itemId) : null;
          const match = this.matchesFilter(s.verdict, itemObj);
          const left = (s.c / cols) * 100;
          const top = (s.r / rows) * 100;
          const width = (s.wc / cols) * 100;
          const height = (s.hc / rows) * 100;
          return `
            <button
              type="button"
              class="audit-slot-box ${vm.cls} ${match ? '' : 'is-dimmed'}"
              data-slot-item="${esc(s.itemId || '')}"
              data-slot-name="${esc(s.name || '')}"
              data-slot-reason="${esc(s.reason || '')}"
              style="left:${left.toFixed(4)}%;top:${top.toFixed(4)}%;width:${width.toFixed(4)}%;height:${height.toFixed(4)}%;"
              title="${esc(s.name)} — ${esc(s.reason)}"
            >
              <span class="audit-slot-badge">${vm.short}</span>
            </button>
          `;
        }).join('');

        const imgTag = a.imageUrl
          ? `<img class="audit-grid-img" src="${esc(a.imageUrl)}" alt="${esc(a.containerName)}" decoding="async">`
          : `<div class="audit-grid-fallback"></div>`;

        this.stageWrapEl.innerHTML = `
          <div class="audit-grid-frame" style="aspect-ratio:${cols} / ${rows};">
            ${imgTag}
            <div class="audit-slots-layer">${slotHtml}</div>
          </div>
        `;

        this.stageWrapEl.querySelectorAll('.audit-slot-box').forEach((btn) => {
          btn.addEventListener('mouseenter', () => {
            const iid = btn.dataset.slotItem;
            this.highlightItem(iid);
            if (this.hoverInfoEl) {
              this.hoverInfoEl.innerHTML = `<strong>${esc(btn.dataset.slotName)}</strong><span>${esc(btn.dataset.slotReason)}</span>`;
            }
          });
          btn.addEventListener('mouseleave', () => this.highlightItem(null));
          btn.addEventListener('click', () => {
            const iid = btn.dataset.slotItem;
            if (iid && window.ItemDetailModal) {
              window.ItemDetailModal.open(iid, btn.dataset.slotName);
            }
          });
        });
      }

      if (this.listEl) {
        const filtered = (a.items || []).filter((it) => this.matchesFilter(it.verdict, it));
        if (!filtered.length) {
          this.listEl.innerHTML = `<div class="audit-list-empty">当前筛选条件下无对应物品</div>`;
          return;
        }

        this.listEl.innerHTML = filtered.map((it) => {
          const vm = VERDICT_META[it.verdict] || VERDICT_META.unknown;
          const p = it.pricing || {};
          const n = it.needs || {};
          const qtyText = it.verdict === 'excess'
            ? `箱内 ${it.countInBox} · 留 ${it.keepQty} · 清 ${it.sellableQty}`
            : `箱内 ×${it.countInBox}`;

          const chips = [];
          if (n.remainingCollector > 0) chips.push('<span class="ac-chip is-kappa">Kappa</span>');
          if (n.remainingTask > 0) chips.push(`<span class="ac-chip is-task">任务×${n.remainingTask}</span>`);
          if (n.remainingHideout > 0) chips.push(`<span class="ac-chip is-hideout">藏身处×${n.remainingHideout}</span>`);
          if (it.bartersTotal > 0) chips.push(`<span class="ac-chip is-barter">兑换×${it.bartersTotal}</span>`);
          if (it.craftsTotal > 0) chips.push(`<span class="ac-chip is-craft">制造×${it.craftsTotal}</span>`);
          if (it.hasCraftOutput) chips.push('<span class="ac-chip is-fir-craft">可自造FIR</span>');

          const fleaStr = p.noFlea ? '禁跳蚤' : (p.flea ? `跳蚤 ${fmtRub(p.flea)}` : '跳蚤 —');
          const trStr = p.trader ? `${esc(p.trader.name)} ${fmtRub(p.trader.price)}` : '不可卖商';

          return `
            <div class="audit-item-card ${vm.cls}" data-audit-item-id="${esc(it.id)}">
              <div class="audit-item-left">
                <div class="audit-item-thumb">
                  <img src="${esc(it.icon)}" alt="${esc(it.name)}" loading="lazy" decoding="async" onerror="this.src='./favicon.ico'">
                </div>
                <div class="audit-item-main">
                  <div class="audit-item-title-row">
                    <span class="audit-verdict-pill ${vm.cls}">${vm.label}</span>
                    <strong class="audit-item-name">${esc(it.name)}</strong>
                    <span class="audit-item-qty">${qtyText}</span>
                  </div>
                  <div class="audit-item-prices">
                    <span class="price-flea">${fleaStr}</span>
                    <span class="price-sep">·</span>
                    <span class="price-trader">${trStr}</span>
                  </div>
                  ${chips.length ? `<div class="audit-item-chips">${chips.join('')}</div>` : ''}
                </div>
              </div>
              <button type="button" class="audit-detail-btn" title="查看全部兑换/制造/任务/藏身处渠道">渠道 →</button>
            </div>
          `;
        }).join('');

        this.listEl.querySelectorAll('.audit-item-card').forEach((card) => {
          const iid = card.dataset.auditItemId;
          const name = card.querySelector('.audit-item-name')?.textContent || '';
          card.addEventListener('mouseenter', () => this.highlightItem(iid));
          card.addEventListener('mouseleave', () => this.highlightItem(null));
          card.addEventListener('click', () => {
            if (iid && window.ItemDetailModal) {
              window.ItemDetailModal.open(iid, name);
            }
          });
        });
      }
    }

    highlightItem(itemId) {
      this.highlightedItemId = itemId || null;
      if (this.stageWrapEl) {
        this.stageWrapEl.querySelectorAll('.audit-slot-box').forEach((b) => {
          b.classList.toggle('is-hover-focus', !!itemId && b.dataset.slotItem === itemId);
        });
      }
      if (this.listEl) {
        this.listEl.querySelectorAll('.audit-item-card').forEach((c) => {
          c.classList.toggle('is-hover-focus', !!itemId && c.dataset.auditItemId === itemId);
        });
      }
    }
  }

  window.ItemDetailModalClass = ItemDetailModal;
  window.BoxAuditController = BoxAuditController;
})();
