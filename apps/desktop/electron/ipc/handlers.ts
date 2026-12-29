import { app, dialog, Notification, IpcMain } from 'electron'
import { engineManager } from '../windows/engineManager'
import { settingsStore } from '../windows/settingsStore'

export function registerIpcHandlers(ipcMain: IpcMain): void {
  // Engine status
  ipcMain.handle('engine:status', () => engineManager.getStatus())

  // App version
  ipcMain.handle('app:version', () => app.getVersion())

  // File dialog — only open dialogs, never execute the returned path directly
  ipcMain.handle('dialog:openFile', async (_event, options: Electron.OpenDialogOptions) => {
    const result = await dialog.showOpenDialog({
      properties: ['openFile'],
      ...options,
    })
    if (result.canceled) return null
    return result.filePaths[0] ?? null
  })

  // Settings
  ipcMain.handle('settings:get', () => settingsStore.getAll())
  ipcMain.handle('settings:save', (_event, settings: unknown) => {
    settingsStore.setAll(settings)
    return true
  })

  // Notifications
  ipcMain.handle('notification:show', (_event, { title, body }: { title: string; body: string }) => {
    if (Notification.isSupported()) {
      new Notification({ title, body }).show()
    }
  })
}
