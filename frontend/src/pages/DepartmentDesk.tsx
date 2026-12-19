import React, { useEffect, useState } from 'react'
import { Building2, CheckCircle2, Clock } from 'lucide-react'
import { apiFetch, formatDate, formatINR } from '../api'
import { EmptyState, ErrorState, LoadingState } from '../components/States'
import { StatusBadge } from '../components/StatusBadge'
import { useAuth } from '../context/AuthContext'

interface DeskTask {
  id: string
  request_id: string
  subject: string
  sender_name: string
  amount_inr: number | null
  urgency: string
  step_name: string
  step_key: string
  department_name: string
  assigned_employee_name: string | null
  status: string
  policy_ref: string | null
  required_action: string
  reason_for_waiting: string | null
  deadline_at: string | null
}

const DEPT_TABS = ['All', 'Engineering', 'IT', 'Finance', 'Procurement', 'HR', 'Operations', 'Admin', 'Management']
const APPROVAL_STEP_KEYS = new Set([
  'line_manager', 'dept_head', 'finance_head', 'director', 'it_security',
  'procurement_head', 'budget_exception', 'vendor_onboarding_proc', 'vendor_onboarding_fin', 'po_release',
])

export const DepartmentDesk: React.FC<{ onOpenWorkflow: (requestId: string) => void }> = ({ onOpenWorkflow }) => {
  const { currentUser } = useAuth()
  const [dept, setDept] = useState('All')
  const [statusFilter, setStatusFilter] = useState('all')
  const [tasks, setTasks] = useState<DeskTask[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [feedback, setFeedback] = useState<string | null>(null)

  const load = () => {
    setLoading(true)
    setError(null)
    const params = new URLSearchParams()
    if (dept !== 'All') params.set('department', dept)
    if (statusFilter !== 'all') params.set('status', statusFilter)
    apiFetch<{ items: DeskTask[] }>(`/api/departments/desk?${params.toString()}`)
      .then((res) => setTasks(res.items))
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false))
  }

  useEffect(load, [dept, statusFilter])

  const updateStatus = async (stepId: string, newStatus: string) => {
    setFeedback(null)
    try {
      await apiFetch(`/api/workflows/steps/${stepId}/status`, {
        method: 'POST',
        body: JSON.stringify({
          actor_id: currentUser?.id,
          status: newStatus,
          note: `Status updated from Department Desk by ${currentUser?.name}`,
        }),
      })
      setFeedback(`Updated task ${stepId} to '${newStatus}' and logged audit event.`)
      load()
    } catch (e) {
      setFeedback((e as Error).message)
    }
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="wl-page-title">Department Desk</h1>
        <p className="wl-page-subtitle">
          View and update active tasks for each department. Every change is logged.
        </p>
      </div>

      {/* Department Tabs */}
      <div className="flex flex-wrap gap-2">
        {DEPT_TABS.map((d) => (
          <button
            key={d}
            onClick={() => setDept(d)}
            className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
              dept === d
                ? 'border-wl-accent/50 bg-wl-accent/15 text-wl-accent'
                : 'border-wl-border bg-wl-secondary text-wl-muted hover:text-wl-text'
            }`}
          >
            {d}
          </button>
        ))}
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="ml-auto rounded-lg border border-wl-border bg-wl-panel px-3 py-1.5 text-xs text-wl-text"
        >
          <option value="all">All Statuses</option>
          <option value="waiting">Waiting</option>
          <option value="blocked">Blocked</option>
          <option value="in_progress">In Progress</option>
          <option value="escalated">Escalated</option>
          <option value="completed">Completed</option>
        </select>
      </div>

      {feedback && (
        <div className="rounded-lg border border-wl-accent/35 bg-wl-accent/10 px-4 py-2.5 text-xs text-wl-text">
          {feedback}
        </div>
      )}

      {loading ? (
        <LoadingState label="Loading department tasks…" />
      ) : error ? (
        <ErrorState message={error} onRetry={load} />
      ) : tasks.length === 0 ? (
        <EmptyState title="No tasks match this filter" description="Choose another department or status filter." />
      ) : (
        <div className="wl-card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-wl-panel/60 border-b border-wl-border text-wl-subtle">
                <tr>
                  <th className="px-4 py-3 font-medium">Request</th>
                  <th className="px-4 py-3 font-medium">Workflow Step</th>
                  <th className="px-4 py-3 font-medium">Department</th>
                  <th className="px-4 py-3 font-medium">Owner</th>
                  <th className="px-4 py-3 font-medium">Policy</th>
                  <th className="px-4 py-3 font-medium">Deadline</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-wl-border/50">
                {tasks.slice(0, 80).map((t) => {
                  const isGuarded = APPROVAL_STEP_KEYS.has(t.step_key)
                  return (
                    <tr key={t.id} className="hover:bg-wl-panel/40 transition-colors">
                      <td className="px-4 py-3">
                        <button
                          onClick={() => onOpenWorkflow(t.request_id)}
                          className="font-mono font-semibold text-wl-accent hover:underline"
                        >
                          {t.request_id}
                        </button>
                        <div className="text-[11px] text-wl-muted max-w-[180px] truncate">{t.subject}</div>
                        {t.amount_inr && <div className="text-[10px] text-wl-subtle tabular-nums">{formatINR(t.amount_inr)}</div>}
                      </td>
                      <td className="px-4 py-3">
                        <div className="font-medium text-wl-text">{t.step_name}</div>
                        {t.reason_for_waiting && <div className="text-[10px] text-wl-warning max-w-[220px] truncate">{t.reason_for_waiting}</div>}
                      </td>
                      <td className="px-4 py-3 text-wl-muted">
                        <span className="inline-flex items-center gap-1"><Building2 className="h-3 w-3 text-wl-subtle" /> {t.department_name}</span>
                      </td>
                      <td className="px-4 py-3 text-wl-text">{t.assigned_employee_name || 'Queue / System'}</td>
                      <td className="px-4 py-3 font-mono text-[11px] text-wl-accent">{t.policy_ref || '—'}</td>
                      <td className="px-4 py-3 text-wl-muted whitespace-nowrap">
                        {t.deadline_at ? <span className="inline-flex items-center gap-1"><Clock className="h-3 w-3" /> {formatDate(t.deadline_at)}</span> : '—'}
                      </td>
                      <td className="px-4 py-3"><StatusBadge status={t.status} /></td>
                      <td className="px-4 py-3 text-right whitespace-nowrap">
                        {t.status !== 'completed' && t.status !== 'rejected' && t.status !== 'blocked' && t.status !== 'pending' && !isGuarded ? (
                          <div className="inline-flex gap-1.5">
                            {t.status !== 'in_progress' && (
                              <button
                                onClick={() => updateStatus(t.id, 'in_progress')}
                                className="rounded border border-wl-border bg-wl-panel px-2 py-1 text-[10px] text-wl-text hover:border-wl-accent"
                              >
                                Start
                              </button>
                            )}
                            <button
                              onClick={() => updateStatus(t.id, 'completed')}
                              className="inline-flex items-center gap-1 rounded bg-wl-success/20 px-2 py-1 text-[10px] font-medium text-wl-success hover:bg-wl-success/30"
                            >
                              <CheckCircle2 className="h-3 w-3" /> Done
                            </button>
                          </div>
                        ) : (
                          <span className="text-[10px] text-wl-subtle">
                            {isGuarded ? 'Use Approvals' : t.status === 'blocked' ? 'Blocked by Policy' : t.status === 'pending' ? 'Waiting Prerequisite' : '—'}
                          </span>
                        )}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
