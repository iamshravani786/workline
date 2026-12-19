import React, { useEffect, useState } from 'react'
import {
  AlertCircle,
  CheckCircle2,
  FileCheck2,
  MessageSquare,
  ShieldCheck,
  UserCheck,
  XCircle,
} from 'lucide-react'
import { apiFetch, formatDate, formatINR } from '../api'
import { EmptyState, ErrorState, LoadingState } from '../components/States'
import { StatusBadge } from '../components/StatusBadge'
import { useAuth } from '../context/AuthContext'
import { ApprovalItem } from '../types'

interface ApprovalDetail {
  approval: ApprovalItem
  request: {
    id: string
    subject: string
    body: string
    sender_name: string
    sender_id: string
    department_name: string
    vendor_name: string | null
    total_amount_inr: number | null
    quote_count: number | null
    quotes_attached: boolean
    status: string
    split_group_amount_inr: number | null
    received_at: string | null
  } | null
  vendor: { id: string; name: string; status: string; category: string; note: string | null } | null
  budget: { department_name: string; allocated_inr: number; spent_inr: number; remaining_inr: number } | null
  policy_checks: Array<{ policy_code: string; policy_name: string; result: string; evidence: string; reason: string; required_action: string }>
  chain: Array<{ id: string; sequence_order: number; approval_type: string; assigned_approver_name: string | null; status: string }>
  blocking_gates: Array<{ step_name: string; policy_ref: string | null; status: string; reason: string | null }>
  has_earlier_unapproved: boolean
  can_release_po: boolean
}

interface Props {
  onCountUpdate?: (pendingCount: number) => void
  onOpenDecisionHistory: (requestId: string) => void
}

