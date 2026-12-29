import { app, BrowserWindow, ipcMain } from 'electron'
import { join } from 'path'
import { engineManager } from './windows/engineManager'
import { registerIpcHandlers } from './ipc/handlers'
import { setupSecurity } from './security/setup'

const isDev = process.env.NODE_ENV === 'development'

let mainWindow: BrowserWindow | null = null

async function createMainWindow(): Promise<void> {
  setupSecurity()

  mainWindow = new BrowserWindow({
    width: 1280,
    height: 800,
    minWidth: 1024,
    minHeight: 600,
    title: 'TallyBridge',
    webPreferences: {
      preload: join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  })

  if (isDev) {
    await mainWindow.loadURL('http://localhost:5173')
    mainWindow.webContents.openDevTools()
  } else {
    await mainWindow.loadFile(join(__dirname, '../dist/index.html'))
  }

  mainWindow.on('closed', () => {
    mainWindow = null
  })
}

app.whenReady().then(async () => {
  registerIpcHandlers(ipcMain)

  // Start the Python engine
  await engineManager.start()

  await createMainWindow()

  app.on('activate', async () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      await createMainWindow()
    }
  })
})

app.on('window-all-closed', async () => {
  await engineManager.stop()
  if (process.platform !== 'darwin') {
    app.quit()
  }
})

app.on('before-quit', async () => {
  await engineManager.stop()
})
