import React, { useEffect, useState } from 'react'
import { ArrowLeft, Bell, GitBranch, ShieldCheck, Terminal } from 'lucide-react'
import { apiFetch, formatDateTime, formatINR } from '../api'
import { ErrorState, LoadingState } from '../components/States'
import { StatusBadge } from '../components/StatusBadge'
import { BusinessRequest, PolicyCheck } from '../types'

interface HistoryPayload {
  request: BusinessRequest
  vendor_check: { id: string; name: string; category: string; status: string; note: string | null } | null
  budget_check: { department_name: string; fiscal_quarter: string; allocated_inr: number; spent_inr: number; remaining_inr: number; request_amount_inr: number | null; exceeds_budget: boolean } | null
  quote_check: { effective_amount_inr: number | null; quote_count: number | null; quotes_attached: boolean; required_quotes: number | string | null }
  related_requests: Array<{ id: string; subject: string; sender_name: string; department_name: string; vendor_name: string | null; total_amount_inr: number | null; status: string }>
  policy_evaluations: PolicyCheck[]
  workflow: { id: string; workflow_type: string; status: string; sla_days_per_step: number; is_urgent: boolean; summary: string | null } | null
  approval_hierarchy: Array<{
    id: string
    sequence_order: number
    approval_type: string
    original_approver_name: string | null
    assigned_approver_name: string | null
    delegated_from_name: string | null
    escalated_from_name: string | null
    status: string
    policy_ref: string
    reason_required: string
    decision_reason: string | null
    decided_by_name: string | null
    decided_at: string | null
  }>
  purchase_order: { po_number: string; vendor_name: string; amount_inr: number; status: string; released_by_name: string | null; released_at: string | null } | null
  notifications: Array<{ id: number; channel: string; recipient_name: string; subject: string | null; message: string; status: string; created_at: string | null }>
  execution_logs: Array<{ id: number; tool: string; status: string; payload: Record<string, unknown>; attempt_count: number; executed_at: string | null }>
  audit_events: Array<{ event_uid: string; timestamp: string | null; actor_name: string; action: string; policy_ref: string | null; reason: string; new_status: string | null }>
  next_required_action: string
}

interface Props {
  requestId: string
  onBack: () => void
  onOpenWorkflow: (rid: string) => void
  onSelectRequest: (rid: string) => void
}

