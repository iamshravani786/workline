import React, { useEffect, useState } from 'react'
import {
  AlertCircle,
  Copy,
  FileText,
  GitBranch,
  RefreshCw,
  Search,
  SplitSquareHorizontal,
} from 'lucide-react'
import { apiFetch, formatDate, formatDateTime, formatINR } from '../api'
import { EmptyState, ErrorState, LoadingState } from '../components/States'
import { StatusBadge } from '../components/StatusBadge'
import { BusinessRequest } from '../types'

interface Props {
  initialRequestId?: string
  onOpenWorkflow: (requestId: string) => void
  onOpenDecisionHistory: (requestId: string) => void
}

const DEPARTMENTS = ['All', 'Engineering', 'IT', 'Finance', 'Procurement', 'HR', 'Operations', 'Admin']
const STATUSES = ['All', 'waiting_approval', 'on_hold', 'clarification_required', 'in_progress', 'rejected', 'completed', 'answered']

export const RequestInbox: React.FC<Props> = ({
  initialRequestId,
  onOpenWorkflow,
  onOpenDecisionHistory,
}) => {
  const [items, setItems] = useState<BusinessRequest[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(initialRequestId || null)
  const [detail, setDetail] = useState<BusinessRequest | null>(null)
  const [loading, setLoading] = useState(true)
  const [detailLoading, setDetailLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [reprocessing, setReprocessing] = useState(false)
  const [feedback, setFeedback] = useState<string | null>(null)

  const [search, setSearch] = useState('')
  const [dept, setDept] = useState('All')
  const [status, setStatus] = useState('All')
  const [sort, setSort] = useState('id_asc')

  const loadList = () => {
    setLoading(true)
    setError(null)
    const params = new URLSearchParams()
    if (search.trim()) params.set('search', search.trim())
    if (dept !== 'All') params.set('department', dept)
    if (status !== 'All') params.set('status', status)
    params.set('sort', sort)
    apiFetch<{ items: BusinessRequest[] }>(`/api/requests?${params.toString()}`)
      .then((res) => {
        setItems(res.items)
        if (!selectedId && res.items.length > 0) {
          setSelectedId(initialRequestId || res.items[0].id)
        }
      })
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    const t = setTimeout(loadList, 150)
    return () => clearTimeout(t)
  }, [search, dept, status, sort])

  useEffect(() => {
    if (initialRequestId) setSelectedId(initialRequestId)
  }, [initialRequestId])

  useEffect(() => {
    if (!selectedId) {
      setDetail(null)
      return
    }
    setDetailLoading(true)
    setFeedback(null)
    apiFetch<BusinessRequest>(`/api/requests/${selectedId}`)
      .then(setDetail)
      .catch(() => setDetail(null))
      .finally(() => setDetailLoading(false))
  }, [selectedId])

  const handleReprocess = async () => {
    if (!detail) return
    setReprocessing(true)
    setFeedback(null)
    try {
      await apiFetch(`/api/requests/${detail.id}/process`, { method: 'POST' })
      const updated = await apiFetch<BusinessRequest>(`/api/requests/${detail.id}`)
      setDetail(updated)
      loadList()
      setFeedback('Request re-evaluated against policies P-01 to P-10 and workflow refreshed.')
    } catch (e) {
      setFeedback((e as Error).message)
    } finally {
      setReprocessing(false)
    }
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="wl-page-title">Request Inbox</h1>
        <p className="wl-page-subtitle">
          Incoming requests from Meridian Components staff, with duplicate and split-purchase checks.
        </p>
      </div>

      {/* Filters bar */}
      <div className="wl-card flex flex-col gap-3 p-3.5 md:flex-row md:items-center">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-wl-subtle" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search request ID, subject, sender, or vendor…"
            className="w-full rounded-lg border border-wl-border bg-wl-panel pl-9 pr-3 py-2 text-xs text-wl-text placeholder:text-wl-subtle focus:border-wl-accent focus:outline-none"
          />
        </div>
        <div className="flex flex-wrap gap-2">
          <select value={dept} onChange={(e) => setDept(e.target.value)} className="rounded-lg border border-wl-border bg-wl-panel px-3 py-2 text-xs text-wl-text">
            {DEPARTMENTS.map((d) => <option key={d} value={d}>{d === 'All' ? 'All Departments' : d}</option>)}
          </select>
          <select value={status} onChange={(e) => setStatus(e.target.value)} className="rounded-lg border border-wl-border bg-wl-panel px-3 py-2 text-xs text-wl-text">
            {STATUSES.map((s) => <option key={s} value={s}>{s === 'All' ? 'All Statuses' : s.replace(/_/g, ' ')}</option>)}
          </select>
          <select value={sort} onChange={(e) => setSort(e.target.value)} className="rounded-lg border border-wl-border bg-wl-panel px-3 py-2 text-xs text-wl-text">
            <option value="id_asc">Request ID (R001 → R031)</option>
            <option value="received_desc">Newest First</option>
            <option value="received_asc">Oldest First</option>
            <option value="amount_desc">Highest Amount</option>
            <option value="amount_asc">Lowest Amount</option>
          </select>
        </div>
      </div>

      {error && <ErrorState message={error} onRetry={loadList} />}

      {/* Split email-style layout */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Request list */}
        <div className="lg:col-span-5 xl:col-span-5 space-y-2 max-h-[calc(100vh-260px)] overflow-y-auto pr-1">
          {loading ? (
            <LoadingState label="Loading inbox requests…" />
          ) : items.length === 0 ? (
            <EmptyState title="No matching requests" description="Adjust your search term or status filter." />
          ) : (
            items.map((r) => {
              const isSelected = selectedId === r.id
              return (
                <button
                  key={r.id}
                  onClick={() => setSelectedId(r.id)}
                  className={`w-full rounded-xl border p-3.5 text-left transition ${
                    isSelected
                      ? 'border-wl-accent/60 bg-wl-panel'
                      : 'border-wl-border bg-wl-secondary hover:border-wl-border hover:bg-wl-panel/60'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2 min-w-0">
                      <span className="font-mono text-xs font-bold text-wl-accent">{r.id}</span>
                      <span className="truncate text-sm font-semibold text-wl-text">{r.subject}</span>
                    </div>
                    <StatusBadge status={r.status} />
                  </div>
                  <div className="mt-1.5 flex items-center justify-between text-[11px] text-wl-muted">
                    <span>{r.sender_name} · {r.department_name}</span>
                    <span>{formatDate(r.received_at)}</span>
                  </div>
                  <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5">
                      {r.duplicate_of_id && (
                        <span className="inline-flex items-center gap-1 rounded bg-wl-violet/15 px-1.5 py-0.5 text-[10px] font-medium text-wl-violet">
                          <Copy className="h-2.5 w-2.5" /> Duplicate of {r.duplicate_of_id}
                        </span>
                      )}
                      {r.split_group_amount_inr && (
                        <span className="inline-flex items-center gap-1 rounded bg-wl-warning/15 px-1.5 py-0.5 text-[10px] font-medium text-wl-warning">
                          <SplitSquareHorizontal className="h-2.5 w-2.5" /> Split P-05
                        </span>
                      )}
                      {r.urgency === 'urgent' && <StatusBadge status="urgent" />}
                    </div>
                    <span className="text-xs font-semibold tabular-nums text-wl-text">
                      {formatINR(r.total_amount_inr)}
                    </span>
                  </div>
                </button>
              )
            })
          )}
        </div>

        {/* Detail pane */}
        <div className="lg:col-span-7 xl:col-span-7">
          {detailLoading ? (
            <LoadingState label="Loading request details…" />
          ) : !detail ? (
            <EmptyState title="Select a request" description="Choose any request from the list to inspect its message, extracted attributes, and policy findings." />
          ) : (
            <div className="wl-card p-5 space-y-5">
              {/* Top header */}
              <div className="flex flex-col gap-3 border-b border-wl-border pb-4 sm:flex-row sm:items-start sm:justify-between">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-sm font-bold text-wl-accent">{detail.id}</span>
                    <StatusBadge status={detail.status} />
                    <span className="rounded-md bg-wl-panel px-2 py-0.5 text-[10px] font-medium uppercase tracking-wide text-wl-muted">
                      {detail.category.replace(/_/g, ' ')}
                    </span>
                  </div>
                  <h2 className="mt-2 font-display text-[20px] font-bold text-[#0F2340]">{detail.subject}</h2>
                  <p className="mt-1 text-[13px] text-wl-muted">
                    From <strong className="text-wl-text">{detail.sender_name}</strong> ({detail.sender_id}, {detail.department_name}) · Received {formatDateTime(detail.received_at)}
                  </p>
                </div>
                <div className="flex flex-wrap gap-2 shrink-0">
                  <button
                    onClick={() => onOpenWorkflow(detail.id)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-wl-border bg-wl-panel px-3 py-1.5 text-xs font-medium text-wl-text hover:bg-wl-panelHover"
                  >
                    <GitBranch className="h-3.5 w-3.5 text-wl-accent" />
                    Workflow
                  </button>
                  <button
                    onClick={() => onOpenDecisionHistory(detail.id)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-wl-border bg-wl-panel px-3 py-1.5 text-xs font-medium text-wl-text hover:bg-wl-panelHover"
                  >
                    <FileText className="h-3.5 w-3.5 text-wl-violet" />
                    Decision History
                  </button>
                  <button
                    onClick={handleReprocess}
                    disabled={reprocessing}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-[#0F2340] px-3 py-1.5 text-xs font-semibold text-[#F6F1E7] hover:bg-[#1B365D] disabled:opacity-60"
                  >
                    <RefreshCw className={`h-3.5 w-3.5 ${reprocessing ? 'animate-spin' : ''}`} />
                    {reprocessing ? 'Processing…' : 'Re-process'}
                  </button>
                </div>
              </div>

              {feedback && (
                <div className="rounded-lg border border-wl-accent/30 bg-wl-accent/10 px-3.5 py-2 text-xs text-wl-text">
                  {feedback}
                </div>
              )}

              {/* Duplicate / split warnings */}
              {detail.duplicate_of_id && (
                <div className="flex items-start gap-2.5 rounded-lg border border-wl-violet/40 bg-wl-violet/10 p-3 text-xs text-wl-text">
                  <Copy className="mt-0.5 h-4 w-4 shrink-0 text-wl-violet" />
                  <div>
                    <strong>Possible Duplicate / Follow-up Detected:</strong> Related to{' '}
                    <button onClick={() => setSelectedId(detail.duplicate_of_id)} className="font-mono font-semibold text-wl-accent underline">
                      {detail.duplicate_of_id}
                    </button>. Inspect existing workflow before creating a second purchase.
                  </div>
                </div>
              )}

              {detail.split_group_amount_inr && (
                <div className="flex items-start gap-2.5 rounded-lg border border-wl-warning/40 bg-wl-warning/10 p-3 text-xs text-wl-text">
                  <SplitSquareHorizontal className="mt-0.5 h-4 w-4 shrink-0 text-wl-warning" />
                  <div>
                    <strong>P-05 Split Purchase Flagged:</strong> Aggregated 7-day total for {detail.department_name} / {detail.vendor_name} is{' '}
                    <strong>{formatINR(detail.split_group_amount_inr)}</strong> across{' '}
                    {detail.related_request_ids.join(', ')} and {detail.id}.
                  </div>
                </div>
              )}

              {/* Original Email Body */}
              <div>
                <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-wl-subtle">
                  Original Message
                </div>
                <div className="wl-panel p-4 text-sm leading-relaxed text-wl-text whitespace-pre-line">
                  {detail.body}
                </div>
              </div>

              {/* Policy Answer (for policy enquiries like R014) */}
              {detail.policy_answer && (
                <div>
                  <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-wl-success">
                    Policy Enquiry Response (Grounded in P-01..P-10)
                  </div>
                  <div className="rounded-lg border border-wl-success/30 bg-wl-success/10 p-4 text-xs leading-relaxed text-wl-text whitespace-pre-line">
                    {detail.policy_answer}
                  </div>
                </div>
              )}

              {/* Extracted Details Grid */}
              <div>
                <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-wl-subtle">
                  Extracted Request Details
                </div>
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                  {[
                    { label: 'Vendor', value: detail.vendor_name || 'Not specified' },
                    { label: 'Total Amount', value: formatINR(detail.total_amount_inr) },
                    { label: 'Quantity', value: detail.quantity ?? '—' },
                    { label: 'Unit Price', value: formatINR(detail.unit_price_inr) },
                    { label: 'Quotes Provided', value: detail.quote_count !== null ? `${detail.quote_count} written` : (detail.quotes_attached ? 'Attached (count unverified)' : 'None stated') },
                    { label: 'Urgency', value: detail.urgency_reason ? `${detail.urgency} (${detail.urgency_reason})` : detail.urgency },
                  ].map((f) => (
                    <div key={f.label} className="wl-panel p-3">
                      <div className="text-[10px] uppercase tracking-wide text-wl-subtle">{f.label}</div>
                      <div className="mt-1 text-xs font-medium text-wl-text break-words">{f.value}</div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Missing fields notice */}
              {detail.missing_fields && detail.missing_fields.length > 0 && (
                <div className="flex items-start gap-2 rounded-lg border border-wl-warning/30 bg-wl-warning/10 p-3 text-xs text-wl-warning">
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                  <div>
                    <strong>Clarification / Missing Fields:</strong> {detail.missing_fields.join(', ')}
                  </div>
                </div>
              )}

              {/* Policy evaluation summary */}
              {detail.policy_checks && detail.policy_checks.length > 0 && (
                <div>
                  <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-wl-subtle">
                    Policy Evaluation Summary
                  </div>
                  <div className="divide-y divide-wl-border/60 rounded-lg border border-wl-border bg-wl-secondary overflow-hidden">
                    {detail.policy_checks.map((c) => (
                      <div key={c.policy_id} className="flex flex-col gap-1 p-3 sm:flex-row sm:items-start sm:justify-between">
                        <div className="min-w-0">
                          <div className="flex items-center gap-2">
                            <span className="font-mono text-xs font-bold text-wl-accent">{c.policy_code}</span>
                            <span className="text-xs font-medium text-wl-text">{c.policy_name}</span>
                          </div>
                          <p className="mt-0.5 text-[11px] text-wl-muted">{c.evidence}</p>
                        </div>
                        <div className="shrink-0">
                          <StatusBadge status={c.result} />
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
