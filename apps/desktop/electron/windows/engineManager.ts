import { ChildProcess, spawn } from 'child_process'
import { join } from 'path'
import { app } from 'electron'

type EngineStatus = 'stopped' | 'starting' | 'running' | 'error'

class EngineManager {
  private process: ChildProcess | null = null
  private status: EngineStatus = 'stopped'
  private readonly port = 8765

  async start(): Promise<void> {
    if (this.status === 'running' || this.status === 'starting') return

    this.status = 'starting'

    const enginePath = app.isPackaged
      ? join(process.resourcesPath, 'engine')
      : join(__dirname, '../../../../engine')

    const pythonBin = app.isPackaged
      ? join(enginePath, 'venv', 'Scripts', 'python.exe')
      : 'python'

    const scriptPath = join(enginePath, 'app', 'main.py')

    this.process = spawn(pythonBin, [scriptPath, '--port', String(this.port)], {
      cwd: enginePath,
      env: {
        ...process.env,
        ENGINE_PORT: String(this.port),
        ENGINE_HOST: '127.0.0.1',
      },
    })

    this.process.stdout?.on('data', (data: Buffer) => {
      console.log('[Engine]', data.toString())
      if (data.toString().includes('Application startup complete')) {
        this.status = 'running'
      }
    })

    this.process.stderr?.on('data', (data: Buffer) => {
      console.error('[Engine Error]', data.toString())
    })

    this.process.on('exit', (code) => {
      console.log(`[Engine] exited with code ${code}`)
      this.status = code === 0 ? 'stopped' : 'error'
    })
  }

  async stop(): Promise<void> {
    if (this.process && !this.process.killed) {
      this.process.kill('SIGTERM')
      this.process = null
    }
    this.status = 'stopped'
  }

  getStatus(): EngineStatus {
    return this.status
  }

  getPort(): number {
    return this.port
  }
}

export const engineManager = new EngineManager()