export const DecisionHistory: React.FC<Props> = ({
  requestId,
  onBack,
  onOpenWorkflow,
  onSelectRequest,
}) => {
  const [data, setData] = useState<HistoryPayload | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setLoading(true)
    setError(null)
    apiFetch<HistoryPayload>(`/api/requests/${requestId}/decision-history`)
      .then(setData)
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false))
  }, [requestId])

  if (loading) return <LoadingState label={`Loading decision trace for ${requestId}…`} />
  if (error || !data) return <ErrorState message={error || 'Decision history unavailable'} />

  const r = data.request
  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <button
            onClick={onBack}
            className="mb-2 inline-flex items-center gap-1.5 text-xs font-medium text-wl-muted hover:text-wl-accent"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Back
          </button>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="wl-page-title">Decision History · {r.id}</h1>
            <StatusBadge status={r.status} />
          </div>
          <p className="mt-1 text-sm text-wl-muted">
            {r.subject} — {r.sender_name} ({r.department_name}) · {formatDateTime(r.received_at)}
          </p>
        </div>
        <button
          onClick={() => onOpenWorkflow(r.id)}
          className="inline-flex items-center gap-1.5 rounded-lg border border-wl-border bg-wl-panel px-3.5 py-2 text-xs font-medium text-wl-text hover:border-wl-accent"
        >
          <GitBranch className="h-3.5 w-3.5 text-wl-accent" />
          Open Visual Workflow
        </button>
      </div>

      {/* Next required action */}
      <div className="wl-card border-wl-accent/35 bg-wl-accent/10 p-4">
        <div className="text-[11px] font-bold uppercase tracking-wider text-wl-accent">Next Required Action</div>
        <p className="mt-1 text-sm text-wl-text">{data.next_required_action}</p>
      </div>

      {/* Original Message & Extracted Summary */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="lg:col-span-6 wl-card p-5 space-y-3">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-wl-subtle">Original Request</h2>
          <p className="wl-panel p-3.5 text-sm text-wl-text whitespace-pre-line">{r.body}</p>
          {r.policy_answer && (
            <div className="rounded-lg border border-wl-success/35 bg-wl-success/10 p-3.5 text-xs text-wl-text whitespace-pre-line">
              <strong className="text-wl-success block mb-1">Grounded Policy Answer</strong>
              {r.policy_answer}
            </div>
          )}
        </div>

        <div className="lg:col-span-6 grid grid-cols-1 gap-3 sm:grid-cols-3">
          {/* Vendor Check */}
          <div className="wl-card p-4 space-y-1.5">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-wl-subtle">Vendor Check (P-03)</div>
            <div className="text-xs font-semibold text-wl-text">{data.vendor_check?.name || r.vendor_name || 'Unspecified'}</div>
            {data.vendor_check && <StatusBadge status={data.vendor_check.status} />}
            {data.vendor_check?.note && <p className="text-[11px] text-wl-warning">{data.vendor_check.note}</p>}
          </div>

          {/* Budget Check */}
          <div className="wl-card p-4 space-y-1.5">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-wl-subtle">Budget Check (P-04)</div>
            <div className="text-xs font-semibold text-wl-text tabular-nums">{formatINR(data.budget_check?.remaining_inr)} remaining</div>
            <div className="text-[11px] text-wl-muted tabular-nums">Request: {formatINR(r.total_amount_inr)}</div>
            <StatusBadge status={data.budget_check?.exceeds_budget ? 'requires human approval' : 'passed'} label={data.budget_check?.exceeds_budget ? 'Exception Req.' : 'Within Budget'} />
          </div>

          {/* Quote Check */}
          <div className="wl-card p-4 space-y-1.5">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-wl-subtle">Quote Check (P-02)</div>
            <div className="text-xs font-semibold text-wl-text">
              {data.quote_check.quote_count ?? (data.quote_check.quotes_attached ? 'Attached (?)' : '0')} provided
            </div>
            <div className="text-[11px] text-wl-muted">
              Required: {data.quote_check.required_quotes === null ? 'TBD' : data.quote_check.required_quotes}
            </div>
            <div className="text-[10px] text-wl-subtle">Eff. {formatINR(data.quote_check.effective_amount_inr)}</div>
          </div>
        </div>
      </div>

      {/* Related / Split / Duplicate Requests */}
      {data.related_requests.length > 0 && (
        <div className="wl-card p-5 space-y-2.5 border-wl-warning/35">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-wl-warning">Related / Linked Requests (P-05 / Duplicate Check)</h2>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {data.related_requests.map((rr) => (
              <button
                key={rr.id}
                onClick={() => onSelectRequest(rr.id)}
                className="wl-panel flex items-center justify-between p-3 text-left hover:border-wl-accent/40"
              >
                <div>
                  <span className="font-mono text-xs font-bold text-wl-accent mr-2">{rr.id}</span>
                  <span className="text-xs text-wl-text">{rr.subject}</span>
                  <div className="text-[10px] text-wl-subtle">{rr.sender_name} · {rr.vendor_name || 'No vendor'}</div>
                </div>
                <span className="text-xs font-semibold tabular-nums text-wl-text">{formatINR(rr.total_amount_inr)}</span>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Full Policy Evaluation Matrix (P-01 to P-10) */}
      <section className="wl-card overflow-hidden">
        <div className="flex items-center gap-2 border-b border-wl-border px-5 py-3.5">
          <ShieldCheck className="h-4 w-4 text-wl-accent" />
          <h2 className="text-sm font-semibold text-wl-text">Policy Evaluations (P-01 to P-10)</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-wl-panel/60 border-b border-wl-border text-wl-subtle">
              <tr>
                <th className="px-4 py-2.5 font-medium">Policy</th>
                <th className="px-4 py-2.5 font-medium">Result</th>
                <th className="px-4 py-2.5 font-medium">Evidence</th>
                <th className="px-4 py-2.5 font-medium">Reason</th>
                <th className="px-4 py-2.5 font-medium">Required Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-wl-border/50">
              {data.policy_evaluations.map((p) => (
                <tr key={p.policy_id} className="align-top">
                  <td className="px-4 py-3 whitespace-nowrap">
                    <div className="font-mono font-bold text-wl-accent">{p.policy_code}</div>
                    <div className="text-[11px] text-wl-muted">{p.policy_name}</div>
                  </td>
                  <td className="px-4 py-3 whitespace-nowrap"><StatusBadge status={p.result} /></td>
                  <td className="px-4 py-3 text-wl-text max-w-[260px]">{p.evidence}</td>
                  <td className="px-4 py-3 text-wl-muted max-w-[260px]">{p.reason}</td>
                  <td className="px-4 py-3 text-wl-muted max-w-[240px]">
                    {p.required_action}
                    <div className="mt-1 text-[10px] text-wl-subtle">Owner: {p.responsible_person}</div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Approval Hierarchy */}
      {data.approval_hierarchy.length > 0 && (
        <section className="wl-card p-5 space-y-3">
          <h2 className="text-sm font-semibold text-wl-text">Approval Hierarchy &amp; Human Decisions</h2>
          <div className="space-y-2.5">
            {data.approval_hierarchy.map((a) => (
              <div key={a.id} className="wl-panel p-3.5 flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs text-wl-subtle">#{a.sequence_order}</span>
                    <span className="text-xs font-semibold text-wl-text capitalize">{a.approval_type.replace(/_/g, ' ')}</span>
                    <span className="text-[11px] font-mono text-wl-accent">{a.policy_ref}</span>
                    {a.delegated_from_name && <span className="rounded bg-wl-violet/20 px-1.5 py-0.5 text-[10px] text-wl-violet">Delegated from {a.delegated_from_name}</span>}
                    {a.escalated_from_name && <span className="rounded bg-wl-warning/20 px-1.5 py-0.5 text-[10px] text-wl-warning">Escalated from {a.escalated_from_name}</span>}
                  </div>
                  <div className="text-xs text-wl-muted">Assigned: <strong className="text-wl-text">{a.assigned_approver_name}</strong></div>
                  <div className="text-[11px] text-wl-subtle">{a.reason_required}</div>
                  {a.decided_by_name && (
                    <div className="text-[11px] text-wl-success">
                      Decided by {a.decided_by_name} on {formatDateTime(a.decided_at)}: {a.decision_reason}
                    </div>
                  )}
                </div>
                <StatusBadge status={a.status} />
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Notifications & Mock Tool Executions */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
        <section className="wl-card p-5 space-y-3">
          <h2 className="text-sm font-semibold text-wl-text flex items-center gap-2">
            <Bell className="h-4 w-4 text-wl-warning" /> Notification History ({data.notifications.length})
          </h2>
          {data.notifications.length === 0 ? (
            <p className="text-xs text-wl-subtle">No notifications dispatched for this request yet.</p>
          ) : (
            <div className="space-y-2.5">
              {data.notifications.map((n) => (
                <div key={n.id} className="wl-panel p-3 space-y-1 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-wl-text">
                      <span className="uppercase text-[10px] font-mono text-wl-accent mr-1.5">{n.channel}</span>
                      → {n.recipient_name}
                    </span>
                    <StatusBadge status={n.status} />
                  </div>
                  {n.subject && <div className="text-[11px] font-medium text-wl-muted">{n.subject}</div>}
                  <p className="text-[11px] text-wl-subtle">{n.message}</p>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="wl-card p-5 space-y-3">
          <h2 className="text-sm font-semibold text-wl-text flex items-center gap-2">
            <Terminal className="h-4 w-4 text-wl-accent" /> Execution Events ({data.execution_logs.length})
          </h2>
          {data.execution_logs.length === 0 ? (
            <p className="text-xs text-wl-subtle">No mock tool executions recorded for this request yet.</p>
          ) : (
            <div className="space-y-2.5">
              {data.execution_logs.map((l) => (
                <div key={l.id} className="wl-panel p-3 text-xs space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-wl-accent font-semibold">POST /{l.tool}</span>
                    <StatusBadge status={l.status} />
                  </div>
                  <div className="font-mono text-[10px] text-wl-muted break-all">{JSON.stringify(l.payload)}</div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
