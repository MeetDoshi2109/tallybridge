import { useEngineStatus } from '../hooks/useEngineStatus'
import { clsx } from 'clsx'

export default function TopBar() {
  const { status } = useEngineStatus()

  return (
    <header className="flex h-16 items-center justify-between border-b border-gray-200 bg-white px-6">
      <div />
      <div className="flex items-center gap-3">
        <span className="text-xs text-gray-500">Engine</span>
        <span
          className={clsx(
            'inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium',
            status === 'running'  && 'bg-green-100 text-green-700',
            status === 'starting' && 'bg-yellow-100 text-yellow-700',
            status === 'error'    && 'bg-red-100 text-red-700',
            status === 'stopped'  && 'bg-gray-100 text-gray-600',
          )}
        >
          <span
            className={clsx(
              'h-1.5 w-1.5 rounded-full',
              status === 'running'  && 'bg-green-500',
              status === 'starting' && 'bg-yellow-500',
              status === 'error'    && 'bg-red-500',
              status === 'stopped'  && 'bg-gray-400',
            )}
          />
          {status}
        </span>
      </div>
    </header>
  )
}
