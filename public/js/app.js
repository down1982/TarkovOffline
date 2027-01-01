(function () {
  'use strict';

  document.addEventListener('DOMContentLoaded', async () => {
    const store = window.TarkovStore;
    const navTabs = document.querySelectorAll('.nav-tab');
    const viewContainers = document.querySelectorAll('.view-container');
    const modeButtons = document.querySelectorAll('[data-global-mode]');

    let currentView = 'view-tasks';

    // Apply initial mode immediately before rendering
    const initialMode = store.setActiveMode(store.getActiveMode());

    const taskViewer = new window.TaskViewer();
    const hideoutViewer = new window.HideoutViewer();
    const itemDetailModal = window.ItemDetailModalClass ? new window.ItemDetailModalClass() : null;
    window.ItemDetailModal = itemDetailModal;
    const boxAudit = window.BoxAuditController ? new window.BoxAuditController() : null;
    const collectionViewer = new window.CollectionViewer();
    const commandPalette = new window.CommandPalette();
    const scannerController = new window.ScannerController();
    const serverSync = window.ServerSync ? new window.ServerSync({ deferHealth: true }) : null;
    const gdriveSync = window.GDriveSync ? new window.GDriveSync() : null;

    function syncModeButtonsUI(mode) {
      modeButtons.forEach((btn) => {
        const active = btn.dataset.globalMode === mode;
        btn.classList.toggle('is-active', active);
        btn.setAttribute('aria-pressed', active ? 'true' : 'false');
      });
      const resetModeLabel = document.getElementById('reset-mode-label');
      if (resetModeLabel && store.MODE_META[mode]) {
        resetModeLabel.textContent = store.MODE_META[mode].fullLabel;
      }
    }

    function setGameMode(mode, { fit = true } = {}) {
      const m = store.setActiveMode(mode);
      syncModeButtonsUI(m);

      taskViewer.setMode(m, { fit });
      hideoutViewer.loadProgress();
      hideoutViewer.render();
      collectionViewer.refresh();
      if (boxAudit) boxAudit.loadList();
    }

    function exportBackupData() {
      return store.exportBackup();
    }

    function applyBackupData(rawData, options = {}) {
      store.importBackup(rawData);
      const activeMode = store.getActiveMode();
      syncModeButtonsUI(activeMode);

      taskViewer.setMode(activeMode, { fit: false });
      hideoutViewer.loadProgress();
      hideoutViewer.render();
      collectionViewer.refresh();
      if (boxAudit) boxAudit.loadList();

      window.dispatchEvent(new CustomEvent('tarkov:progress-changed', {
        detail: { module: 'backup', source: options.source || 'manual-import' }
      }));
    }

    function switchView(targetViewId, { persist = true } = {}) {
      const validIds = new Set(Array.from(viewContainers).map(v => v.id));
      const resolved = validIds.has(targetViewId) ? targetViewId : 'view-tasks';
      currentView = resolved;
      if (persist && store && typeof store.saveUiPrefs === 'function') {
        store.saveUiPrefs({ activeView: resolved });
      }
      navTabs.forEach((tab) => {
        tab.classList.toggle('is-active', tab.dataset.target === resolved);
      });
      viewContainers.forEach((view) => {
        view.classList.toggle('is-active', view.id === resolved);
      });

      if (resolved === 'view-tasks') {
        taskViewer.render();
      } else if (resolved === 'view-hideout') {
        hideoutViewer.render();
      } else if (resolved === 'view-collection') {
        collectionViewer.refresh();
      }
    }

    window.app = {
      switchTab: switchView,
      setGameMode,
      getGameMode: () => store.getActiveMode(),
      taskViewer,
      hideoutViewer,
      boxAudit,
      itemDetailModal,
      collectionViewer,
      commandPalette,
      scannerController,
      serverSync,
      gdriveSync,
      exportBackupData,
      applyBackupData
    };

    syncModeButtonsUI(initialMode);

    modeButtons.forEach((btn) => {
      btn.addEventListener('click', () => {
        const nextMode = btn.dataset.globalMode;
        if (nextMode && nextMode !== store.getActiveMode()) {
          setGameMode(nextMode, { fit: true });
        }
      });
    });

    await Promise.all([
      taskViewer.init(),
      hideoutViewer.init(),
      collectionViewer.init()
    ]);

    if (window.initAllCustomSelects) {
      window.initAllCustomSelects();
    }

    // Check private server health after viewers & window.app are ready
    if (serverSync && typeof serverSync.checkHealth === 'function') {
      serverSync.checkHealth();
    }

    navTabs.forEach((tab) => {
      tab.addEventListener('click', () => {
        const target = tab.dataset.target;
        if (target) switchView(target);
      });
    });

    const savedView = store && typeof store.loadUiPrefs === 'function'
      ? store.loadUiPrefs().activeView
      : 'view-tasks';
    switchView(savedView, { persist: false });

    const spotlightBtn = document.getElementById('header-spotlight-btn');
    if (spotlightBtn) {
      spotlightBtn.addEventListener('click', () => commandPalette.open());
    }

    // Register Service Worker
    if ('serviceWorker' in navigator) {
      navigator.serviceWorker.register('./sw.js').catch((err) => {
        console.warn('[EFT Tactical] Service Worker registration failed:', err);
      });
    }

    // Backup / Export / Restore / Reset (current mode)
    const exportBtn = document.getElementById('export-backup-btn');
    const importBtn = document.getElementById('import-backup-btn');
    const fileInput = document.getElementById('backup-file-input');
    const resetAllBtn = document.getElementById('reset-all-btn');
    const backupStatus = document.getElementById('backup-status-text');

    if (exportBtn) {
      exportBtn.addEventListener('click', () => {
        const backupData = exportBackupData();
        const jsonStr = JSON.stringify(backupData, null, 2);
        const blob = new Blob([jsonStr], { type: 'application/json' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `tarkov_progress_${new Date().toISOString().slice(0, 10)}.json`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);

        if (backupStatus) {
          backupStatus.textContent = `已导出全模式（PvE / PvP / PvPS）进度备份 · ${new Date().toLocaleTimeString()}`;
          backupStatus.style.color = '#34d399';
        }
      });
    }

    if (importBtn && fileInput) {
      importBtn.addEventListener('click', () => fileInput.click());
      fileInput.addEventListener('change', (e) => {
        const file = e.target.files && e.target.files[0];
        if (!file) return;
        const reader = new FileReader();
        reader.onload = (event) => {
          try {
            const data = JSON.parse(event.target.result);
            applyBackupData(data, { source: 'manual-import' });
            if (backupStatus) {
              backupStatus.textContent = '备份导入成功，任务、藏身处与留物进度已同步。';
              backupStatus.style.color = '#34d399';
            }
          } catch (err) {
            if (backupStatus) {
              backupStatus.textContent = `导入失败：${err.message}`;
              backupStatus.style.color = '#f87171';
            }
          }
        };
        reader.readAsText(file);
        fileInput.value = '';
      });
    }

    if (resetAllBtn) {
      resetAllBtn.addEventListener('click', () => {
        const curMode = store.getActiveMode();
        const modeTitle = store.MODE_META[curMode]?.fullLabel || curMode;
        if (!confirm(`确定要清空【${modeTitle}】下的所有任务、藏身处与留物记录吗？其他模式的数据不会受影响。`)) {
          return;
        }
        store.clearMode(curMode);
        taskViewer.setMode(curMode, { fit: false });
        hideoutViewer.loadProgress();
        hideoutViewer.render();
        collectionViewer.refresh();

        window.dispatchEvent(new CustomEvent('tarkov:progress-changed', { detail: { module: 'reset' } }));

        if (backupStatus) {
          backupStatus.textContent = `已清空【${modeTitle}】本地进度。`;
          backupStatus.style.color = '#94a3b8';
        }
      });
    }
  });
})();
