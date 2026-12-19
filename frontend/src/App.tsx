import React, { useState } from 'react'
import { Layout, NavKey } from './components/Layout'
import { AuthProvider } from './context/AuthContext'
import { Approvals } from './pages/Approvals'
import { CreateRequest } from './pages/CreateRequest'
import { DecisionHistory } from './pages/DecisionHistory'
import { DecisionRecords } from './pages/DecisionRecords'
import { DepartmentDesk } from './pages/DepartmentDesk'
import { Overview } from './pages/Overview'
import { ProcessInsights } from './pages/ProcessInsights'
import { RequestInbox } from './pages/RequestInbox'
import { Settings } from './pages/Settings'
import { Vendors } from './pages/Vendors'
import { WorkflowCentre } from './pages/WorkflowCentre'

function AppShell() {
  const [active, setActive] = useState<NavKey>('overview')
  const [focusedRequestId, setFocusedRequestId] = useState<string>('')
  const [historyRequestId, setHistoryRequestId] = useState<string | null>(null)
  const [pendingApprovals, setPendingApprovals] = useState<number>(0)

  const navigate = (key: NavKey) => {
    setHistoryRequestId(null)
    setActive(key)
  }

  const openWorkflow = (requestId: string) => {
    setHistoryRequestId(null)
    setFocusedRequestId(requestId)
    setActive('workflows')
  }

  const openDecisionHistory = (requestId: string) => {
    setHistoryRequestId(requestId)
  }

  const openFromOverview = (requestId: string, view: 'inbox' | 'workflows' | 'history') => {
    if (view === 'history' && requestId) {
      openDecisionHistory(requestId)
    } else if (view === 'workflows') {
      openWorkflow(requestId)
    } else {
      setFocusedRequestId(requestId)
      navigate('inbox')
    }
  }

  return (
    <Layout active={active} onNavigate={navigate} pendingApprovalsCount={pendingApprovals}>
      {historyRequestId ? (
        <DecisionHistory
          requestId={historyRequestId}
          onBack={() => setHistoryRequestId(null)}
          onOpenWorkflow={openWorkflow}
          onSelectRequest={openDecisionHistory}
        />
      ) : active === 'overview' ? (
        <Overview
          onOpenRequest={openFromOverview}
          onOpenApprovals={() => navigate('approvals')}
          onOpenCreate={() => navigate('create')}
          onCountUpdate={setPendingApprovals}
        />
      ) : active === 'inbox' ? (
        <RequestInbox
          initialRequestId={focusedRequestId || undefined}
          onOpenWorkflow={openWorkflow}
          onOpenDecisionHistory={openDecisionHistory}
        />
      ) : active === 'create' ? (
        <CreateRequest onSubmitted={(rid) => openDecisionHistory(rid)} />
      ) : active === 'workflows' ? (
        <WorkflowCentre
          initialRequestId={focusedRequestId || undefined}
          onOpenDecisionHistory={openDecisionHistory}
        />
      ) : active === 'approvals' ? (
        <Approvals
          onCountUpdate={setPendingApprovals}
          onOpenDecisionHistory={openDecisionHistory}
        />
      ) : active === 'desk' ? (
        <DepartmentDesk onOpenWorkflow={openWorkflow} />
      ) : active === 'vendors' ? (
        <Vendors onOpenRequest={(rid) => openDecisionHistory(rid)} />
      ) : active === 'insights' ? (
        <ProcessInsights />
      ) : active === 'records' ? (
        <DecisionRecords onOpenDecisionHistory={openDecisionHistory} />
      ) : (
        <Settings />
      )}
    </Layout>
  )
}

export default function App() {
  return (
    <AuthProvider>
      <AppShell />
    </AuthProvider>
  )
}
