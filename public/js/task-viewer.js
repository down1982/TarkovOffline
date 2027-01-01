(function () {
  'use strict';

  const CARD_W_COMPACT = 236;
  const CARD_H_COMPACT = 74;
  const CARD_W_DETAIL = 312;
  const CARD_H_DETAIL = 188;

  const OBJ_ICONS = {
    kill: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="7"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4"/></svg>',
    give: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>',
    find: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>',
    visit: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 21s-6-5.2-6-10a6 6 0 1 1 12 0c0 4.8-6 10-6 10z"/><circle cx="12" cy="11" r="2.2"/></svg>',
    mark: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 21V4"/><path d="M5 5h11l-2 4 2 4H5"/></svg>',
    extract: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" y1="12" x2="9" y2="12"/></svg>',
    build: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.1-3.1a5.5 5.5 0 0 1-7.4 7.4l-6.6 6.6a2 2 0 1 1-2.8-2.8l6.6-6.6a5.5 5.5 0 0 1 7.4-7.4z"/></svg>',
    level: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="18 15 12 9 6 15"/></svg>'
  };

  const OBJ_TYPE_MAP = {
    shoot: { label: '击杀', icon: 'kill', cls: 'obj-ico-kill' },
    giveItem: { label: '上交', icon: 'give', cls: 'obj-ico-give' },
    giveQuestItem: { label: '上交', icon: 'give', cls: 'obj-ico-give' },
    sellItem: { label: '出售', icon: 'give', cls: 'obj-ico-give' },
    findItem: { label: '寻找', icon: 'find', cls: 'obj-ico-find' },
    findQuestItem: { label: '寻找', icon: 'find', cls: 'obj-ico-find' },
    visit: { label: '探索', icon: 'visit', cls: 'obj-ico-find' },
    mark: { label: '标记', icon: 'mark', cls: 'obj-ico-mark' },
    plantItem: { label: '放置', icon: 'mark', cls: 'obj-ico-mark' },
    plantQuestItem: { label: '放置', icon: 'mark', cls: 'obj-ico-mark' },
    useItem: { label: '使用', icon: 'mark', cls: 'obj-ico-mark' },
    extract: { label: '撤离', icon: 'extract', cls: 'obj-ico-extract' },
    buildWeapon: { label: '改枪', icon: 'build', cls: 'obj-ico-build' },
    traderLevel: { label: '等级', icon: 'level', cls: 'obj-ico-level' },
    traderStanding: { label: '声望', icon: 'level', cls: 'obj-ico-level' },
    skill: { label: '技能', icon: 'level', cls: 'obj-ico-level' },
    experience: { label: '经验', icon: 'level', cls: 'obj-ico-level' },
    taskStatus: { label: '任务', icon: 'level', cls: 'obj-ico-level' }
  };

  function classifyObjective(text, rawType) {
    if (rawType && OBJ_TYPE_MAP[rawType]) return OBJ_TYPE_MAP[rawType];
    const s = String(text || '');
    if (/消灭|击杀|杀敌|爆头|击中|造成.*伤害|淘汰/.test(s)) return { label: '击杀', icon: 'kill', cls: 'obj-ico-kill' };
    if (/上交|交付|移交|提供|支付/.test(s)) return { label: '上交', icon: 'give', cls: 'obj-ico-give' };
    if (/改装|组装|制造|生产/.test(s)) return { label: '改枪', icon: 'build', cls: 'obj-ico-build' };
    if (/标记|指示器|MS2000|无线电|摄像头|放置|藏匿|安放|埋藏|留置/.test(s)) return { label: '标记', icon: 'mark', cls: 'obj-ico-mark' };
    if (/撤离|幸存/.test(s)) return { label: '撤离', icon: 'extract', cls: 'obj-ico-extract' };
    if (/信任度|等级|技能|声望|达到/.test(s)) return { label: '等级', icon: 'level', cls: 'obj-ico-level' };
    if (/进入|抵达|前往|侦查|调查|探索/.test(s)) return { label: '探索', icon: 'visit', cls: 'obj-ico-find' };
    if (/找到|获取|取得|发现|定位|查看/.test(s)) return { label: '寻找', icon: 'find', cls: 'obj-ico-find' };
    return { label: '目标', icon: 'level', cls: 'obj-ico-level' };
  }

  function renderObjIcon(text, rawType) {
    const meta = classifyObjective(text, rawType);
    const svg = OBJ_ICONS[meta.icon] || OBJ_ICONS.level;
    return `<span class="obj-type-ico ${meta.cls}" title="${meta.label}" aria-label="${meta.label}">${svg}</span>`;
  }

  class TaskViewer {
    constructor() {
      this.tasks = [];
      this.tasksMap = new Map();
      this.edges = [];
      this.parentsMap = new Map();
      this.childrenMap = new Map();
      this.tradersList = [];
      this.tradersMap = new Map();
      this.sectionsList = [];
      this.sectionsMap = new Map();

      this.subview = 'tree'; // 'tree' | 'list'
      this.filterTrader = 'Prapor'; // Default single-trader focus so tree stays clean & readable
      this.filterStatus = 'all';
      this.filterMode = window.TarkovStore ? window.TarkovStore.getActiveMode() : 'pve'; // 'pve' | 'pvp' | 'pvps'
      this.onlySeason = false;
      this.onlyKappa = false;
      this.hideCompleted = false;
      this.compactMode = true;
      this.searchQuery = '';

      // Dynamic layout outputs
      this.visibleTasks = [];
      this.layoutPos = new Map(); // taskId -> { x, y, w, h }
      this.layoutEdges = [];
      this.layerLabels = [];
      this.nodeElements = new Map();

      // Interactive focus state
      this.hoveredTaskId = null;
      this.selectedTaskId = null;
      this.relatedSet = new Set();

      // Progress State
      this.progress = {
        completed: {},
        active: {},
        objectives: {},
        objectiveProgress: {},
        mode: 'pve',
        faction: 'all'
      };

      // Canvas / Pan-Zoom State
      this.scale = 0.85;
      this.tx = 60;
      this.ty = 40;
      this.contentBounds = { minX: 0, minY: 0, maxX: 1200, maxY: 800 };
      this.isPanning = false;
      this.startX = 0;
      this.startY = 0;
      this.scrollDrag = null; // { axis: 'v'|'h', startClient, startOffset, trackSpan, thumbSpan, rangeMin, rangeMax }
      this.rafId = null;

      this.canvas = null;
      this.ctx = null;
      this.dpr = window.devicePixelRatio || 1;
      this.viewW = 0;
      this.viewH = 0;
      this.eventsBound = false;
    }

    async init() {
      this.loadUiPrefs();
      this.loadProgress();
      await this.loadData();
      // Validate restored trader exists in tradersList (or 'all')
      if (this.filterTrader !== 'all') {
        const validTraders = new Set(this.tradersList.map(tr => this.traderShortName(tr)));
        if (validTraders.size > 0 && !validTraders.has(this.filterTrader)) {
          this.filterTrader = 'Prapor';
        }
      }
      this.initCanvas();
      this.syncFilterControlsUI();
      this.bindEvents();
      this.buildTraderTabs();
      this.render({ fit: true });
    }

    loadUiPrefs() {
      if (!window.TarkovStore || typeof window.TarkovStore.loadUiPrefs !== 'function') return;
      const prefs = window.TarkovStore.loadUiPrefs().tasks || {};
      if (prefs.subview === 'tree' || prefs.subview === 'list') this.subview = prefs.subview;
      if (typeof prefs.filterTrader === 'string' && prefs.filterTrader) this.filterTrader = prefs.filterTrader;
      if (['all', 'in_progress', 'available', 'completed', 'locked'].includes(prefs.filterStatus)) {
        this.filterStatus = prefs.filterStatus;
      }
      if (typeof prefs.onlySeason === 'boolean') this.onlySeason = prefs.onlySeason;
      if (typeof prefs.onlyKappa === 'boolean') this.onlyKappa = prefs.onlyKappa;
      if (typeof prefs.hideCompleted === 'boolean') this.hideCompleted = prefs.hideCompleted;
      if (typeof prefs.compactMode === 'boolean') this.compactMode = prefs.compactMode;
    }

    saveUiPrefs() {
      if (!window.TarkovStore || typeof window.TarkovStore.saveUiPrefs !== 'function') return;
      window.TarkovStore.saveUiPrefs({
        tasks: {
          subview: this.subview,
          filterTrader: this.filterTrader,
          filterStatus: this.filterStatus,
          onlySeason: this.onlySeason,
          onlyKappa: this.onlyKappa,
          hideCompleted: this.hideCompleted,
          compactMode: this.compactMode
        }
      });
    }

    syncFilterControlsUI() {
      document.querySelectorAll('[data-task-subview]').forEach(btn => {
        btn.classList.toggle('is-active', btn.dataset.taskSubview === this.subview);
      });
      const traderSelect = document.getElementById('task-filter-trader');
      if (traderSelect) traderSelect.value = this.filterTrader;
      const statusSelect = document.getElementById('task-filter-status');
      if (statusSelect) statusSelect.value = this.filterStatus;

      const syncToggle = (id, checkedVal, activeClassVal) => {
        const el = document.getElementById(id);
        if (!el) return;
        if (el.type === 'checkbox') el.checked = !!checkedVal;
        el.classList.toggle('is-active', !!activeClassVal);
      };
      syncToggle('task-season-toggle', this.onlySeason, this.onlySeason);
      syncToggle('task-kappa-toggle', this.onlyKappa, this.onlyKappa);
      syncToggle('task-hide-completed-toggle', this.hideCompleted, this.hideCompleted);
      syncToggle('task-compact-toggle', !this.compactMode, this.compactMode);
      this.updateFilterBadge();
    }

    loadProgress() {
      try {
        if (window.TarkovStore) {
          this.filterMode = window.TarkovStore.getActiveMode();
          this.progress = window.TarkovStore.loadTasks(this.filterMode);
          return;
        }
      } catch (e) {
        console.warn('Failed to load task progress from storage:', e);
      }
    }

    saveProgress() {
      try {
        if (window.TarkovStore) {
          window.TarkovStore.saveTasks(this.progress, this.filterMode);
        }
        this.updateStats();
        this.updateTraderTabCounts();
        window.dispatchEvent(new CustomEvent('tarkov:progress-changed', { detail: { module: 'tasks', mode: this.filterMode } }));
      } catch (e) {
        console.warn('Failed to save task progress:', e);
      }
    }

    setMode(mode, { fit = true } = {}) {
      this.filterMode = window.TarkovStore ? window.TarkovStore.normalizeMode(mode) : mode;
      this.loadProgress();
      this.closeDrawer();
      this.hoveredTaskId = null;
      this.relatedSet.clear();
      this.updateTraderTabCounts();
      this.render({ fit });
    }

    getModeTasks() {
      return this.tasks.filter(t => {
        const modes = t.modes || ['pvp', 'pve'];
        return modes.includes(this.filterMode);
      });
    }

    async loadData() {
      try {
        const [resTasks, resTraders, resSections] = await Promise.all([
          fetch('./data/tasks.json'),
          fetch('./data/traders.json').catch(() => ({ ok: false })),
          fetch('./data/sections.json').catch(() => ({ ok: false }))
        ]);

        const data = await resTasks.json();
        this.tasks = data.tasks || [];
        this.edges = data.edges || [];
        this.tradersList = resTraders.ok ? ((await resTraders.json()) || []) : [];
        this.sectionsList = resSections.ok ? ((await resSections.json()) || []) : [];

        this.tasksMap.clear();
        this.parentsMap.clear();
        this.childrenMap.clear();

        this.tasks.forEach(t => {
          const id = String(t.id);
          this.tasksMap.set(id, t);
          this.parentsMap.set(id, []);
          this.childrenMap.set(id, []);
        });

        this.tradersList.forEach(t => this.tradersMap.set(String(t.key), t));
        this.sectionsList.forEach(s => this.sectionsMap.set(String(s.key), s));

        this.edges.forEach(e => {
          const fromId = String(e.from_task_id);
          const toId = String(e.to_task_id);
          if (this.tasksMap.has(fromId) && this.tasksMap.has(toId)) {
            this.parentsMap.get(toId).push(fromId);
            this.childrenMap.get(fromId).push(toId);
          }
        });
      } catch (e) {
        console.error('Failed to load task data:', e);
      }
    }

    parseLevelNum(levelStr) {
      const m = String(levelStr || '1').match(/(\d+)/);
      return m ? parseInt(m[1], 10) : 1;
    }

    traderShortName(traderObj) {
      if (!traderObj || !traderObj.name) return '';
      return traderObj.name.split(' ')[0];
    }

    initCanvas() {
      this.canvas = document.getElementById('task-tree-canvas');
      if (!this.canvas) return;
      this.ctx = this.canvas.getContext('2d', { alpha: true });
      this.resizeCanvas();

      window.addEventListener('resize', () => {
        this.resizeCanvas();
        this.scheduleRender();
      });
    }

    resizeCanvas() {
      const viewport = document.getElementById('task-tree-viewport');
      if (!viewport || !this.canvas) return;

      this.viewW = viewport.clientWidth;
      this.viewH = viewport.clientHeight;
      this.dpr = window.devicePixelRatio || 1;

      this.canvas.width = Math.round(this.viewW * this.dpr);
      this.canvas.height = Math.round(this.viewH * this.dpr);
      this.canvas.style.width = `${this.viewW}px`;
      this.canvas.style.height = `${this.viewH}px`;
    }

    isTaskCompleted(taskId) {
      return !!this.progress.completed[String(taskId)];
    }

    isTaskInProgress(taskId) {
      const id = String(taskId);
      return !this.isTaskCompleted(id) && !!this.progress.active?.[id];
    }

    getObjectiveEntry(taskId, objIdx) {
      const id = String(taskId);
      const taskDone = this.isTaskCompleted(id);
      const task = this.tasksMap.get(id);
      const objCount = (task && Array.isArray(task.objectives)) ? task.objectives.length : 0;
      const list = this.progress.objectiveProgress?.[id];
      let matched = null;
      if (Array.isArray(list)) {
        matched = list.find(x => x && typeof x === 'object' && x.index === objIdx) || null;
        if (!matched && objCount === 1 && objIdx === 0 && list.length === 1 && list[0].index === undefined) {
          matched = list[0];
        }
      }
      const manualDone = !!this.progress.objectives?.[id]?.[objIdx];
      const done = taskDone || manualDone || !!(matched && matched.done);
      const hasCount = !!(matched && Number(matched.total) > 1);
      const current = hasCount ? (taskDone ? Number(matched.total) : Number(matched.current || 0)) : (done ? 1 : 0);
      const total = hasCount ? Number(matched.total) : 1;
      const fracText = hasCount ? `${current}/${total}` : '';
      const pct = total > 0 ? Math.max(0, Math.min(100, Math.round((current / total) * 100))) : (done ? 100 : 0);
      return { done, hasCount, current, total, fracText, pct };
    }

    getObjectiveFractionLabel(taskId) {
      const id = String(taskId);
      const task = this.tasksMap.get(id);
      const objs = (task && Array.isArray(task.objectives)) ? task.objectives : [];
      if (objs.length === 0) return '';
      if (objs.length === 1) {
        const st = this.getObjectiveEntry(id, 0);
        if (st.fracText) return st.done ? `${st.fracText} ✓` : st.fracText;
        return st.done ? '1/1 ✓' : '';
      }
      let doneCount = 0;
      for (let i = 0; i < objs.length; i++) {
        if (this.getObjectiveEntry(id, i).done) doneCount++;
      }
      if (doneCount > 0) return `${doneCount}/${objs.length} 完成`;
      // If none completed yet, show single partial fraction if exactly 1 counted objective has progress > 0
      const partials = [];
      for (let i = 0; i < objs.length; i++) {
        const st = this.getObjectiveEntry(id, i);
        if (st.hasCount && st.current > 0) partials.push(st.fracText);
      }
      if (partials.length === 1) return partials[0];
      return '';
    }

    renderCardObjectivesHtml(task) {
      const id = String(task.id);
      const objs = task.objectives || [];
      const objTypes = task.objective_types || [];
      const objCount = objs.length;
      if (objCount === 0) return '';
      const maxShown = objCount <= 2 ? objCount : 3;
      const clampCls = objCount === 1 ? 'clamp-3' : objCount === 2 ? 'clamp-2' : 'clamp-1';
      let hiddenDone = 0;
      for (let i = maxShown; i < objCount; i++) {
        if (this.getObjectiveEntry(id, i).done) hiddenDone++;
      }
      const rowsHtml = objs.slice(0, maxShown).map((o, idx) => {
        const st = this.getObjectiveEntry(id, idx);
        const safeAttr = String(o).replace(/"/g, '&quot;');
        const stateCls = st.done ? ' is-obj-done' : (st.hasCount && st.current > 0 ? ' is-obj-partial' : '');
        const icoHtml = st.done
          ? '<span class="obj-done-tick" title="已完成" aria-label="已完成">✓</span>'
          : renderObjIcon(o, objTypes[idx]);
        const badgeHtml = st.done
          ? `<span class="tt-obj-badge is-done">${st.fracText ? st.fracText + ' ' : ''}✓</span>`
          : (st.hasCount ? `<span class="tt-obj-badge ${st.current > 0 ? 'is-partial' : ''}">${st.fracText}</span>` : '');
        const barHtml = st.hasCount
          ? `<span class="tt-obj-bar"><span class="tt-obj-bar-fill ${st.done ? 'is-done' : ''}" style="width:${st.pct}%"></span></span>`
          : '';
        return `<div class="tt-obj-row${stateCls}" title="${safeAttr}"><div class="tt-obj-line">${icoHtml}<span class="tt-obj-text ${clampCls}">${o}</span>${badgeHtml}</div>${barHtml}</div>`;
      }).join('');
      const moreCount = objCount - maxShown;
      const moreText = hiddenDone > 0
        ? `还有 ${moreCount} 项（${hiddenDone} 项已完成），点击查看全部`
        : `还有 ${moreCount} 项，点击查看全部`;
      return `<div class="tt-card-objs">${rowsHtml}${moreCount > 0 ? `<div class="tt-obj-more">${moreText}</div>` : ''}</div>`;
    }

    isTaskAvailable(taskId) {
      const id = String(taskId);
      if (this.isTaskCompleted(id)) return false;
      const parents = this.parentsMap.get(id) || [];
      if (parents.length === 0) return true;
      return parents.every(pid => this.isTaskCompleted(pid));
    }

    getFilteredTasks({ ignoreSearch = false } = {}) {
      return this.getModeTasks().filter(t => {
        const id = String(t.id);
        if (this.filterTrader !== 'all' && t.trader !== this.filterTrader) return false;

        if (this.onlySeason && !t.is_season && !t.is_event) return false;
        if (this.onlyKappa && !t.is_kappa) return false;

        const isDone = this.isTaskCompleted(id);
        const isProg = this.isTaskInProgress(id);
        const isAvail = this.isTaskAvailable(id);

        if (this.hideCompleted && isDone) return false;
        if (this.filterStatus === 'in_progress' && !isProg) return false;
        if (this.filterStatus === 'available' && !isAvail) return false;
        if (this.filterStatus === 'completed' && !isDone) return false;
        if (this.filterStatus === 'locked' && (isDone || isAvail || isProg)) return false;

        if (!ignoreSearch && this.searchQuery && this.subview === 'list') {
          const q = this.searchQuery;
          const matchTitle = (t.title || '').toLowerCase().includes(q);
          const matchObj = (t.objectives || []).some(o => o.toLowerCase().includes(q));
          if (!matchTitle && !matchObj) return false;
        }

        return true;
      });
    }

    getRelatedChain(taskId) {
      const id = String(taskId);
      const set = new Set([id]);

      // Walk upstream prerequisites
      const upQueue = [id];
      const upSeen = new Set([id]);
      while (upQueue.length > 0) {
        const cur = upQueue.shift();
        const ps = this.parentsMap.get(cur) || [];
        for (const p of ps) {
          if (!upSeen.has(p)) {
            upSeen.add(p);
            set.add(p);
            upQueue.push(p);
          }
        }
      }

      // Walk downstream unlocks
      const downQueue = [id];
      const downSeen = new Set([id]);
      while (downQueue.length > 0) {
        const cur = downQueue.shift();
        const cs = this.childrenMap.get(cur) || [];
        for (const c of cs) {
          if (!downSeen.has(c)) {
            downSeen.add(c);
            set.add(c);
            downQueue.push(c);
          }
        }
      }

      return set;
    }

    toggleTaskCompleted(taskId) {
      const id = String(taskId);
      if (this.progress.completed[id]) {
        delete this.progress.completed[id];
        if (this.progress.objectives[id]) {
          delete this.progress.objectives[id];
        }
      } else {
        this.progress.completed[id] = true;
        const task = this.tasksMap.get(id);
        if (task && task.objectives) {
          if (!this.progress.objectives[id]) this.progress.objectives[id] = {};
          task.objectives.forEach((_, idx) => {
            this.progress.objectives[id][idx] = true;
          });
        }
      }
      this.saveProgress();

      if (this.subview === 'tree') {
        if (this.hideCompleted) {
          this.renderTree({ fit: false });
        } else {
          this.updateTreeNodeStates();
          this.scheduleRender();
        }
      } else {
        this.renderList();
      }

      if (this.selectedTaskId === id) {
        this.renderDrawerContent(id);
      }
    }

    toggleObjective(taskId, objIdx) {
      const id = String(taskId);
      if (!this.progress.objectives[id]) {
        this.progress.objectives[id] = {};
      }
      this.progress.objectives[id][objIdx] = !this.progress.objectives[id][objIdx];

      const task = this.tasksMap.get(id);
      if (task && task.objectives && task.objectives.length > 0) {
        const allDone = task.objectives.every((_, idx) => !!this.progress.objectives[id][idx]);
        if (allDone) {
          this.progress.completed[id] = true;
        } else {
          delete this.progress.completed[id];
        }
      }
      this.saveProgress();
      if (this.subview === 'tree') {
        this.updateTreeNodeStates();
        this.scheduleRender();
      } else {
        this.renderList();
      }
      if (this.selectedTaskId === id) {
        this.renderDrawerContent(id);
      }
    }

    buildTraderTabs() {
      const bar = document.getElementById('task-trader-tabs');
      if (!bar) return;
      bar.innerHTML = '';

      const makeTab = (value, label, avatar) => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'trader-tab-btn' + (this.filterTrader === value ? ' is-active' : '');
        btn.dataset.traderTab = value;
        btn.innerHTML = `
          ${avatar ? `<img src="${avatar}" alt="" onerror="this.style.display='none'">` : '<span class="trader-tab-all-ico" aria-hidden="true">ALL</span>'}
          <span class="trader-tab-name">${label}</span>
          <span class="trader-tab-count" data-trader-count="${value}">0/0</span>
        `;
        btn.addEventListener('click', () => {
          this.setTrader(value);
        });
        return btn;
      };

      this.tradersList.forEach(tr => {
        const shortName = this.traderShortName(tr);
        bar.appendChild(makeTab(shortName, shortName, tr.avatar));
      });
      bar.appendChild(makeTab('all', '全部商人', ''));

      this.updateTraderTabCounts();
    }

    updateTraderTabCounts() {
      const counts = new Map();
      const total = { done: 0, all: 0, active: 0 };

      this.getModeTasks().forEach(t => {
        if (this.onlySeason && !t.is_season && !t.is_event) return;
        if (this.onlyKappa && !t.is_kappa) return;
        const tr = t.trader;
        if (!counts.has(tr)) counts.set(tr, { done: 0, all: 0, active: 0 });
        const c = counts.get(tr);
        c.all += 1;
        total.all += 1;
        if (this.isTaskCompleted(t.id)) {
          c.done += 1;
          total.done += 1;
        } else if (this.isTaskInProgress(t.id)) {
          c.active += 1;
          total.active += 1;
        }
      });

      document.querySelectorAll('[data-trader-count]').forEach(el => {
        const key = el.dataset.traderCount;
        const c = key === 'all' ? total : (counts.get(key) || { done: 0, all: 0, active: 0 });
        el.textContent = `${c.done}/${c.all}`;
      });

      const activeTitleEl = document.getElementById('task-active-trader-title');
      if (activeTitleEl) {
        const c = this.filterTrader === 'all' ? total : (counts.get(this.filterTrader) || { done: 0, all: 0, active: 0 });
        const label = this.filterTrader === 'all' ? '全部商人' : this.filterTrader;
        activeTitleEl.textContent = `${label} · ${c.all}`;
      }
    }

    setTrader(traderShort, { fit = true } = {}) {
      this.filterTrader = traderShort;
      this.saveUiPrefs();
      const sel = document.getElementById('task-filter-trader');
      if (sel) sel.value = traderShort;

      document.querySelectorAll('[data-trader-tab]').forEach(btn => {
        btn.classList.toggle('is-active', btn.dataset.traderTab === traderShort);
      });

      this.closeDrawer();
      this.hoveredTaskId = null;
      this.relatedSet.clear();
      this.updateTraderTabCounts();
      this.render({ fit });
    }

    updateFilterBadge() {
      const badge = document.getElementById('task-filter-badge');
      if (!badge) return;
      const count = (this.onlySeason ? 1 : 0) + (this.onlyKappa ? 1 : 0) + (this.hideCompleted ? 1 : 0) + (!this.compactMode ? 1 : 0);
      badge.textContent = String(count);
      badge.style.display = count > 0 ? 'inline-flex' : 'none';
    }

    bindEvents() {
      if (this.eventsBound) return;
      this.eventsBound = true;

      // Subview toggles
      document.querySelectorAll('[data-task-subview]').forEach(btn => {
        btn.addEventListener('click', () => {
          document.querySelectorAll('[data-task-subview]').forEach(b => b.classList.remove('is-active'));
          btn.classList.add('is-active');
          this.subview = btn.dataset.taskSubview;
          this.saveUiPrefs();
          this.render({ fit: true });
        });
      });

      // Hidden select (Command Palette compatibility)
      const traderSelect = document.getElementById('task-filter-trader');
      if (traderSelect) {
        traderSelect.addEventListener('change', (e) => {
          this.setTrader(e.target.value, { fit: true });
        });
      }

      // Status select
      const statusSelect = document.getElementById('task-filter-status');
      if (statusSelect) {
        statusSelect.addEventListener('change', (e) => {
          this.filterStatus = e.target.value;
          this.saveUiPrefs();
          this.render({ fit: true });
        });
      }

      // Filter Popover toggle
      const filterBtn = document.getElementById('task-filter-popover-btn');
      const filterPop = document.getElementById('task-filter-popover');
      if (filterBtn && filterPop) {
        filterBtn.addEventListener('click', (e) => {
          e.stopPropagation();
          const open = filterPop.classList.toggle('is-open');
          filterBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
        });
        document.addEventListener('click', (e) => {
          if (!filterPop.contains(e.target) && e.target !== filterBtn && filterPop.classList.contains('is-open')) {
            filterPop.classList.remove('is-open');
            filterBtn.setAttribute('aria-expanded', 'false');
          }
        });
      }

      // Filter toggles (supports both checkbox inputs in popover and legacy buttons)
      const seasonEl = document.getElementById('task-season-toggle');
      if (seasonEl) {
        const onSeason = () => {
          this.onlySeason = seasonEl.type === 'checkbox' ? seasonEl.checked : !this.onlySeason;
          seasonEl.classList.toggle('is-active', this.onlySeason);
          this.saveUiPrefs();
          this.updateFilterBadge();
          this.updateTraderTabCounts();
          this.render({ fit: true });
        };
        seasonEl.addEventListener(seasonEl.type === 'checkbox' ? 'change' : 'click', onSeason);
      }

      const kappaEl = document.getElementById('task-kappa-toggle');
      if (kappaEl) {
        const onKappa = () => {
          this.onlyKappa = kappaEl.type === 'checkbox' ? kappaEl.checked : !this.onlyKappa;
          kappaEl.classList.toggle('is-active', this.onlyKappa);
          this.saveUiPrefs();
          this.updateFilterBadge();
          this.updateTraderTabCounts();
          this.render({ fit: true });
        };
        kappaEl.addEventListener(kappaEl.type === 'checkbox' ? 'change' : 'click', onKappa);
      }

      const hideDoneEl = document.getElementById('task-hide-completed-toggle');
      if (hideDoneEl) {
        const onHideDone = () => {
          this.hideCompleted = hideDoneEl.type === 'checkbox' ? hideDoneEl.checked : !this.hideCompleted;
          hideDoneEl.classList.toggle('is-active', this.hideCompleted);
          this.saveUiPrefs();
          this.updateFilterBadge();
          this.render({ fit: true });
        };
        hideDoneEl.addEventListener(hideDoneEl.type === 'checkbox' ? 'change' : 'click', onHideDone);
      }

      const detailEl = document.getElementById('task-compact-toggle');
      if (detailEl) {
        const onDetail = () => {
          this.compactMode = detailEl.type === 'checkbox' ? !detailEl.checked : !this.compactMode;
          detailEl.classList.toggle('is-active', this.compactMode);
          this.saveUiPrefs();
          this.updateFilterBadge();
          if (this.subview === 'tree') {
            this.renderTree({ fit: true });
          }
        };
        detailEl.addEventListener(detailEl.type === 'checkbox' ? 'change' : 'click', onDetail);
      }

      // Search box
      const searchInput = document.getElementById('task-search-input');
      if (searchInput) {
        searchInput.addEventListener('input', (e) => {
          this.searchQuery = e.target.value.trim().toLowerCase();
          if (this.subview === 'tree') {
            this.highlightSearchTree(this.searchQuery);
          } else {
            this.renderList();
          }
        });
      }

      // Zoom & Reset (Fit View)
      const resetBtn = document.getElementById('task-tree-reset-btn');
      if (resetBtn) resetBtn.addEventListener('click', () => this.fitView());
      const zoomIn = document.getElementById('task-zoom-in');
      const zoomOut = document.getElementById('task-zoom-out');
      if (zoomIn) zoomIn.addEventListener('click', () => this.zoom(1.22));
      if (zoomOut) zoomOut.addEventListener('click', () => this.zoom(0.82));

      // Drawer close
      const drawerClose = document.getElementById('drawer-close-btn');
      if (drawerClose) drawerClose.addEventListener('click', () => this.closeDrawer());
      window.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && this.selectedTaskId) {
          this.closeDrawer();
        }
      });

      // Pan & Wheel Zoom
      const viewport = document.getElementById('task-tree-viewport');
      if (viewport) {
        viewport.addEventListener('mousedown', (e) => {
          if (e.target.closest('.tt-card') || e.target.closest('button')) return;
          this.isPanning = true;
          viewport.classList.add('is-panning');
          this.startX = e.clientX - this.tx;
          this.startY = e.clientY - this.ty;
        });

        window.addEventListener('mousemove', (e) => {
          if (this.scrollDrag) {
            const d = this.scrollDrag;
            const delta = (d.axis === 'v' ? e.clientY : e.clientX) - d.startClient;
            const travel = Math.max(1, d.trackSpan - d.thumbSpan);
            const ratio = delta / travel;
            const range = d.rangeMax - d.rangeMin;
            const nextVal = d.startOffset - ratio * range;
            if (d.axis === 'v') {
              this.ty = nextVal;
            } else {
              this.tx = nextVal;
            }
            this.clampPan();
            this.scheduleRender();
            return;
          }
          if (!this.isPanning) return;
          this.tx = e.clientX - this.startX;
          this.ty = e.clientY - this.startY;
          this.clampPan();
          this.scheduleRender();
        });

        window.addEventListener('mouseup', () => {
          if (this.scrollDrag) {
            this.scrollDrag = null;
            document.body.style.userSelect = '';
          }
          if (this.isPanning) {
            this.isPanning = false;
            viewport.classList.remove('is-panning');
            this.scheduleRender();
          }
        });

        // Interactive Vertical & Horizontal Canvas Scrollbars
        const bindScrollbar = (axis, trackId, thumbId) => {
          const track = document.getElementById(trackId);
          const thumb = document.getElementById(thumbId);
          if (!track || !thumb) return;

          thumb.addEventListener('mousedown', (e) => {
            e.preventDefault();
            e.stopPropagation();
            const bounds = this.getPanBounds();
            const trackRect = track.getBoundingClientRect();
            const thumbRect = thumb.getBoundingClientRect();
            this.scrollDrag = {
              axis,
              startClient: axis === 'v' ? e.clientY : e.clientX,
              startOffset: axis === 'v' ? this.ty : this.tx,
              trackSpan: axis === 'v' ? trackRect.height : trackRect.width,
              thumbSpan: axis === 'v' ? thumbRect.height : thumbRect.width,
              rangeMin: axis === 'v' ? bounds.minTy : bounds.minTx,
              rangeMax: axis === 'v' ? bounds.maxTy : bounds.maxTx
            };
            document.body.style.userSelect = 'none';
          });

          track.addEventListener('mousedown', (e) => {
            if (e.target === thumb) return;
            e.preventDefault();
            e.stopPropagation();
            const bounds = this.getPanBounds();
            const rect = track.getBoundingClientRect();
            const clickPos = axis === 'v' ? (e.clientY - rect.top) : (e.clientX - rect.left);
            const span = Math.max(1, axis === 'v' ? rect.height : rect.width);
            const frac = Math.min(1, Math.max(0, clickPos / span));
            if (axis === 'v') {
              this.ty = bounds.maxTy - frac * (bounds.maxTy - bounds.minTy);
            } else {
              this.tx = bounds.maxTx - frac * (bounds.maxTx - bounds.minTx);
            }
            this.clampPan();
            this.scheduleRender();
          });
        };
        bindScrollbar('v', 'task-tree-vscroll', 'task-tree-vthumb');
        bindScrollbar('h', 'task-tree-hscroll', 'task-tree-hthumb');

        viewport.addEventListener('wheel', (e) => {
          e.preventDefault();
          if (e.ctrlKey || e.metaKey) {
            // Ctrl + Wheel (or trackpad pinch) zooms centered on cursor
            const zoomFactor = e.deltaY < 0 ? 1.12 : 0.89;
            const rect = viewport.getBoundingClientRect();
            const mouseX = e.clientX - rect.left;
            const mouseY = e.clientY - rect.top;

            const newScale = Math.min(Math.max(this.scale * zoomFactor, 0.2), 1.8);
            this.tx = mouseX - (mouseX - this.tx) * (newScale / this.scale);
            this.ty = mouseY - (mouseY - this.ty) * (newScale / this.scale);
            this.scale = newScale;
          } else if (e.shiftKey) {
            // Shift + Wheel scrolls horizontally
            this.tx -= e.deltaY;
          } else {
            // Plain mouse wheel scrolls vertically (and respects horizontal trackpad deltaX)
            this.tx -= e.deltaX;
            this.ty -= e.deltaY;
          }
          this.clampPan();
          this.scheduleRender();
        }, { passive: false });
      }
    }

    zoom(factor) {
      const vw = this.viewW || 1200;
      const vh = this.viewH || 700;
      const cx = vw / 2;
      const cy = vh / 2;
      const newScale = Math.min(Math.max(this.scale * factor, 0.2), 1.8);
      this.tx = cx - (cx - this.tx) * (newScale / this.scale);
      this.ty = cy - (cy - this.ty) * (newScale / this.scale);
      this.scale = newScale;
      this.clampPan();
      this.scheduleRender();
    }

    updateContentBounds() {
      if (this.layoutPos.size === 0) {
        this.contentBounds = { minX: 0, minY: 0, maxX: 800, maxY: 600 };
        return;
      }
      let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
      this.layoutPos.forEach(pos => {
        minX = Math.min(minX, pos.x);
        minY = Math.min(minY, pos.y);
        maxX = Math.max(maxX, pos.x + pos.w);
        maxY = Math.max(maxY, pos.y + pos.h);
      });
      this.contentBounds = {
        minX: minX,
        minY: minY - 44,
        maxX: maxX,
        maxY: maxY
      };
    }

    getPanBounds() {
      const vw = this.viewW || 1200;
      const vh = this.viewH || 700;
      const b = this.contentBounds;
      const padX = 36;
      const padTop = 32;
      const padBottom = 84; // Clear room for floating legend/zoom pills

      const scaledW = (b.maxX - b.minX) * this.scale;
      const scaledH = (b.maxY - b.minY) * this.scale;

      let minTx, maxTx;
      if (scaledW + padX * 2 <= vw) {
        const centered = (vw - scaledW) / 2 - b.minX * this.scale;
        minTx = centered;
        maxTx = centered;
      } else {
        maxTx = padX - b.minX * this.scale;
        minTx = vw - padX - b.maxX * this.scale;
      }

      let minTy, maxTy;
      if (scaledH + padTop + padBottom <= vh) {
        const topAligned = padTop - b.minY * this.scale;
        minTy = topAligned;
        maxTy = topAligned;
      } else {
        maxTy = padTop - b.minY * this.scale;
        minTy = vh - padBottom - b.maxY * this.scale;
      }

      return { minTx, maxTx, minTy, maxTy, scaledW, scaledH, vw, vh };
    }

    clampPan() {
      const bounds = this.getPanBounds();
      this.tx = Math.min(bounds.maxTx, Math.max(bounds.minTx, this.tx));
      this.ty = Math.min(bounds.maxTy, Math.max(bounds.minTy, this.ty));
    }

    updateScrollbars() {
      const bounds = this.getPanBounds();

      const vTrack = document.getElementById('task-tree-vscroll');
      const vThumb = document.getElementById('task-tree-vthumb');
      if (vTrack && vThumb) {
        const vRange = bounds.maxTy - bounds.minTy;
        if (vRange > 2) {
          vTrack.classList.add('is-visible');
          const trackH = vTrack.clientHeight || Math.max(100, bounds.vh - 96);
          const totalH = bounds.vh + vRange;
          const thumbH = Math.max(36, Math.round((bounds.vh / totalH) * trackH));
          const progress = (bounds.maxTy - this.ty) / vRange;
          const top = Math.round(progress * (trackH - thumbH));
          vThumb.style.height = `${thumbH}px`;
          vThumb.style.transform = `translateY(${top}px)`;
        } else {
          vTrack.classList.remove('is-visible');
        }
      }

      const hTrack = document.getElementById('task-tree-hscroll');
      const hThumb = document.getElementById('task-tree-hthumb');
      if (hTrack && hThumb) {
        const hRange = bounds.maxTx - bounds.minTx;
        if (hRange > 2) {
          hTrack.classList.add('is-visible');
          const trackW = hTrack.clientWidth || Math.max(100, bounds.vw - 40);
          const totalW = bounds.vw + hRange;
          const thumbW = Math.max(44, Math.round((bounds.vw / totalW) * trackW));
          const progress = (bounds.maxTx - this.tx) / hRange;
          const left = Math.round(progress * (trackW - thumbW));
          hThumb.style.width = `${thumbW}px`;
          hThumb.style.transform = `translateX(${left}px)`;
        } else {
          hTrack.classList.remove('is-visible');
        }
      }
    }

    computeDynamicLayout(tasksToLayout) {
      const W = this.compactMode ? CARD_W_COMPACT : CARD_W_DETAIL;
      const H = this.compactMode ? CARD_H_COMPACT : CARD_H_DETAIL;
      const COL_GAP = this.compactMode ? 26 : 22;
      const ROW_GAP = this.compactMode ? 56 : 48;
      const availW = Math.max(600, (this.viewW || 1200) - 80);
      const fitDetailCols = Math.max(2, Math.min(4, Math.floor((availW + COL_GAP) / (W + COL_GAP))));
      const MAX_COLS = this.filterTrader === 'all' ? (this.compactMode ? 4 : 3) : (this.compactMode ? 5 : fitDetailCols);
      const TRADER_GAP = 140;

      this.layoutPos.clear();
      this.layoutEdges = [];
      this.layerLabels = [];

      const presentIds = new Set(tasksToLayout.map(t => String(t.id)));

      // Determine trader order
      const byTrader = new Map();
      tasksToLayout.forEach(t => {
        if (!byTrader.has(t.trader)) byTrader.set(t.trader, []);
        byTrader.get(t.trader).push(t);
      });

      const traderOrder = this.tradersList.map(tr => this.traderShortName(tr));
      byTrader.forEach((_, k) => {
        if (!traderOrder.includes(k)) traderOrder.push(k);
      });

      let cursorX = 48;

      traderOrder.forEach(trName => {
        const group = byTrader.get(trName);
        if (!group || group.length === 0) return;

        // Topological depth within visible subgraph
        const depth = new Map();
        const visiting = new Set();

        const getDepth = (id) => {
          if (depth.has(id)) return depth.get(id);
          if (visiting.has(id)) return 0;
          visiting.add(id);
          const ps = (this.parentsMap.get(id) || []).filter(p => presentIds.has(p) && this.tasksMap.get(p).trader === trName);
          const d = ps.length === 0 ? 0 : Math.max(...ps.map(getDepth)) + 1;
          visiting.delete(id);
          depth.set(id, d);
          return d;
        };

        group.forEach(t => getDepth(String(t.id)));

        // Split into connected chains vs standalone tasks (tasks with NO edges inside visible group)
        const hasEdgeInGroup = new Set();
        group.forEach(t => {
          const id = String(t.id);
          const ps = (this.parentsMap.get(id) || []).filter(p => presentIds.has(p) && this.tasksMap.get(p).trader === trName);
          const cs = (this.childrenMap.get(id) || []).filter(c => presentIds.has(c) && this.tasksMap.get(c).trader === trName);
          if (ps.length > 0 || cs.length > 0) hasEdgeInGroup.add(id);
        });

        const chainTasks = group.filter(t => hasEdgeInGroup.has(String(t.id)));
        const soloTasks = group.filter(t => !hasEdgeInGroup.has(String(t.id)));

        let maxBlockW = W;
        let yCursor = this.filterTrader === 'all' ? 110 : 54;

        // Place trader header label when showing multiple traders
        if (this.filterTrader === 'all') {
          this.layerLabels.push({
            type: 'trader-head',
            trader: trName,
            text: trName,
            x: cursorX,
            y: 34,
            w: 220
          });
        }

        // Section A: Connected Prerequisite Chains (clean layered DAG with barycenter sort)
        if (chainTasks.length > 0) {
          if (this.filterTrader !== 'all') {
            this.layerLabels.push({
              type: 'section',
              text: `任务依赖链 · ${chainTasks.length}`,
              x: cursorX,
              y: yCursor - 34
            });
          }

          const layers = new Map();
          chainTasks.forEach(t => {
            const d = depth.get(String(t.id)) || 0;
            if (!layers.has(d)) layers.set(d, []);
            layers.get(d).push(t);
          });

          const sortedDepths = [...layers.keys()].sort((a, b) => a - b);
          const colIndex = new Map();

          sortedDepths.forEach(d => {
            const arr = layers.get(d);
            // Barycenter sort by parent positions to minimize line crossings (season tasks surface first on depth 0)
            arr.sort((a, b) => {
              const pa = (this.parentsMap.get(String(a.id)) || []).filter(p => colIndex.has(p));
              const pb = (this.parentsMap.get(String(b.id)) || []).filter(p => colIndex.has(p));
              const ba = pa.length ? pa.reduce((s, p) => s + colIndex.get(p), 0) / pa.length : 999;
              const bb = pb.length ? pb.reduce((s, p) => s + colIndex.get(p), 0) / pb.length : 999;
              if (ba !== bb) return ba - bb;
              if (d === 0 && !!a.is_season !== !!b.is_season) return a.is_season ? -1 : 1;
              const la = this.parseLevelNum(a.level);
              const lb = this.parseLevelNum(b.level);
              if (la !== lb) return la - lb;
              return (b.is_kappa ? 1 : 0) - (a.is_kappa ? 1 : 0) || a.title.localeCompare(b.title);
            });

            const colsUsed = Math.min(arr.length, MAX_COLS);
            maxBlockW = Math.max(maxBlockW, colsUsed * (W + COL_GAP) - COL_GAP);

            arr.forEach((t, idx) => {
              const col = idx % MAX_COLS;
              const subRow = Math.floor(idx / MAX_COLS);
              const id = String(t.id);
              colIndex.set(id, col);
              this.layoutPos.set(id, {
                x: cursorX + col * (W + COL_GAP),
                y: yCursor + subRow * (H + 22),
                w: W,
                h: H
              });
            });

            const rowsUsed = Math.ceil(arr.length / MAX_COLS);
            yCursor += rowsUsed * (H + 22) + (ROW_GAP - 22);
          });

          yCursor += 28;
        }

        // Section B: Standalone / Independent Tasks (in-progress first, then events, level, kappa)
        if (soloTasks.length > 0) {
          soloTasks.sort((a, b) => {
            const pa = this.isTaskInProgress(a.id) ? 1 : 0;
            const pb = this.isTaskInProgress(b.id) ? 1 : 0;
            if (pa !== pb) return pb - pa;
            if (!!a.is_season !== !!b.is_season) return a.is_season ? -1 : 1;
            if (!!a.is_event !== !!b.is_event) return a.is_event ? -1 : 1;
            const la = this.parseLevelNum(a.level);
            const lb = this.parseLevelNum(b.level);
            if (la !== lb) return la - lb;
            return (b.is_kappa ? 1 : 0) - (a.is_kappa ? 1 : 0) || a.title.localeCompare(b.title);
          });

          const soloCols = Math.min(soloTasks.length, MAX_COLS);
          maxBlockW = Math.max(maxBlockW, soloCols * (W + COL_GAP) - COL_GAP);

          if (this.filterTrader !== 'all') {
            this.layerLabels.push({
              type: 'section',
              text: `独立任务 · ${soloTasks.length}`,
              x: cursorX,
              y: yCursor - 2
            });
            yCursor += 30;
          }

          soloTasks.forEach((t, idx) => {
            const col = idx % soloCols;
            const row = Math.floor(idx / soloCols);
            this.layoutPos.set(String(t.id), {
              x: cursorX + col * (W + COL_GAP),
              y: yCursor + row * (H + 16),
              w: W,
              h: H
            });
          });
        }

        // Center each chain layer horizontally within this trader block for symmetry
        cursorX += maxBlockW + TRADER_GAP;
      });

      // Compute visible smooth edges
      this.edges.forEach(e => {
        const fromId = String(e.from_task_id);
        const toId = String(e.to_task_id);
        const p1 = this.layoutPos.get(fromId);
        const p2 = this.layoutPos.get(toId);
        if (!p1 || !p2) return;
        const x1 = p1.x + p1.w / 2;
        const y1 = p1.y + p1.h;
        const x2 = p2.x + p2.w / 2;
        const y2 = p2.y;
        this.layoutEdges.push({
          fromId,
          toId,
          x1,
          y1,
          x2,
          y2,
          minX: Math.min(x1, x2) - 40,
          maxX: Math.max(x1, x2) + 40,
          minY: Math.min(y1, y2) - 40,
          maxY: Math.max(y1, y2) + 40
        });
      });
      this.updateContentBounds();
    }

    fitView() {
      this.resizeCanvas();
      this.updateContentBounds();
      if (this.layoutPos.size === 0) {
        this.scale = 1;
        this.tx = 40;
        this.ty = 40;
        this.scheduleRender();
        return;
      }

      const { minX, minY, maxX, maxY } = this.contentBounds;
      const contentW = Math.max(100, maxX - minX);
      const contentH = Math.max(100, maxY - minY);
      const vw = this.viewW || 1200;
      const vh = this.viewH || 700;
      const pad = 36;

      const scaleX = (vw - pad * 2) / contentW;
      const scaleY = (vh - pad * 2) / contentH;
      // In single-trader focus mode, prioritize crisp readable card text (fit width, scroll down gently)
      if (this.filterTrader !== 'all') {
        const minSingleScale = this.compactMode ? 0.72 : 0.88;
        this.scale = Math.min(Math.max(scaleX, minSingleScale), 1.0);
        // Snap near-1.0 scales to exact 1.0 for razor-sharp native font rendering
        if (this.scale >= 0.94) this.scale = 1.0;
      } else {
        this.scale = Math.min(Math.max(Math.min(scaleX, scaleY), 0.45), 1.0);
      }

      const usedW = contentW * this.scale;
      this.tx = usedW < vw ? (vw - usedW) / 2 - minX * this.scale : pad - minX * this.scale;
      this.ty = 32 - minY * this.scale;
      this.clampPan();
      this.scheduleRender();
    }

    scheduleRender() {
      if (this.rafId) return;
      this.rafId = requestAnimationFrame(() => {
        this.rafId = null;
        this.applyTransform();
        this.drawCanvasEdges();
      });
    }

    applyTransform() {
      const world = document.getElementById('task-tree-world');
      if (world) {
        const rx = Math.round(this.tx);
        const ry = Math.round(this.ty);
        world.style.transform = this.scale === 1
          ? `translate3d(${rx}px, ${ry}px, 0)`
          : `translate3d(${rx}px, ${ry}px, 0) scale(${this.scale})`;
      }
      this.updateScrollbars();
    }

    drawCanvasEdges() {
      if (!this.ctx || !this.canvas) return;
      const ctx = this.ctx;
      ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);

      if (this.layoutEdges.length === 0) return;

      ctx.save();
      ctx.scale(this.dpr, this.dpr);
      ctx.translate(this.tx, this.ty);
      ctx.scale(this.scale, this.scale);

      const margin = 200;
      const vx1 = (-this.tx) / this.scale - margin;
      const vy1 = (-this.ty) / this.scale - margin;
      const vx2 = (this.viewW - this.tx) / this.scale + margin;
      const vy2 = (this.viewH - this.ty) / this.scale + margin;

      const hasFocus = this.relatedSet.size > 0;

      const drawEdgeList = (list, color, width, arrowSize = 6) => {
        if (list.length === 0) return;
        ctx.beginPath();
        ctx.strokeStyle = color;
        ctx.lineWidth = width;
        for (let i = 0; i < list.length; i++) {
          const e = list[i];
          const dy = Math.max(32, Math.abs(e.y2 - e.y1) * 0.48);
          ctx.moveTo(e.x1, e.y1);
          if (e.y2 >= e.y1) {
            ctx.bezierCurveTo(e.x1, e.y1 + dy, e.x2, e.y2 - dy, e.x2, e.y2);
          } else {
            // Back/cross-layer edge gentle side arc
            const offset = e.x2 >= e.x1 ? 60 : -60;
            ctx.bezierCurveTo(e.x1 + offset, e.y1 + 40, e.x2 + offset, e.y2 - 40, e.x2, e.y2);
          }
        }
        ctx.stroke();

        // Subtle arrowheads on target top edge
        if (arrowSize > 0) {
          ctx.beginPath();
          ctx.fillStyle = color;
          for (let i = 0; i < list.length; i++) {
            const e = list[i];
            ctx.moveTo(e.x2, e.y2);
            ctx.lineTo(e.x2 - arrowSize * 0.7, e.y2 - arrowSize);
            ctx.lineTo(e.x2 + arrowSize * 0.7, e.y2 - arrowSize);
            ctx.closePath();
          }
          ctx.fill();
        }
      };

      const mutedEdges = [];
      const activeEdges = [];
      const doneEdges = [];
      const focusEdges = [];

      for (let i = 0; i < this.layoutEdges.length; i++) {
        const e = this.layoutEdges[i];
        if (e.maxX < vx1 || e.minX > vx2 || e.maxY < vy1 || e.minY > vy2) continue;

        const isFocusedEdge = hasFocus && this.relatedSet.has(e.fromId) && this.relatedSet.has(e.toId);
        if (isFocusedEdge) {
          focusEdges.push(e);
          continue;
        }
        const fromDone = this.isTaskCompleted(e.fromId);
        const toDone = this.isTaskCompleted(e.toId);
        if (hasFocus) {
          mutedEdges.push(e);
        } else if (fromDone && toDone) {
          doneEdges.push(e);
        } else if (fromDone && !toDone) {
          activeEdges.push(e);
        } else {
          mutedEdges.push(e);
        }
      }

      drawEdgeList(mutedEdges, hasFocus ? 'rgba(148, 163, 184, 0.08)' : 'rgba(148, 163, 184, 0.22)', 1.4, hasFocus ? 0 : 4.5);
      drawEdgeList(activeEdges, 'rgba(203, 178, 124, 0.62)', 2.0, 5.2);
      drawEdgeList(doneEdges, 'rgba(52, 211, 153, 0.52)', 1.9, 5.0);
      drawEdgeList(focusEdges, '#93c5fd', 2.6, 6.2);

      ctx.restore();
    }

    render({ fit = false } = {}) {
      const treeView = document.getElementById('task-tree-shell');
      const listView = document.getElementById('task-list-view');

      if (this.subview === 'tree') {
        if (treeView) treeView.style.display = 'block';
        if (listView) listView.style.display = 'none';
        this.renderTree({ fit });
      } else {
        if (treeView) treeView.style.display = 'none';
        if (listView) listView.style.display = 'block';
        this.closeDrawer();
        this.renderList();
      }
      this.updateStats();
    }

    renderTree({ fit = false } = {}) {
      const world = document.getElementById('task-tree-world');
      if (!world) return;

      this.visibleTasks = this.getFilteredTasks({ ignoreSearch: true });
      this.computeDynamicLayout(this.visibleTasks);

      world.innerHTML = '';
      this.nodeElements.clear();

      if (this.visibleTasks.length === 0) {
        world.innerHTML = `<div style="position:absolute;left:120px;top:120px;color:#8b949e;font-size:15px;">当前筛选条件下暂无任务，试试切换状态或取消「仅 Kappa」筛选。</div>`;
        this.drawCanvasEdges();
        return;
      }

      const frag = document.createDocumentFragment();

      // Section / Trader group headers
      this.layerLabels.forEach(lbl => {
        const div = document.createElement('div');
        div.className = lbl.type === 'trader-head' ? 'tt-trader-head' : 'tt-section-label';
        div.style.left = `${lbl.x}px`;
        div.style.top = `${lbl.y}px`;
        div.textContent = lbl.text;
        frag.appendChild(div);
      });

      // Task cards
      this.visibleTasks.forEach(task => {
        const id = String(task.id);
        const pos = this.layoutPos.get(id);
        if (!pos) return;

        const isDone = this.isTaskCompleted(id);
        const isProg = this.isTaskInProgress(id);
        const isAvail = this.isTaskAvailable(id);
        const fracLabel = this.getObjectiveFractionLabel(id);
        const el = document.createElement('div');
        el.className = 'tt-card' +
          (this.compactMode ? ' is-compact' : ' is-detailed') +
          (isDone ? ' is-completed' : isProg ? ' is-in-progress' : isAvail ? ' is-available' : ' is-locked') +
          (task.is_event ? ' is-event' : '') +
          (this.selectedTaskId === id ? ' is-selected' : '');

        el.id = `tree-node-${id}`;
        el.dataset.taskId = id;
        el.style.left = `${pos.x}px`;
        el.style.top = `${pos.y}px`;
        el.style.width = `${pos.w}px`;
        el.style.height = `${pos.h}px`;

        const objs = task.objectives || [];
        const objCount = objs.length;
        const objectivesHtml = !this.compactMode ? this.renderCardObjectivesHtml(task) : '';

        el.innerHTML = `
          <div class="tt-card-accent"></div>
          <div class="tt-card-main">
            <div class="tt-card-row1">
              <span class="tt-card-title" title="${task.title}">${task.title}</span>
              <button type="button" class="tt-check-btn ${isDone ? 'is-done' : ''}" data-complete-btn="${id}" title="${isDone ? '取消完成' : '标记完成'}">${isDone ? '✓' : ''}</button>
            </div>
            <div class="tt-card-row2">
              <span class="tt-pill tt-pill-lvl">${task.level || 'Lv.1'}</span>
              ${isProg ? `<span class="tt-pill tt-pill-progress">${fracLabel ? fracLabel : '进行中'}</span>` : ''}
              ${task.is_kappa ? '<span class="tt-pill tt-pill-kappa">Kappa</span>' : ''}
              ${task.is_season ? '<span class="tt-pill tt-pill-event">赛季</span>' : (task.is_event ? '<span class="tt-pill tt-pill-event">活动</span>' : '')}
              ${objCount > 0 ? `<span class="tt-meta-count">${objCount} 目标</span>` : ''}
            </div>
            ${objectivesHtml}
          </div>
        `;

        // Hover dependency highlight
        el.addEventListener('mouseenter', () => {
          this.hoveredTaskId = id;
          this.applyFocusChain(id);
        });
        el.addEventListener('mouseleave', () => {
          this.hoveredTaskId = null;
          this.applyFocusChain(this.selectedTaskId);
        });

        frag.appendChild(el);
        this.nodeElements.set(id, el);
      });

      world.appendChild(frag);

      // Event delegation inside world
      world.onclick = (e) => {
        const chkBtn = e.target.closest('[data-complete-btn]');
        if (chkBtn) {
          e.stopPropagation();
          this.toggleTaskCompleted(chkBtn.dataset.completeBtn);
          return;
        }
        const card = e.target.closest('.tt-card');
        if (card) {
          e.stopPropagation();
          this.openDrawer(card.dataset.taskId);
        }
      };

      if (this.searchQuery) {
        this.highlightSearchTree(this.searchQuery, { autoPan: false });
      }
      if (this.selectedTaskId && this.nodeElements.has(this.selectedTaskId)) {
        this.applyFocusChain(this.selectedTaskId);
      }
      if (fit) {
        this.fitView();
      } else {
        this.scheduleRender();
      }
    }

    applyFocusChain(taskId) {
      if (!taskId) {
        this.relatedSet.clear();
        this.nodeElements.forEach(el => {
          el.classList.remove('is-dimmed', 'is-chain-focus');
        });
        this.scheduleRender();
        return;
      }
      this.relatedSet = this.getRelatedChain(taskId);
      this.nodeElements.forEach((el, id) => {
        const inChain = this.relatedSet.has(id);
        el.classList.toggle('is-dimmed', !inChain);
        el.classList.toggle('is-chain-focus', inChain);
      });
      this.scheduleRender();
    }

    updateTreeNodeStates() {
      this.nodeElements.forEach((el, id) => {
        const isDone = this.isTaskCompleted(id);
        const isProg = this.isTaskInProgress(id);
        const isAvail = this.isTaskAvailable(id);
        el.classList.toggle('is-completed', isDone);
        el.classList.toggle('is-in-progress', isProg);
        el.classList.toggle('is-available', !isDone && !isProg && isAvail);
        el.classList.toggle('is-locked', !isDone && !isProg && !isAvail);
        el.classList.toggle('is-selected', this.selectedTaskId === id);

        const row2 = el.querySelector('.tt-card-row2');
        if (row2) {
          let progPill = row2.querySelector('.tt-pill-progress');
          if (isProg) {
            const fracLabel = this.getObjectiveFractionLabel(id);
            const labelText = fracLabel || '进行中';
            if (!progPill) {
              progPill = document.createElement('span');
              progPill.className = 'tt-pill tt-pill-progress';
              const lvlPill = row2.querySelector('.tt-pill-lvl');
              if (lvlPill && lvlPill.nextSibling) {
                row2.insertBefore(progPill, lvlPill.nextSibling);
              } else {
                row2.appendChild(progPill);
              }
            }
            progPill.textContent = labelText;
          } else if (progPill) {
            progPill.remove();
          }
        }

        const chk = el.querySelector('.tt-check-btn');
        if (chk) {
          chk.classList.toggle('is-done', isDone);
          chk.textContent = isDone ? '✓' : '';
          chk.title = isDone ? '取消完成' : '标记完成';
        }

        if (!this.compactMode) {
          const task = this.tasksMap.get(id);
          const objsBox = el.querySelector('.tt-card-objs');
          if (task && objsBox) {
            objsBox.outerHTML = this.renderCardObjectivesHtml(task);
          }
        }
      });
    }

    openDrawer(taskId) {
      const id = String(taskId);
      if (!this.tasksMap.has(id)) return;
      const filterPop = document.getElementById('task-filter-popover');
      const filterBtn = document.getElementById('task-filter-popover-btn');
      if (filterPop) filterPop.classList.remove('is-open');
      if (filterBtn) filterBtn.setAttribute('aria-expanded', 'false');

      this.selectedTaskId = id;
      this.updateTreeNodeStates();
      this.applyFocusChain(id);
      this.renderDrawerContent(id);

      const drawer = document.getElementById('task-detail-drawer');
      if (drawer) {
        drawer.classList.add('is-open');
        drawer.setAttribute('aria-hidden', 'false');
      }
    }

    closeDrawer() {
      this.selectedTaskId = null;
      const drawer = document.getElementById('task-detail-drawer');
      if (drawer) {
        drawer.classList.remove('is-open');
        drawer.setAttribute('aria-hidden', 'true');
      }
      this.updateTreeNodeStates();
      this.applyFocusChain(null);
    }

    renderDrawerContent(taskId) {
      const task = this.tasksMap.get(String(taskId));
      if (!task) return;
      const id = String(task.id);
      const isDone = this.isTaskCompleted(id);
      const isProg = this.isTaskInProgress(id);
      const isAvail = this.isTaskAvailable(id);
      const fracLabel = this.getObjectiveFractionLabel(id);
      const objProg = this.progress.objectives[id] || {};

      const avatarEl = document.getElementById('drawer-trader-avatar');
      if (avatarEl) {
        avatarEl.src = task.trader_avatar || '';
        avatarEl.style.display = task.trader_avatar ? 'block' : 'none';
      }

      const titleEl = document.getElementById('drawer-task-title');
      if (titleEl) titleEl.textContent = task.title;

      const badgesEl = document.getElementById('drawer-task-badges');
      if (badgesEl) {
        const statusColor = isDone ? '#34d399' : isProg ? '#38bdf8' : isAvail ? '#cbb27c' : '#94a3b8';
        const statusBg = isDone ? 'rgba(52,211,153,0.14)' : isProg ? 'rgba(56,189,248,0.14)' : isAvail ? 'rgba(203,178,124,0.14)' : 'rgba(148,163,184,0.12)';
        const statusLabel = isDone ? '已完成' : isProg ? (fracLabel ? `进行中 ${fracLabel}` : '进行中') : isAvail ? '可接取' : '前置锁定';
        badgesEl.innerHTML = `
          <span class="tt-pill tt-pill-lvl">${task.trader}</span>
          <span class="tt-pill tt-pill-lvl">${task.level || 'Lv.1'}</span>
          ${task.is_kappa ? '<span class="tt-pill tt-pill-kappa">Kappa</span>' : ''}
          ${task.is_season ? '<span class="tt-pill tt-pill-event">赛季</span>' : (task.is_event ? '<span class="tt-pill tt-pill-event">活动</span>' : '')}
          <span class="tt-pill" style="background:${statusBg};color:${statusColor};">${statusLabel}</span>
        `;
      }

      const bodyEl = document.getElementById('drawer-body');
      if (bodyEl) {
        const objs = task.objectives || [];
        const objTypes = task.objective_types || [];
        let doneObjCount = 0;
        const objHtml = objs.length > 0
          ? objs.map((txt, idx) => {
              const st = this.getObjectiveEntry(id, idx);
              if (st.done) doneObjCount++;
              const progBar = st.hasCount
                ? `<div class="obj-prog-wrap"><div class="obj-prog-track"><div class="obj-prog-fill ${st.done ? 'is-done' : ''}" style="width:${st.pct}%"></div></div><span class="obj-prog-num ${st.done ? 'is-done' : (st.current > 0 ? 'is-partial' : '')}">${st.fracText}${st.done ? ' ✓' : ''}</span></div>`
                : (st.done ? '<span class="obj-done-pill">已完成 ✓</span>' : '');
              return `
                <label class="drawer-obj-item ${st.done ? 'is-done' : (st.hasCount && st.current > 0 ? 'is-partial' : '')}">
                  <div class="drawer-obj-top">
                    <input type="checkbox" data-drawer-obj="${idx}" ${st.done ? 'checked' : ''}>
                    ${st.done ? '<span class="obj-done-tick" aria-hidden="true">✓</span>' : renderObjIcon(txt, objTypes[idx])}
                    <span class="drawer-obj-text">${txt}</span>
                  </div>
                  ${progBar}
                </label>
              `;
            }).join('')
          : '<div class="drawer-empty">暂无细分目标</div>';

        const parents = (this.parentsMap.get(id) || []).map(pid => this.tasksMap.get(pid)).filter(Boolean);
        const children = (this.childrenMap.get(id) || []).map(cid => this.tasksMap.get(cid)).filter(Boolean);

        const linkList = (list) => list.map(item => `
          <button type="button" class="drawer-rel-chip ${this.isTaskCompleted(item.id) ? 'is-done' : ''}" data-drawer-jump="${item.id}">
            <span>${this.isTaskCompleted(item.id) ? '✓' : '○'} ${item.title}</span>
            <small>${item.trader}</small>
          </button>
        `).join('');

        bodyEl.innerHTML = `
          <div class="drawer-section">
            <div class="drawer-sec-title">任务目标 (${doneObjCount}/${objs.length})</div>
            <div class="drawer-obj-list">${objHtml}</div>
          </div>
          ${parents.length > 0 ? `
          <div class="drawer-section">
            <div class="drawer-sec-title">前置任务 (${parents.length})</div>
            <div class="drawer-rel-list">${linkList(parents)}</div>
          </div>` : ''}
          ${children.length > 0 ? `
          <div class="drawer-section">
            <div class="drawer-sec-title">解锁后续 (${children.length})</div>
            <div class="drawer-rel-list">${linkList(children)}</div>
          </div>` : ''}
        `;

        bodyEl.querySelectorAll('[data-drawer-obj]').forEach(chk => {
          chk.addEventListener('change', () => {
            this.toggleObjective(id, parseInt(chk.dataset.drawerObj, 10));
          });
        });
        bodyEl.querySelectorAll('[data-drawer-jump]').forEach(btn => {
          btn.addEventListener('click', () => {
            this.selectTask(btn.dataset.drawerJump);
          });
        });
      }

      const wikiEl = document.getElementById('drawer-wiki-link');
      if (wikiEl) wikiEl.href = task.wiki_url || '#';

      const toggleBtn = document.getElementById('drawer-toggle-btn');
      if (toggleBtn) {
        toggleBtn.textContent = isDone ? '已完成（点击撤销）' : '标记为已完成';
        toggleBtn.classList.toggle('is-done-action', isDone);
        toggleBtn.onclick = () => this.toggleTaskCompleted(id);
      }
    }

    highlightSearchTree(query, { autoPan = true } = {}) {
      if (!query) {
        this.nodeElements.forEach(el => el.classList.remove('is-highlighted'));
        return;
      }

      let firstMatch = null;
      this.nodeElements.forEach((el, id) => {
        const task = this.tasksMap.get(id);
        const match = task && (
          (task.title || '').toLowerCase().includes(query) ||
          (task.objectives || []).some(o => o.toLowerCase().includes(query))
        );
        el.classList.toggle('is-highlighted', !!match);
        if (match && !firstMatch) firstMatch = id;
      });

      if (autoPan && firstMatch) {
        const pos = this.layoutPos.get(firstMatch);
        if (pos) this.focusCoordinates(pos.x, pos.y, pos.w, pos.h);
      }
    }

    focusCoordinates(x, y, w = 236, h = 74) {
      const vw = this.viewW || 1200;
      const vh = this.viewH || 700;
      this.scale = Math.max(this.scale, 0.85);
      this.tx = vw / 2 - (x + w / 2) * this.scale;
      this.ty = vh / 2 - (y + h / 2) * this.scale;
      this.clampPan();
      this.scheduleRender();
    }

    selectTask(taskId) {
      const id = String(taskId);
      const task = this.tasksMap.get(id);
      if (!task) return;

      if (this.filterTrader !== 'all' && this.filterTrader !== task.trader) {
        this.setTrader(task.trader, { fit: false });
      }
      if (this.subview !== 'tree') {
        this.subview = 'tree';
        this.saveUiPrefs();
        document.querySelectorAll('[data-task-subview]').forEach(p => p.classList.toggle('is-active', p.dataset.taskSubview === 'tree'));
        this.render({ fit: false });
      }
      const pos = this.layoutPos.get(id);
      if (pos) {
        this.focusCoordinates(pos.x, pos.y, pos.w, pos.h);
      }
      this.openDrawer(id);
    }

    renderList() {
      const container = document.getElementById('task-list-grid');
      if (!container) return;

      const filtered = this.getFilteredTasks();

      if (filtered.length === 0) {
        container.innerHTML = `<div style="grid-column: 1/-1; text-align:center; padding:40px; color:var(--text-muted);">
          未找到符合筛选条件的任务
        </div>`;
        return;
      }

      container.innerHTML = filtered.map(t => {
        const id = String(t.id);
        const isDone = this.isTaskCompleted(id);
        const isProg = this.isTaskInProgress(id);
        const isAvail = this.isTaskAvailable(id);
        const fracLabel = this.getObjectiveFractionLabel(id);
        const objProgress = this.progress.objectives[id] || {};

        const objTypes = t.objective_types || [];
        let listDoneCount = 0;
        const objectivesHtml = (t.objectives || []).map((obj, idx) => {
          const st = this.getObjectiveEntry(id, idx);
          if (st.done) listDoneCount++;
          const progBar = st.hasCount
            ? `<div class="obj-prog-wrap"><div class="obj-prog-track"><div class="obj-prog-fill ${st.done ? 'is-done' : ''}" style="width:${st.pct}%"></div></div><span class="obj-prog-num ${st.done ? 'is-done' : (st.current > 0 ? 'is-partial' : '')}">${st.fracText}${st.done ? ' ✓' : ''}</span></div>`
            : (st.done ? '<span class="obj-done-pill">✓</span>' : '');
          return `
            <label class="objective-item ${st.done ? 'is-done' : (st.hasCount && st.current > 0 ? 'is-partial' : '')}">
              <div class="drawer-obj-top">
                <input type="checkbox" data-task-id="${id}" data-obj-idx="${idx}" ${st.done ? 'checked' : ''}>
                ${st.done ? '<span class="obj-done-tick" aria-hidden="true">✓</span>' : renderObjIcon(obj, objTypes[idx])}
                <span class="drawer-obj-text">${obj}</span>
              </div>
              ${progBar}
            </label>
          `;
        }).join('');

        const badgeBg = isDone ? 'rgba(52,211,153,0.14)' : isProg ? 'rgba(56,189,248,0.14)' : isAvail ? 'rgba(203,178,124,0.14)' : 'rgba(148,163,184,0.12)';
        const badgeColor = isDone ? '#34d399' : isProg ? '#38bdf8' : isAvail ? '#cbb27c' : '#94a3b8';
        const badgeText = isDone ? '已完成' : isProg ? (fracLabel ? `进行中 ${fracLabel}` : '进行中') : isAvail ? '可接取' : '前置锁定';

        return `
          <div class="task-card ${isDone ? 'is-completed' : isProg ? 'is-in-progress' : ''}" id="list-card-${id}">
            <div class="task-card-header">
              <div class="task-card-trader">
                <img src="${t.trader_avatar}" alt="${t.trader}" onerror="this.style.display='none'">
                <div class="task-card-title-wrap">
                  <h3>${t.title}</h3>
                  <div class="task-card-badges">
                    <span class="badge-tag badge-level">${t.level || 'Lv.1'}</span>
                    <span class="badge-tag badge-level">${t.trader}</span>
                    ${t.is_kappa ? '<span class="badge-tag badge-kappa">Kappa</span>' : ''}
                    ${t.is_season ? '<span class="badge-tag badge-event">赛季</span>' : (t.is_event ? '<span class="badge-tag badge-event">活动</span>' : '')}
                  </div>
                </div>
              </div>
              <span class="badge-tag" style="background:${badgeBg}; color:${badgeColor};">
                ${badgeText}
              </span>
            </div>

            <div class="task-card-objectives">${objectivesHtml}</div>

            <div class="task-card-actions">
              <span style="font-size:12px;color:var(--text-muted);">
                ${t.objectives ? `${listDoneCount} / ${t.objectives.length} 目标完成` : ''}
              </span>
              <button type="button" class="btn-toggle-task" data-list-toggle="${id}">
                ${isDone ? '✔ 取消完成' : '一键完成任务'}
              </button>
            </div>
          </div>
        `;
      }).join('');

      container.querySelectorAll('[data-list-toggle]').forEach(btn => {
        btn.addEventListener('click', () => this.toggleTaskCompleted(btn.dataset.listToggle));
      });
      container.querySelectorAll('input[data-obj-idx]').forEach(chk => {
        chk.addEventListener('change', () => this.toggleObjective(chk.dataset.taskId, parseInt(chk.dataset.objIdx, 10)));
      });
    }

    updateStats() {
      const modeTasks = this.getModeTasks();
      const modeIds = new Set(modeTasks.map(t => String(t.id)));
      const completedCount = Object.keys(this.progress.completed).filter(k => this.progress.completed[k] && modeIds.has(k)).length;
      const activeCount = Object.keys(this.progress.active || {}).filter(k => this.progress.active[k] && !this.progress.completed[k] && modeIds.has(k)).length;
      const totalCount = modeTasks.length || 524;
      const percent = totalCount > 0 ? ((completedCount / totalCount) * 100).toFixed(1) : '0.0';
      const modeName = window.TarkovStore?.MODE_META?.[this.filterMode]?.label || this.filterMode.toUpperCase();

      const label = document.getElementById('task-progress-label');
      const fill = document.getElementById('task-progress-fill');
      const modeBadge = document.getElementById('rail-mode-label');
      if (modeBadge) {
        modeBadge.textContent = `${modeName} · ${totalCount} 任务`;
      }
      if (label) {
        label.textContent = `已完成 ${completedCount} / ${totalCount} (${percent}%)` + (activeCount > 0 ? ` · 进行中 ${activeCount}` : '');
      }
      if (fill) {
        fill.style.width = `${percent}%`;
      }
    }
  }

  window.TaskViewer = TaskViewer;
})();
