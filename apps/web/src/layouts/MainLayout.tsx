import { Outlet } from 'react-router-dom'
import Sidebar from '../components/Sidebar'
import TopBar from '../components/TopBar'
import PushStatusBar from '../components/PushStatusBar'
import DuplicatePrompt from '../components/DuplicatePrompt'
import { useAppStore } from '../store/appStore'
import { useCompanyLedgerSync } from '../hooks/useCompanyLedgerSync'

export default function MainLayout() {
  const { activeCompany } = useAppStore()
  // Keep bank accounts + ledger options aligned with the active Tally company.
  useCompanyLedgerSync(activeCompany)

  return (
    <div className="relative flex min-h-dvh flex-col bg-[#f5f7fb] lg:flex-row print:block print:min-h-0">
      {/* Ambient background wash — fixed so it always fills the viewport */}
      <div aria-hidden className="pointer-events-none fixed inset-0 z-0 overflow-hidden print:hidden">
        <div className="absolute -top-48 left-1/3 h-[28rem] w-[28rem] rounded-full bg-brand-200/25 blur-[130px]" />
        <div className="absolute bottom-[-6rem] right-[-4rem] h-[24rem] w-[24rem] rounded-full bg-indigo-200/20 blur-[130px]" />
      </div>

      <Sidebar />

      <div className="relative z-10 flex min-w-0 flex-1 flex-col print:block">
        <TopBar />
        <main className="flex-1 px-4 pb-12 pt-6 sm:px-6 lg:px-8 print:p-0">
          <div className="mx-auto w-full max-w-[1440px] animate-fade-in">
            <PushStatusBar />
            <DuplicatePrompt />
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  )
}
