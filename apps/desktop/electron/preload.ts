import { contextBridge, ipcRenderer } from 'electron'

/**
 * Exposes a restricted API surface to the renderer process.
 * Never expose arbitrary shell, filesystem or Node.js APIs here.
 */
contextBridge.exposeInMainWorld('tallyBridge', {
  // Engine status
  getEngineStatus: () => ipcRenderer.invoke('engine:status'),

  // File operations (path-validated on the main side)
  selectFile: (options: Electron.OpenDialogOptions) =>
    ipcRenderer.invoke('dialog:openFile', options),

  // Settings
  getSettings: () => ipcRenderer.invoke('settings:get'),
  saveSettings: (settings: unknown) => ipcRenderer.invoke('settings:save', settings),

  // App info
  getVersion: () => ipcRenderer.invoke('app:version'),

  // Notifications
  showNotification: (title: string, body: string) =>
    ipcRenderer.invoke('notification:show', { title, body }),

  // Events from main → renderer
  onEngineReady: (callback: () => void) => {
    ipcRenderer.on('engine:ready', callback)
    return () => ipcRenderer.removeListener('engine:ready', callback)
  },
  onEngineError: (callback: (error: string) => void) => {
    ipcRenderer.on('engine:error', (_event, error) => callback(error))
    return () => ipcRenderer.removeListener('engine:error', callback)
  },
})
