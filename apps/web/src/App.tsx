import { Routes, Route, Navigate } from 'react-router-dom'
import MainLayout from './layouts/MainLayout'
import Dashboard from './pages/Dashboard'
import Import from './pages/Import'
import Transactions from './pages/Transactions'
import LedgerMapping from './pages/LedgerMapping'
import Vouchers from './pages/Vouchers'
import Reconciliation from './pages/Reconciliation'
import History from './pages/History'
import Settings from './pages/Settings'
import Guide from './pages/Guide'
import Logs from './pages/Logs'

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<MainLayout />}>
        <Route index element={<Navigate to="/dashboard" replace />} />
        <Route path="dashboard"      element={<Dashboard />} />
        <Route path="import"         element={<Import />} />
        <Route path="transactions"   element={<Transactions />} />
        <Route path="ledger-mapping" element={<LedgerMapping />} />
        <Route path="vouchers"       element={<Vouchers />} />
        <Route path="reconciliation" element={<Reconciliation />} />
        <Route path="history"        element={<History />} />
        <Route path="settings"       element={<Settings />} />
        <Route path="guide"          element={<Guide />} />
        <Route path="logs"           element={<Logs />} />
        <Route path="*"              element={<Navigate to="/dashboard" replace />} />
      </Route>
    </Routes>
  )
}
