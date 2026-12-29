import { app } from 'electron'
import { join } from 'path'
import { readFileSync, writeFileSync, existsSync } from 'fs'

interface AppSettings {
  enginePort: number
  tallyHost: string
  tallyPort: number
  theme: 'light' | 'dark' | 'system'
  autoStartEngine: boolean
  cloudEnabled: boolean
}

const defaults: AppSettings = {
  enginePort: 8765,
  tallyHost: '127.0.0.1',
  tallyPort: 9000,
  theme: 'system',
  autoStartEngine: true,
  cloudEnabled: false,
}

class SettingsStore {
  private readonly path: string
  private data: AppSettings

  constructor() {
    this.path = join(app.getPath('userData'), 'settings.json')
    this.data = this.load()
  }

  private load(): AppSettings {
    try {
      if (existsSync(this.path)) {
        const raw = readFileSync(this.path, 'utf-8')
        return { ...defaults, ...JSON.parse(raw) }
      }
    } catch {
      // Fall through to defaults
    }
    return { ...defaults }
  }

  getAll(): AppSettings {
    return { ...this.data }
  }

  setAll(settings: unknown): void {
    this.data = { ...defaults, ...(settings as Partial<AppSettings>) }
    writeFileSync(this.path, JSON.stringify(this.data, null, 2), 'utf-8')
  }

  get<K extends keyof AppSettings>(key: K): AppSettings[K] {
    return this.data[key]
  }
}

export const settingsStore = new SettingsStore()
