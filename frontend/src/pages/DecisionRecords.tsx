import React, { useEffect, useState } from 'react'
import { Download, RefreshCw, Search, Terminal } from 'lucide-react'
import { apiFetch, formatDateTime, getExportUrl } from '../api'
import { EmptyState, LoadingState } from '../components/States'
import { StatusBadge } from '../components/StatusBadge'
import { AuditEventItem, ExecutionLogItem } from '../types'

export const DecisionRecords: React.FC<{ onOpenDecisionHistory: (requestId: string) => void }> = ({
  onOpenDecisionHistory,
}) => {
  const [tab, setTab] = useState<'audit' | 'executions'>('audit')
  const [search, setSearch] = useState('')
  const [policyFilter, setPolicyFilter] = useState('')
  const [audits, setAudits] = useState<AuditEventItem[]>([])
  const [execs, setExecs] = useState<ExecutionLogItem[]>([])
  const [loading, setLoading] = useState(true)
  const [feedback, setFeedback] = useState<string | null>(null)

  const load = () => {
    setLoading(true)
    if (tab === 'audit') {
      const p = new URLSearchParams()
      if (search.trim()) p.set('search', search.trim())
      if (policyFilter) p.set('policy_ref', policyFilter)
      apiFetch<{ items: AuditEventItem[] }>(`/api/audit?${p.toString()}`)
        .then((res) => setAudits(res.items))
        .finally(() => setLoading(false))
    } else {
      apiFetch<{ items: ExecutionLogItem[] }>('/api/executions')
        .then((res) => setExecs(res.items))
        .finally(() => setLoading(false))
    }
  }

  useEffect(() => {
    const t = setTimeout(load, 150)
    return () => clearTimeout(t)
  }, [tab, search, policyFilter])

  const retryExec = async (logId: number) => {
    setFeedback(null)
    try {
      const res = await apiFetch<{ status: string; attempt_count: number; error_message: string | null }>(
        `/api/executions/${logId}/retry`,
        { method: 'POST' }
      )
      setFeedback(`Retry completed (attempt #${res.attempt_count}): ${res.status}${res.error_message ? ` — ${res.error_message}` : ''}`)
      load()
    } catch (e) {
      setFeedback((e as Error).message)
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="wl-page-title">Decision Records</h1>
          <p className="wl-page-subtitle">
            Complete audit history and simulated tool execution logs (email, notify, PO).
          </p>
        </div>
        <a
          href={getExportUrl('/api/audit/export')}
          download="workline_audit_records.csv"
          className="inline-flex items-center gap-1.5 rounded-lg border border-wl-border bg-wl-panel px-3.5 py-2 text-xs font-medium text-wl-text hover:border-wl-accent"
        >
          <Download className="h-3.5 w-3.5 text-wl-accent" />
          Export Audit CSV
        </a>
      </div>

      {/* Tabs + search */}
      <div className="wl-card flex flex-col gap-3 p-3.5 md:flex-row md:items-center">
        <div className="inline-flex rounded-lg border border-wl-border bg-wl-bg p-1">
          <button
            onClick={() => setTab('audit')}
            className={`rounded-md px-3 py-1.5 text-xs font-medium ${tab === 'audit' ? 'bg-wl-panel text-wl-accent' : 'text-wl-muted'}`}
          >
            Audit Events
          </button>
          <button
            onClick={() => setTab('executions')}
            className={`rounded-md px-3 py-1.5 text-xs font-medium ${tab === 'executions' ? 'bg-wl-panel text-wl-accent' : 'text-wl-muted'}`}
          >
            Execution Logs
          </button>
        </div>
        {tab === 'audit' && (
          <>
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-wl-subtle" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search event ID, request ID, actor, action, or reason…"
                className="w-full rounded-lg border border-wl-border bg-wl-panel pl-9 pr-3 py-2 text-xs text-wl-text focus:border-wl-accent focus:outline-none"
              />
            </div>
            <select
              value={policyFilter}
              onChange={(e) => setPolicyFilter(e.target.value)}
              className="rounded-lg border border-wl-border bg-wl-panel px-3 py-2 text-xs text-wl-text"
            >
              <option value="">All Policies</option>
              {['P-01', 'P-02', 'P-03', 'P-04', 'P-05', 'P-06', 'P-07', 'P-08', 'P-09', 'P-10'].map((p) => (
                <option key={p} value={p}>{p}</option>
              ))}
            </select>
          </>
        )}
      </div>

      {feedback && (
        <div className="rounded-lg border border-wl-accent/35 bg-wl-accent/10 px-4 py-2.5 text-xs text-wl-text">
          {feedback}
        </div>
      )}

      {loading ? (
        <LoadingState label="Loading records…" />
      ) : tab === 'audit' ? (
        audits.length === 0 ? (
          <EmptyState title="No audit events found" description="Try clearing the search query or policy filter." />
        ) : (
          <div className="wl-card overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-wl-panel/60 border-b border-wl-border text-wl-subtle">
                  <tr>
                    <th className="px-4 py-3 font-medium">Event ID</th>
                    <th className="px-4 py-3 font-medium">Request</th>
                    <th className="px-4 py-3 font-medium">Timestamp</th>
                    <th className="px-4 py-3 font-medium">Actor</th>
                    <th className="px-4 py-3 font-medium">Action</th>
                    <th className="px-4 py-3 font-medium">Policy</th>
                    <th className="px-4 py-3 font-medium">Reason</th>
                    <th className="px-4 py-3 font-medium">Result</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-wl-border/50">
                  {audits.map((e) => (
                    <tr key={e.event_uid} className="hover:bg-wl-panel/40">
                      <td className="px-4 py-2.5 font-mono text-[11px] text-wl-subtle whitespace-nowrap">{e.event_uid}</td>
                      <td className="px-4 py-2.5 whitespace-nowrap">
                        {e.request_id ? (
                          <button onClick={() => onOpenDecisionHistory(e.request_id!)} className="font-mono font-semibold text-wl-accent hover:underline">
                            {e.request_id}
                          </button>
                        ) : '—'}
                      </td>
                      <td className="px-4 py-2.5 text-wl-muted whitespace-nowrap">{formatDateTime(e.timestamp)}</td>
                      <td className="px-4 py-2.5 whitespace-nowrap">
                        <div className="text-wl-text font-medium">{e.actor_name}</div>
                        <div className="text-[10px] text-wl-subtle capitalize">{e.actor_type} · {e.department_name || '—'}</div>
                      </td>
                      <td className="px-4 py-2.5 text-wl-text whitespace-nowrap">{e.action.replace(/_/g, ' ')}</td>
                      <td className="px-4 py-2.5 font-mono text-[11px] text-wl-accent whitespace-nowrap">{e.policy_ref || '—'}</td>
                      <td className="px-4 py-2.5 text-wl-muted max-w-[280px]">{e.reason}</td>
                      <td className="px-4 py-2.5 whitespace-nowrap">
                        {e.execution_result ? <StatusBadge status={e.execution_result} /> : '—'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )
      ) : (
        <div className="wl-card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-wl-panel/60 border-b border-wl-border text-wl-subtle">
                <tr>
                  <th className="px-4 py-3 font-medium">Tool</th>
                  <th className="px-4 py-3 font-medium">Request</th>
                  <th className="px-4 py-3 font-medium">Payload</th>
                  <th className="px-4 py-3 font-medium">Attempts</th>
                  <th className="px-4 py-3 font-medium">Executed At</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-wl-border/50">
                {execs.map((l) => (
                  <tr key={l.id} className="hover:bg-wl-panel/40">
                    <td className="px-4 py-2.5 whitespace-nowrap">
                      <span className="inline-flex items-center gap-1.5 font-mono text-xs text-wl-accent">
                        <Terminal className="h-3 w-3" /> POST /{l.tool}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-wl-accent whitespace-nowrap">{l.request_id || '—'}</td>
                    <td className="px-4 py-2.5 text-[11px] text-wl-muted font-mono max-w-[320px] truncate" title={JSON.stringify(l.payload)}>
                      {JSON.stringify(l.payload)}
                    </td>
                    <td className="px-4 py-2.5 text-wl-text tabular-nums">{l.attempt_count}</td>
                    <td className="px-4 py-2.5 text-wl-muted whitespace-nowrap">{formatDateTime(l.executed_at)}</td>
                    <td className="px-4 py-2.5 whitespace-nowrap"><StatusBadge status={l.status} /></td>
                    <td className="px-4 py-2.5 text-right">
                      {l.status === 'failed' ? (
                        <button
                          onClick={() => retryExec(l.id)}
                          className="inline-flex items-center gap-1 rounded bg-wl-warning/20 px-2 py-1 text-[10px] font-semibold text-wl-warning hover:bg-wl-warning/30"
                        >
                          <RefreshCw className="h-3 w-3" /> Retry
                        </button>
                      ) : (
                        <span className="text-[10px] text-wl-subtle">Idempotent</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