export const Approvals: React.FC<Props> = ({ onCountUpdate, onOpenDecisionHistory }) => {
  const { currentUser } = useAuth()
  const [items, setItems] = useState<ApprovalItem[]>([])
  const [filter, setFilter] = useState<'pending' | 'all' | 'mine'>('pending')
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [detail, setDetail] = useState<ApprovalDetail | null>(null)
  const [reason, setReason] = useState('')
  const [loading, setLoading] = useState(true)
  const [acting, setActing] = useState(false)
  const [feedback, setFeedback] = useState<{ type: 'ok' | 'err'; text: string } | null>(null)

  const loadList = () => {
    setLoading(true)
    const params = new URLSearchParams()
    if (filter === 'pending') params.set('status', 'pending')
    if (filter === 'mine' && currentUser) params.set('assigned_to', currentUser.id)
    apiFetch<{ items: ApprovalItem[] }>(`/api/approvals?${params.toString()}`)
      .then((res) => {
        setItems(res.items)
        if (filter === 'pending') onCountUpdate?.(res.items.length)
        if (!selectedId && res.items.length > 0) setSelectedId(res.items[0].id)
      })
      .catch(() => {})
      .finally(() => setLoading(false))
  }

  useEffect(loadList, [filter, currentUser?.id])

  useEffect(() => {
    if (!selectedId) {
      setDetail(null)
      return
    }
    setFeedback(null)
    apiFetch<ApprovalDetail>(`/api/approvals/${selectedId}`)
      .then(setDetail)
      .catch(() => setDetail(null))
  }, [selectedId])

  const submitDecision = async (decision: 'approve' | 'reject' | 'request_info') => {
    if (!detail || !currentUser) return
    setActing(true)
    setFeedback(null)
    try {
      await apiFetch(`/api/approvals/${detail.approval.id}/decide`, {
        method: 'POST',
        body: JSON.stringify({ actor_id: currentUser.id, decision, reason }),
      })
      setReason('')
      const updated = await apiFetch<ApprovalDetail>(`/api/approvals/${detail.approval.id}`)
      setDetail(updated)
      loadList()
      setFeedback({ type: 'ok', text: `Decision recorded by ${currentUser.name} (${decision.replace(/_/g, ' ')}).` })
    } catch (e) {
      setFeedback({ type: 'err', text: (e as Error).message })
    } finally {
      setActing(false)
    }
  }

  const releasePO = async () => {
    if (!detail?.request || !currentUser) return
    setActing(true)
    setFeedback(null)
    try {
      const res = await apiFetch<{ po_number: string; approved_by: string; released_by: string }>(
        `/api/requests/${detail.request.id}/release-po`,
        { method: 'POST', body: JSON.stringify({ actor_id: currentUser.id, note: reason }) }
      )
      setFeedback({
        type: 'ok',
        text: `Purchase Order ${res.po_number} released by ${res.released_by} (approved by ${res.approved_by}). Executed via mock PO tool.`,
      })
      loadList()
    } catch (e) {
      setFeedback({ type: 'err', text: (e as Error).message })
    } finally {
      setActing(false)
    }
  }

  const isAssignedApprover = Boolean(
    currentUser && detail?.approval.assigned_approver_id === currentUser.id
  )

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="wl-page-title">Approvals</h1>
          <p className="wl-page-subtitle">
            Review and approve requests as{' '}
            <strong className="text-[#0F2340]">{currentUser?.name || 'Unselected'}</strong> ({currentUser?.role}).
          </p>
        </div>
        <div className="inline-flex rounded-lg border border-wl-border bg-wl-secondary p-1">
          {([
            ['pending', 'Pending Queue'],
            ['mine', 'Assigned to Me'],
            ['all', 'All Approvals'],
          ] as const).map(([k, lbl]) => (
            <button
              key={k}
              onClick={() => setFilter(k)}
              className={`rounded-md px-3 py-1.5 text-xs font-medium transition ${
                filter === k ? 'bg-wl-panel text-wl-accent' : 'text-wl-muted hover:text-wl-text'
              }`}
            >
              {lbl}
            </button>
          ))}
        </div>
      </div>

      {/* Security / Demo notice */}
      <div className="flex items-center gap-2.5 rounded-lg border border-wl-violet/30 bg-wl-violet/10 px-4 py-2.5 text-xs text-wl-text">
        <UserCheck className="h-4 w-4 text-wl-violet shrink-0" />
        <span>
          <strong>Human Authorisation Active (P-09):</strong> Backend blocks self-approval, out-of-sequence approval, unauthorised approvers, and PO release by purchase approvers (P-08). Switch the Demo Identity in the top bar to test different approvers.
        </span>
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Queue list */}
        <div className="lg:col-span-5 space-y-2 max-h-[calc(100vh-265px)] overflow-y-auto pr-1">
          {loading ? (
            <LoadingState label="Loading approval queue…" />
          ) : items.length === 0 ? (
            <EmptyState title="No approvals in this view" description="Switch filters or select another Demo Identity in the top bar." />
          ) : (
            items.map((a) => (
              <button
                key={a.id}
                onClick={() => setSelectedId(a.id)}
                className={`w-full rounded-xl border p-3.5 text-left transition ${
                  selectedId === a.id
                    ? 'border-wl-accent/60 bg-wl-panel'
                    : 'border-wl-border bg-wl-secondary hover:bg-wl-panel/60'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-bold text-wl-accent">{a.request_id}</span>
                      <span className="text-xs font-semibold text-wl-text truncate">{a.subject}</span>
                    </div>
                    <div className="mt-1 text-[11px] text-wl-muted capitalize">
                      Step #{a.sequence_order}: {a.approval_type.replace(/_/g, ' ')}
                    </div>
                  </div>
                  <StatusBadge status={a.status} />
                </div>
                <div className="mt-2 flex items-center justify-between text-[11px] text-wl-subtle">
                  <span>Assigned: <strong className="text-wl-text font-medium">{a.assigned_approver_name}</strong></span>
                  <span className="font-semibold text-wl-text tabular-nums">{formatINR(a.total_amount_inr)}</span>
                </div>
                {(a.delegated_from_name || a.escalated_from_name) && (
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {a.delegated_from_name && (
                      <span className="rounded bg-wl-violet/20 px-1.5 py-0.5 text-[10px] text-wl-violet">
                        Delegated from {a.delegated_from_name}
                      </span>
                    )}
                    {a.escalated_from_name && (
                      <span className="rounded bg-wl-warning/20 px-1.5 py-0.5 text-[10px] text-wl-warning">
                        Escalated from {a.escalated_from_name}
                      </span>
                    )}
                  </div>
                )}
              </button>
            ))
          )}
        </div>

        {/* Detail pane */}
        <div className="lg:col-span-7">
          {!detail || !detail.request ? (
            <EmptyState title="Select an approval" description="Choose an approval item to review policy evidence, budgets, vendor status, and record your decision." />
          ) : (
            <div className="wl-card p-5 space-y-5">
              <div className="flex flex-col gap-2 border-b border-wl-border pb-4 sm:flex-row sm:items-start sm:justify-between">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-sm font-bold text-wl-accent">{detail.request.id}</span>
                    <StatusBadge status={detail.approval.status} />
                    <span className="rounded-full border border-wl-violet/40 bg-wl-violet/15 px-2 py-0.5 text-[10px] font-semibold text-wl-violet">
                      Named Human Required
                    </span>
                  </div>
                  <h2 className="mt-2 font-display text-[20px] font-bold text-[#0F2340]">{detail.request.subject}</h2>
                  <p className="text-[13px] text-wl-muted">
                    Requested by {detail.request.sender_name} ({detail.request.department_name}) · {formatDate(detail.request.received_at)}
                  </p>
                </div>
                <button
                  onClick={() => onOpenDecisionHistory(detail.request!.id)}
                  className="text-xs font-medium text-wl-accent hover:underline shrink-0"
                >
                  Open full decision history
                </button>
              </div>

              {/* WHY THIS APPROVAL IS REQUIRED */}
              <div className="rounded-lg border border-wl-accent/35 bg-wl-accent/10 p-4">
                <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-wl-accent">
                  <ShieldCheck className="h-4 w-4" />
                  Why This Approval Is Required ({detail.approval.policy_ref})
                </div>
                <p className="mt-1.5 text-xs leading-relaxed text-wl-text">
                  {detail.approval.reason_required}
                </p>
                <div className="mt-2 text-[11px] text-wl-muted">
                  Assigned Approver: <strong className="text-wl-text">{detail.approval.assigned_approver_name}</strong>
                  {detail.approval.delegated_from_name && ` (delegated from ${detail.approval.delegated_from_name} under P-07)`}
                  {detail.approval.escalated_from_name && ` (escalated from ${detail.approval.escalated_from_name} under P-07/P-08)`}
                </div>
              </div>

              {/* Sequential chain */}
              <div className="flex flex-wrap items-center gap-2">
                {detail.chain.map((ch, idx) => (
                  <React.Fragment key={ch.id}>
                    <div className={`rounded-lg border px-2.5 py-1.5 text-[11px] ${
                      ch.id === detail.approval.id ? 'border-wl-accent bg-wl-panel text-wl-text' : 'border-wl-border bg-wl-secondary text-wl-muted'
                    }`}>
                      <span className="font-mono text-[10px] mr-1">#{ch.sequence_order}</span>
                      <span className="capitalize font-medium">{ch.approval_type.replace(/_/g, ' ')}</span>
                      <span className="ml-1.5 text-wl-subtle">({ch.assigned_approver_name})</span>
                      <span className="ml-1.5"><StatusBadge status={ch.status} /></span>
                    </div>
                    {idx < detail.chain.length - 1 && <span className="text-wl-subtle">→</span>}
                  </React.Fragment>
                ))}
              </div>

              {/* Original request + Budget + Vendor */}
              <div className="wl-panel p-3.5 text-xs text-wl-text whitespace-pre-line">{detail.request.body}</div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div className="wl-panel p-3">
                  <div className="text-[10px] uppercase tracking-wide text-wl-subtle">Vendor</div>
                  <div className="mt-1 text-xs font-semibold text-wl-text">{detail.vendor?.name || detail.request.vendor_name || '—'}</div>
                  {detail.vendor && <div className="mt-1"><StatusBadge status={detail.vendor.status} /></div>}
                </div>
                <div className="wl-panel p-3">
                  <div className="text-[10px] uppercase tracking-wide text-wl-subtle">Department Remaining Budget</div>
                  <div className="mt-1 text-xs font-semibold text-wl-text tabular-nums">{formatINR(detail.budget?.remaining_inr)}</div>
                  <div className="text-[10px] text-wl-subtle">of {formatINR(detail.budget?.allocated_inr)} allocated</div>
                </div>
                <div className="wl-panel p-3">
                  <div className="text-[10px] uppercase tracking-wide text-wl-subtle">Quotes</div>
                  <div className="mt-1 text-xs font-semibold text-wl-text">
                    {detail.request.quote_count !== null ? `${detail.request.quote_count} written` : (detail.request.quotes_attached ? 'Attached' : 'None')}
                  </div>
                  <div className="text-[10px] text-wl-subtle">Amount: {formatINR(detail.request.total_amount_inr)}</div>
                </div>
              </div>

              {detail.blocking_gates && detail.blocking_gates.length > 0 && (
                <div className="rounded-lg border border-[#E8B8BC] bg-[#FCEBEC] p-3.5 text-[13px] text-[#A6323B] space-y-1">
                  <div className="font-bold">Blocked by Upstream Check</div>
                  {detail.blocking_gates.map((g, i) => (
                    <div key={i}>
                      <strong>{g.step_name}</strong> ({g.policy_ref || 'Gate'}): {g.reason || g.status}
                    </div>
                  ))}
                </div>
              )}

              {detail.has_earlier_unapproved && (!detail.blocking_gates || detail.blocking_gates.length === 0) && (
                <div className="rounded-lg border border-[#E8CFA0] bg-[#FCF3E3] p-3.5 text-[13px] text-[#7D4F0C]">
                  <strong>Waiting in sequence (P-01):</strong> Earlier approval step(s) must be approved before this step can be completed.
                </div>
              )}

              {detail.approval.status === 'pending' && !isAssignedApprover && (
                <div className="rounded-lg border border-[#E8CFA0] bg-[#FCF3E3] p-3.5 text-[13px] text-[#7D4F0C]">
                  <strong>Assigned to {detail.approval.assigned_approver_name}.</strong> Switch Demo User in the top bar to{' '}
                  <strong>{detail.approval.assigned_approver_name}</strong> to record this decision.
                </div>
              )}

              {feedback && (
                <div className={`flex items-start gap-2 rounded-lg border p-3 text-xs ${
                  feedback.type === 'ok'
                    ? 'border-wl-success/40 bg-wl-success/10 text-wl-success'
                    : 'border-wl-danger/40 bg-wl-danger/10 text-wl-danger'
                }`}>
                  {feedback.type === 'ok' ? <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5" /> : <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />}
                  <span>{feedback.text}</span>
                </div>
              )}

              {/* Decision Controls */}
              <div className="space-y-3 border-t border-wl-border pt-4">
                <label className="block text-xs font-medium text-wl-muted">
                  Decision Reason / Comments (mandatory for rejection per P-10)
                </label>
                <textarea
                  rows={2}
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder="Record clear rationale for approval, rejection, or information request…"
                  className="w-full rounded-lg border border-wl-border bg-wl-panel px-3 py-2 text-xs text-wl-text placeholder:text-wl-subtle focus:border-wl-accent focus:outline-none"
                />
                <div className="flex flex-wrap gap-2.5">
                  <button
                    disabled={
                      acting ||
                      detail.approval.status !== 'pending' ||
                      !isAssignedApprover ||
                      detail.has_earlier_unapproved ||
                      (detail.blocking_gates && detail.blocking_gates.length > 0) ||
                      detail.request.status === 'on_hold' ||
                      detail.request.status === 'clarification_required'
                    }
                    onClick={() => submitDecision('approve')}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-[#1B7A54] px-4 py-2 text-xs font-semibold text-[#FFFDF9] hover:brightness-110 disabled:opacity-40"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Approve as {currentUser?.name}
                  </button>
                  <button
                    disabled={acting || detail.approval.status !== 'pending' || !isAssignedApprover}
                    onClick={() => submitDecision('reject')}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-[#A6323B] px-4 py-2 text-xs font-semibold text-[#FFFDF9] hover:brightness-110 disabled:opacity-40"
                  >
                    <XCircle className="h-3.5 w-3.5" />
                    Reject
                  </button>
                  <button
                    disabled={acting || detail.approval.status !== 'pending' || !isAssignedApprover}
                    onClick={() => submitDecision('request_info')}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-wl-warning/40 bg-wl-warning/15 px-4 py-2 text-xs font-semibold text-wl-warning hover:bg-wl-warning/25 disabled:opacity-40"
                  >
                    <MessageSquare className="h-3.5 w-3.5" />
                    Request Info
                  </button>
                  <button
                    disabled={acting || !detail.can_release_po}
                    onClick={releasePO}
                    title={detail.can_release_po ? 'Release Purchase Order' : 'All policy gates and human approvals must be completed first'}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-[#0F2340]/30 bg-[#0F2340] px-4 py-2 text-xs font-semibold text-[#F6F1E7] hover:bg-[#1B365D] disabled:opacity-40 ml-auto"
                  >
                    <FileCheck2 className="h-3.5 w-3.5" />
                    Release PO (P-08/P-09)
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
