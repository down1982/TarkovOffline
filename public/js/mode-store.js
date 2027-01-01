/**
 * TarkovOffline - Per-Mode Progress Store (PvE / PvP / PvPS Seasonal)
 * Progress is strictly scoped to a single game mode; there is no "all-modes" progress.
 */
(function () {
  'use strict';

  const VALID_MODES = ['pve', 'pvp', 'pvps'];
  const MODE_META = {
    pve: { id: 'pve', label: 'PvE', fullLabel: 'PvE 永久模式' },
    pvp: { id: 'pvp', label: 'PvP', fullLabel: 'PvP 常驻模式' },
    pvps: { id: 'pvps', label: 'PvPS', fullLabel: 'PvPS 赛季模式' }
  };

  const ACTIVE_MODE_KEY = 'tarkov_offline_active_mode';
  const UI_PREFS_KEY = 'tarkov_offline_ui_prefs_v1';

  const DEFAULT_UI_PREFS = {
    activeView: 'view-tasks',
    tasks: {
      subview: 'tree',
      filterTrader: 'Prapor',
      filterStatus: 'all',
      onlySeason: false,
      onlyKappa: false,
      hideCompleted: false,
      compactMode: true
    },
    hideout: {
      subview: 'stations',
      matFilter: 'all'
    },
    collection: {
      subview: 'audit',
      activeFilter: 'all'
    }
  };

  function normalizeMode(mode) {
    const m = String(mode || '').toLowerCase().trim();
    if (m === 'pvp-season' || m === 'seasonal' || m === 'season' || m === 'pvps') return 'pvps';
    if (m === 'regular' || m === 'pvp') return 'pvp';
    return 'pve';
  }

  function keysFor(mode) {
    const m = normalizeMode(mode);
    if (m === 'pve') {
      // Preserve legacy keys for existing PvE saves
      return {
        tasks: 'tarkov_offline_task_progress_v2',
        hideout: 'tarkov_offline_hideout_progress',
        stash: 'tarkov_offline_collection_stash'
      };
    }
    return {
      tasks: `tarkov_offline_${m}_task_progress_v2`,
      hideout: `tarkov_offline_${m}_hideout_progress`,
      stash: `tarkov_offline_${m}_collection_stash`
    };
  }

  function safeParse(raw, fallback) {
    if (!raw) return fallback;
    try {
      const parsed = JSON.parse(raw);
      return (parsed && typeof parsed === 'object') ? parsed : fallback;
    } catch (_) {
      return fallback;
    }
  }

  function defaultTaskProgress(mode) {
    return {
      completed: {},
      active: {},
      objectives: {},
      objectiveProgress: {},
      mode: normalizeMode(mode),
      faction: 'all'
    };
  }

  function defaultHideoutProgress() {
    return { stations: {}, items: {} };
  }

  function normalizeSingleTaskPayload(rawTasks, scanMeta, mode) {
    const m = normalizeMode(mode);
    const out = defaultTaskProgress(m);
    if (rawTasks && typeof rawTasks === 'object') {
      if (rawTasks.completed && typeof rawTasks.completed === 'object') out.completed = { ...rawTasks.completed };
      if (rawTasks.active && typeof rawTasks.active === 'object') out.active = { ...rawTasks.active };
      if (rawTasks.objectives && typeof rawTasks.objectives === 'object') out.objectives = { ...rawTasks.objectives };
      if (rawTasks.objectiveProgress && typeof rawTasks.objectiveProgress === 'object') {
        out.objectiveProgress = { ...rawTasks.objectiveProgress };
      }
      if (rawTasks.faction) out.faction = rawTasks.faction;
    }
    if (scanMeta && typeof scanMeta === 'object') {
      if (scanMeta.activeTasks && typeof scanMeta.activeTasks === 'object') {
        Object.keys(scanMeta.activeTasks).forEach((tid) => {
          out.active[tid] = true;
        });
      }
      if (scanMeta.objectiveProgress && typeof scanMeta.objectiveProgress === 'object') {
        Object.entries(scanMeta.objectiveProgress).forEach(([tid, list]) => {
          if (Array.isArray(list)) out.objectiveProgress[tid] = list;
        });
      }
    }
    return out;
  }

  const TarkovStore = {
    VALID_MODES,
    MODE_META,
    normalizeMode,
    keysFor,

    getActiveMode() {
      const saved = localStorage.getItem(ACTIVE_MODE_KEY);
      return VALID_MODES.includes(saved) ? saved : 'pve';
    },

    setActiveMode(mode) {
      const m = normalizeMode(mode);
      localStorage.setItem(ACTIVE_MODE_KEY, m);
      document.documentElement.dataset.mode = m;
      return m;
    },

    loadUiPrefs() {
      const saved = safeParse(localStorage.getItem(UI_PREFS_KEY), {});
      return {
        activeView: typeof saved.activeView === 'string' ? saved.activeView : DEFAULT_UI_PREFS.activeView,
        tasks: { ...DEFAULT_UI_PREFS.tasks, ...(saved.tasks && typeof saved.tasks === 'object' ? saved.tasks : {}) },
        hideout: { ...DEFAULT_UI_PREFS.hideout, ...(saved.hideout && typeof saved.hideout === 'object' ? saved.hideout : {}) },
        collection: { ...DEFAULT_UI_PREFS.collection, ...(saved.collection && typeof saved.collection === 'object' ? saved.collection : {}) }
      };
    },

    saveUiPrefs(patch) {
      if (!patch || typeof patch !== 'object') return this.loadUiPrefs();
      const cur = this.loadUiPrefs();
      const next = {
        activeView: typeof patch.activeView === 'string' ? patch.activeView : cur.activeView,
        tasks: patch.tasks ? { ...cur.tasks, ...patch.tasks } : cur.tasks,
        hideout: patch.hideout ? { ...cur.hideout, ...patch.hideout } : cur.hideout,
        collection: patch.collection ? { ...cur.collection, ...patch.collection } : cur.collection
      };
      try {
        localStorage.setItem(UI_PREFS_KEY, JSON.stringify(next));
      } catch (e) {
        console.warn('Failed to save UI prefs:', e);
      }
      return next;
    },

    loadTasks(mode = this.getActiveMode()) {
      const m = normalizeMode(mode);
      const keys = keysFor(m);
      const raw = safeParse(localStorage.getItem(keys.tasks), null);
      return normalizeSingleTaskPayload(raw, null, m);
    },

    saveTasks(progress, mode = this.getActiveMode()) {
      const m = normalizeMode(mode);
      const keys = keysFor(m);
      localStorage.setItem(keys.tasks, JSON.stringify({ ...progress, mode: m }));
    },

    loadHideout(mode = this.getActiveMode()) {
      const keys = keysFor(mode);
      const raw = safeParse(localStorage.getItem(keys.hideout), null);
      return {
        stations: (raw && raw.stations && typeof raw.stations === 'object') ? { ...raw.stations } : {},
        items: (raw && raw.items && typeof raw.items === 'object') ? { ...raw.items } : {}
      };
    },

    saveHideout(progress, mode = this.getActiveMode()) {
      const keys = keysFor(mode);
      localStorage.setItem(keys.hideout, JSON.stringify(progress || defaultHideoutProgress()));
    },

    loadStash(mode = this.getActiveMode()) {
      const keys = keysFor(mode);
      const raw = safeParse(localStorage.getItem(keys.stash), {});
      return (raw && typeof raw === 'object') ? { ...raw } : {};
    },

    saveStash(stash, mode = this.getActiveMode()) {
      const keys = keysFor(mode);
      localStorage.setItem(keys.stash, JSON.stringify(stash || {}));
    },

    hasAnyProgress() {
      return VALID_MODES.some((m) => {
        const t = this.loadTasks(m);
        const h = this.loadHideout(m);
        const s = this.loadStash(m);
        const hasTask = Object.values(t.completed).some(Boolean) || Object.values(t.active).some(Boolean);
        const hasHideout = Object.values(h.stations).some(v => Number(v) > 0);
        const hasStash = Object.values(s).some(v => Number(v) > 0);
        return hasTask || hasHideout || hasStash;
      });
    },

    clearMode(mode = this.getActiveMode()) {
      const keys = keysFor(mode);
      localStorage.removeItem(keys.tasks);
      localStorage.removeItem(keys.hideout);
      localStorage.removeItem(keys.stash);
    },

    exportBackup() {
      const activeMode = this.getActiveMode();
      const modes = {};
      VALID_MODES.forEach((m) => {
        modes[m] = {
          tasks: this.loadTasks(m),
          hideout: this.loadHideout(m),
          stash: this.loadStash(m)
        };
      });
      return {
        version: '2.1',
        exportedAt: new Date().toISOString(),
        activeMode,
        // Keep top-level PvE fields for backward compatibility with v2.0 tools
        tasks: modes.pve.tasks,
        hideout: modes.pve.hideout,
        stash: modes.pve.stash,
        modes
      };
    },

    importBackup(rawData) {
      if (!rawData || typeof rawData !== 'object') {
        throw new Error('备份内容不是有效的 JSON 对象');
      }

      // 1. Multi-mode v2.1 backup
      if (rawData.modes && typeof rawData.modes === 'object') {
        VALID_MODES.forEach((m) => {
          const entry = rawData.modes[m];
          if (!entry || typeof entry !== 'object') return;
          if (entry.tasks) this.saveTasks(normalizeSingleTaskPayload(entry.tasks, entry.scanMeta, m), m);
          if (entry.hideout) this.saveHideout(entry.hideout, m);
          if (entry.stash) this.saveStash(entry.stash, m);
        });
        if (rawData.activeMode && VALID_MODES.includes(normalizeMode(rawData.activeMode))) {
          this.setActiveMode(rawData.activeMode);
        }
        return this.getActiveMode();
      }

      // 2. External tarkov_progress_v1 format
      const looksLikeWebExport = !rawData.version && (rawData.mode || rawData.items) && !rawData.stash;
      if (looksLikeWebExport) {
        const targetMode = normalizeMode(rawData.mode || 'pvp');
        const completed = {};
        const objectives = {};
        if (rawData.tasks && typeof rawData.tasks === 'object') {
          Object.entries(rawData.tasks).forEach(([tid, tVal]) => {
            if (tVal && tVal.status === 'completed') completed[tid] = true;
            if (tVal && tVal.objectives) objectives[tid] = tVal.objectives;
          });
        }
        const stations = {};
        if (rawData.hideout && typeof rawData.hideout === 'object') {
          Object.entries(rawData.hideout).forEach(([hid, hVal]) => {
            if (hVal && typeof hVal.level === 'number') stations[hid] = hVal.level;
          });
        }
        const stash = {};
        if (rawData.items && typeof rawData.items === 'object') {
          Object.entries(rawData.items).forEach(([iid, iVal]) => {
            if (iVal && typeof iVal.qty === 'number' && iVal.qty > 0) stash[iid] = iVal.qty;
          });
        }
        this.saveTasks(normalizeSingleTaskPayload({ completed, objectives }, null, targetMode), targetMode);
        this.saveHideout({ stations, items: stash }, targetMode);
        this.saveStash(stash, targetMode);
        return targetMode;
      }

      // 3. Single-mode v2.0 backup (including scan_steam_screenshots output)
      const targetMode = normalizeMode(rawData.tasks?.mode || rawData.activeMode || 'pve');
      if (rawData.tasks || rawData.scanMeta) {
        this.saveTasks(normalizeSingleTaskPayload(rawData.tasks, rawData.scanMeta, targetMode), targetMode);
      }
      if (rawData.hideout) {
        this.saveHideout(rawData.hideout, targetMode);
      }
      if (rawData.stash) {
        this.saveStash(rawData.stash, targetMode);
      }
      return targetMode;
    }
  };

  window.TarkovStore = TarkovStore;
})();
