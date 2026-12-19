import React, { useEffect, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  FileWarning,
  GitBranch,
  Inbox,
  ShieldAlert,
  XCircle,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { apiFetch, formatDate, formatINR } from '../api'
import { ErrorState, LoadingState } from '../components/States'
import { StatusBadge } from '../components/StatusBadge'

interface OverviewData {
  kpis: {
    total_requests: number
    awaiting_action: number
    active_workflows: number
    pending_approvals: number
    completed_requests: number
    rejected_requests: number
    overdue_tasks: number
    sla_breaches: number
    avg_workflow_duration_hours: number
  }
  work_in_progress: Array<{
    id: string
    subject: string
    sender_name: string
    department_name: string
    vendor_name: string | null
    total_amount_inr: number | null
    status: string
    urgency: string
    received_at: string | null
  }>
  waiting_for_approval: Array<{
    approval_id: string
    request_id: string
    subject: string
    amount_inr: number | null
    approval_type: string
    assigned_approver_name: string
    policy_ref: string
    delegated_from_id: string | null
    deadline_at: string | null
    is_escalated: boolean
  }>
  department_activity: Array<{
    department: string
    active: number
    blocked: number
    waiting: number
    completed: number
  }>
  recent_activity: Array<{
    event_uid: string
    request_id: string | null
    timestamp: string | null
    actor_name: string
    actor_type: string
    action: string
    policy_ref: string | null
    reason: string
  }>
  attention_required: Array<{
    request_id: string
    subject: string
    department_name: string
    policy_code: string
    severity: string
    issue: string
    required_action: string
    status: string
  }>
  process_performance: Array<{
    month: string
    cases: number
    avg_duration_hours: number
    avg_internal_wait_hours: number
  }>
}

interface Props {
  onOpenRequest: (requestId: string, view: 'inbox' | 'workflows' | 'history') => void
  onOpenApprovals: () => void
  onOpenCreate: () => void
  onCountUpdate?: (pendingCount: number) => void
}

export const Overview: React.FC<Props> = ({
  onOpenRequest,
  onOpenApprovals,
  onOpenCreate,
  onCountUpdate,
}) => {
  const [data, setData] = useState<OverviewData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = () => {
    setLoading(true)
    setError(null)
    apiFetch<OverviewData>('/api/overview')
      .then((res) => {
        setData(res)
        onCountUpdate?.(res.kpis.pending_approvals)
      })
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false))
  }

  useEffect(load, [])

  if (loading) return <LoadingState label="Loading live workflow overview…" />
  if (error || !data) return <ErrorState message={error || 'Unable to load overview'} onRetry={load} />

  const k = data.kpis
  const kpiCards = [
    { label: 'Total Requests', value: k.total_requests, icon: Inbox, color: 'text-wl-accent' },
    { label: 'Awaiting Action', value: k.awaiting_action, icon: Clock, color: 'text-wl-warning' },
    { label: 'Active Workflows', value: k.active_workflows, icon: GitBranch, color: 'text-wl-accent' },
    { label: 'Pending Approvals', value: k.pending_approvals, icon: ShieldAlert, color: 'text-wl-violet' },
    { label: 'Completed', value: k.completed_requests, icon: CheckCircle2, color: 'text-wl-success' },
    { label: 'Rejected', value: k.rejected_requests, icon: XCircle, color: 'text-wl-danger' },
    { label: 'Overdue Tasks', value: k.overdue_tasks, icon: FileWarning, color: 'text-wl-warning' },
    { label: 'SLA Breaches', value: k.sla_breaches, icon: AlertTriangle, color: 'text-wl-danger' },
    { label: 'Avg Duration (Hist.)', value: `${k.avg_workflow_duration_hours}h`, icon: Activity, color: 'text-wl-accent' },
  ]

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="wl-page-title">
            Good morning. Here&apos;s where work stands.
          </h1>
          <p className="wl-page-subtitle">
            Live summary of requests, approvals, and bottlenecks for Meridian Components.
          </p>
        </div>
        <button
          onClick={onOpenCreate}
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-[#0F2340] px-4 py-2.5 text-xs font-semibold text-[#F6F1E7] shadow-sm transition hover:bg-[#1B365D]"
        >
          New Request
          <ArrowRight className="h-3.5 w-3.5" />
        </button>
      </div>

      {/* Primary KPI Strip (clean & easy to scan) */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {kpiCards.slice(0, 5).map((c) => {
          const Icon = c.icon
          return (
            <div key={c.label} className="wl-card p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-wl-muted">{c.label}</span>
                <Icon className={`h-4 w-4 ${c.color}`} />
              </div>
              <div className="mt-2 font-display text-2xl font-bold text-[#0F2340] tabular-nums">
                {c.value}
              </div>
            </div>
          )
        })}
      </div>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {kpiCards.slice(5).map((c) => {
          const Icon = c.icon
          return (
            <div key={c.label} className="wl-panel px-4 py-3 flex items-center justify-between">
              <div>
                <div className="text-[11px] font-medium text-wl-muted">{c.label}</div>
                <div className="font-display text-lg font-bold text-[#0F2340] tabular-nums">{c.value}</div>
              </div>
              <Icon className={`h-4 w-4 ${c.color}`} />
            </div>
          )
        })}
      </div>

      {/* Row 1: Work in Progress & Waiting for Approval */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
        {/* A. Work in Progress */}
        <section className="wl-card p-5">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="wl-section-title">Work in Progress</h2>
              <p className="text-[13px] text-wl-muted">Active requests across departments</p>
            </div>
            <button onClick={() => onOpenRequest('', 'inbox')} className="text-xs font-medium text-wl-accent hover:underline">
              View inbox
            </button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-wl-border text-wl-subtle">
                  <th className="pb-2.5 pr-3 font-medium">ID</th>
                  <th className="pb-2.5 pr-3 font-medium">Request</th>
                  <th className="pb-2.5 pr-3 font-medium">Dept</th>
                  <th className="pb-2.5 pr-3 font-medium text-right">Amount</th>
                  <th className="pb-2.5 font-medium text-right">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-wl-border/50">
                {data.work_in_progress.map((r) => (
                  <tr
                    key={r.id}
                    onClick={() => onOpenRequest(r.id, 'workflows')}
                    className="cursor-pointer transition-colors hover:bg-wl-panel/60"
                  >
                    <td className="py-2.5 pr-3 font-mono font-semibold text-wl-accent">{r.id}</td>
                    <td className="py-2.5 pr-3">
                      <div className="font-medium text-wl-text truncate max-w-[200px]">{r.subject}</div>
                      <div className="text-[11px] text-wl-subtle">{r.sender_name}</div>
                    </td>
                    <td className="py-2.5 pr-3 text-wl-muted">{r.department_name}</td>
                    <td className="py-2.5 pr-3 text-right font-medium tabular-nums text-wl-text">
                      {formatINR(r.total_amount_inr)}
                    </td>
                    <td className="py-2.5 text-right">
                      <StatusBadge status={r.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        {/* B. Waiting for Approval */}
        <section className="wl-card p-5">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="wl-section-title">Waiting for Approval</h2>
              <p className="text-[13px] text-wl-muted">Queued human sign-offs (P-01, P-09)</p>
            </div>
            <button onClick={onOpenApprovals} className="text-xs font-medium text-wl-accent hover:underline">
              Open queue
            </button>
          </div>
          <div className="space-y-2.5">
            {data.waiting_for_approval.length === 0 ? (
              <p className="py-8 text-center text-xs text-wl-muted">No pending approvals.</p>
            ) : (
              data.waiting_for_approval.map((a) => (
                <div
                  key={a.approval_id}
                  onClick={onOpenApprovals}
                  className="wl-panel flex cursor-pointer items-center justify-between gap-3 p-3 transition hover:border-wl-accent/40"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-semibold text-wl-accent">{a.request_id}</span>
                      <span className="text-xs font-medium text-wl-text truncate">{a.subject}</span>
                      {a.delegated_from_id && (
                        <span className="rounded bg-wl-violet/20 px-1.5 py-0.5 text-[10px] font-medium text-wl-violet">
                          Delegated
                        </span>
                      )}
                    </div>
                    <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-wl-muted">
                      <span>Owner: <strong className="text-wl-text font-medium">{a.assigned_approver_name}</strong></span>
                      <span>•</span>
                      <span>{a.policy_ref}</span>
                      {a.deadline_at && (
                        <>
                          <span>•</span>
                          <span>Due {formatDate(a.deadline_at)}</span>
                        </>
                      )}
                    </div>
                  </div>
                  <div className="text-right shrink-0">
                    <div className="text-xs font-semibold tabular-nums text-wl-text">{formatINR(a.amount_inr)}</div>
                    <div className="text-[10px] text-wl-subtle capitalize">{a.approval_type.replace(/_/g, ' ')}</div>
                  </div>
                </div>
              ))
            )}
          </div>
        </section>
      </div>

      {/* Row 2: Department Activity & Process Performance */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
        {/* C. Department Activity */}
        <section className="wl-card p-5">
          <div className="mb-4">
            <h2 className="wl-section-title">Department Activity</h2>
            <p className="text-[13px] text-wl-muted">Active workflow steps by department</p>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.department_activity} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5DAC6" vertical={false} />
                <XAxis dataKey="department" tick={{ fill: '#4B5E7A', fontSize: 11 }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fill: '#4B5E7A', fontSize: 11 }} axisLine={false} tickLine={false} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#FFFDF9', borderColor: '#DFD3BE', borderRadius: 8, fontSize: 12, color: '#132642' }}
                />
                <Bar dataKey="waiting" stackId="a" name="Waiting / Ready" fill="#142D52" radius={[0, 0, 0, 0]} />
                <Bar dataKey="blocked" stackId="a" name="Blocked" fill="#A6323B" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        {/* F. Process Performance */}
        <section className="wl-card p-5">
          <div className="mb-4">
            <h2 className="wl-section-title">Process Performance</h2>
            <p className="text-[13px] text-wl-muted">Average total time vs internal wait (300 past cases)</p>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.process_performance} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5DAC6" vertical={false} />
                <XAxis dataKey="month" tick={{ fill: '#4B5E7A', fontSize: 11 }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fill: '#4B5E7A', fontSize: 11 }} axisLine={false} tickLine={false} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#FFFDF9', borderColor: '#DFD3BE', borderRadius: 8, fontSize: 12, color: '#132642' }}
                />
                <Line type="monotone" dataKey="avg_duration_hours" name="Total Duration (h)" stroke="#0F2340" strokeWidth={2.4} dot={{ r: 3, fill: '#0F2340' }} />
                <Line type="monotone" dataKey="avg_internal_wait_hours" name="Internal Wait (h)" stroke="#B68D40" strokeWidth={2.4} dot={{ r: 3, fill: '#B68D40' }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>

      {/* Row 3: Attention Required & Recent Activity */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
        {/* E. Attention Required */}
        <section className="wl-card p-5">
          <div className="mb-4">
            <h2 className="wl-section-title">Attention Required</h2>
            <p className="text-[13px] text-wl-muted">Blocked items, missing quotes &amp; clarifications</p>
          </div>
          <div className="space-y-2.5 max-h-[340px] overflow-y-auto pr-1">
            {data.attention_required.map((item, idx) => (
              <div
                key={`${item.request_id}-${item.policy_code}-${idx}`}
                onClick={() => onOpenRequest(item.request_id, 'history')}
                className="wl-panel cursor-pointer p-3 transition hover:border-wl-accent/40"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="font-mono text-xs font-semibold text-wl-accent">{item.request_id}</span>
                    <span className="text-xs font-medium text-wl-text truncate">{item.subject}</span>
                  </div>
                  <span className={`shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold ${
                    item.severity === 'danger'
                      ? 'border-wl-danger/40 bg-wl-danger/15 text-wl-danger'
                      : 'border-wl-warning/40 bg-wl-warning/15 text-wl-warning'
                  }`}>
                    {item.policy_code}
                  </span>
                </div>
                <p className="mt-1 text-[11px] text-wl-muted line-clamp-2">{item.issue}</p>
              </div>
            ))}
          </div>
        </section>

        {/* D. Recent Activity */}
        <section className="wl-card p-5">
          <div className="mb-4">
            <h2 className="wl-section-title">Recent Activity</h2>
            <p className="text-[13px] text-wl-muted">Latest recorded actions and decisions</p>
          </div>
          <div className="space-y-3 max-h-[340px] overflow-y-auto pr-1">
            {data.recent_activity.map((ev) => (
              <div
                key={ev.event_uid}
                className="flex items-start gap-3 border-b border-wl-border/50 pb-2.5 last:border-0"
              >
                <div className={`mt-1 h-2 w-2 shrink-0 rounded-full ${ev.actor_type === 'human' ? 'bg-wl-success' : 'bg-wl-accent'}`} />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-medium text-wl-text truncate">
                      {ev.actor_name}{' '}
                      <span className="font-normal text-wl-muted">· {ev.action.replace(/_/g, ' ')}</span>
                    </span>
                    {ev.request_id && (
                      <button
                        onClick={() => onOpenRequest(ev.request_id!, 'history')}
                        className="font-mono text-[11px] text-wl-accent hover:underline shrink-0"
                      >
                        {ev.request_id}
                      </button>
                    )}
                  </div>
                  <p className="mt-0.5 text-[11px] text-wl-subtle line-clamp-2">{ev.reason}</p>
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  )
}
