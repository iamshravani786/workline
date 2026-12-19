import React, { useEffect, useState } from 'react'
import { BookOpen, CalendarClock, Play, ShieldAlert, Wallet } from 'lucide-react'
import { apiFetch, formatINR } from '../api'
import { LoadingState } from '../components/States'
import { Employee } from '../types'

interface SettingsData {
  app_name: string
  tagline: string
  environment: string
  world_date: string
  mock_tools_url: string
  mock_tools_mode: string
  mock_tools_log_path: string
  llm_provider: string
  llm_configured: boolean
  database_backend: string
  demo_notice: string
}

interface BudgetRow {
  department_name: string
  fiscal_quarter: string
  allocated_inr: number
  spent_inr: number
  remaining_inr: number
}

interface PolicyRow {
  id: string
  code: string
  name: string
  content_md: string
}

export const Settings: React.FC = () => {
  const [cfg, setCfg] = useState<SettingsData | null>(null)
  const [budgets, setBudgets] = useState<BudgetRow[]>([])
  const [policies, setPolicies] = useState<PolicyRow[]>([])
  const [users, setUsers] = useState<Employee[]>([])
  const [slaMsg, setSlaMsg] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  const load = () => {
    setLoading(true)
    Promise.all([
      apiFetch<SettingsData>('/api/settings'),
      apiFetch<{ items: BudgetRow[] }>('/api/budgets'),
      apiFetch<{ items: PolicyRow[] }>('/api/policies'),
      apiFetch<{ items: Employee[] }>('/api/users'),
    ])
      .then(([s, b, p, u]) => {
        setCfg(s)
        setBudgets(b.items)
        setPolicies(p.items)
        setUsers(u.items)
      })
      .finally(() => setLoading(false))
  }

  useEffect(load, [])

  const updateMode = async (mode: string) => {
    const updated = await apiFetch<SettingsData>('/api/settings', {
      method: 'PATCH',
      body: JSON.stringify({ mock_tools_mode: mode }),
    })
    setCfg(updated)
  }

  const runSla = async () => {
    const res = await apiFetch<{ checked: number; reminders_sent: number; escalations_triggered: number }>(
      '/api/sla/run',
      { method: 'POST' }
    )
    setSlaMsg(`SLA sweep complete: ${res.checked} pending approval(s) checked · ${res.reminders_sent} reminder(s) · ${res.escalations_triggered} escalation(s).`)
  }

  if (loading || !cfg) return <LoadingState label="Loading settings and reference data…" />

  return (
    <div className="space-y-6">
      <div>
        <h1 className="wl-page-title">Settings &amp; Policies</h1>
        <p className="wl-page-subtitle">
          Execution settings, 2026 Q4 budgets, employee leave schedule, and company policies (P-01 to P-10).
        </p>
      </div>

      {/* Demo notice */}
      <div className="flex items-start gap-2.5 rounded-lg border border-wl-warning/35 bg-wl-warning/10 p-4 text-xs text-wl-warning">
        <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" />
        <div>
          <strong>Demonstration Environment Notice:</strong> {cfg.demo_notice}
        </div>
      </div>

      {/* Runtime & Execution controls */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <section className="wl-card p-5 space-y-4">
          <h2 className="text-sm font-semibold text-wl-text">Execution &amp; System Configuration</h2>
          <div className="space-y-2 text-xs">
            <div className="flex justify-between"><span className="text-wl-muted">Database Engine</span><span className="font-medium text-wl-text">{cfg.database_backend}</span></div>
            <div className="flex justify-between"><span className="text-wl-muted">Reference World Date</span><span className="font-mono text-wl-accent">{cfg.world_date}</span></div>
            <div className="flex justify-between"><span className="text-wl-muted">Optional Language Provider</span><span className="text-wl-text">{cfg.llm_configured ? cfg.llm_provider : 'Offline deterministic extraction'}</span></div>
            <div className="flex justify-between"><span className="text-wl-muted">Mock Tools Endpoint</span><span className="font-mono text-wl-subtle">{cfg.mock_tools_url}</span></div>
          </div>
          <div className="pt-2 border-t border-wl-border space-y-2">
            <label className="block text-[11px] font-medium text-wl-muted">Mock Execution Mode</label>
            <select
              value={cfg.mock_tools_mode}
              onChange={(e) => updateMode(e.target.value)}
              className="w-full rounded-lg border border-wl-border bg-wl-panel px-3 py-2 text-xs text-wl-text"
            >
              <option value="http_with_local_log">HTTP mock_tools.py with local JSONL log fallback</option>
              <option value="local_log">Local JSONL log only</option>
              <option value="http">Strict HTTP only (localhost:9000)</option>
              <option value="simulate_failure">Simulate outage (test failure &amp; retry)</option>
            </select>
          </div>
        </section>

        <section className="wl-card p-5 space-y-4">
          <h2 className="text-sm font-semibold text-wl-text flex items-center gap-2">
            <CalendarClock className="h-4 w-4 text-wl-accent" /> SLA Reminder &amp; Escalation Sweep (P-06)
          </h2>
          <p className="text-xs text-wl-muted">
            Evaluates elapsed working days (Mon–Fri) against each pending approval step as of <code className="text-wl-accent">{cfg.world_date}</code>.
            Standard steps get a reminder on day 2 and escalate to the approver&apos;s manager on day 3.
          </p>
          <button
            onClick={runSla}
            className="inline-flex items-center gap-2 rounded-lg bg-[#0F2340] px-4 py-2 text-xs font-semibold text-[#F6F1E7] hover:bg-[#1B365D]"
          >
            <Play className="h-3.5 w-3.5" /> Run Working-Day SLA Check
          </button>
          {slaMsg && (
            <div className="rounded-lg border border-wl-success/35 bg-wl-success/10 p-3 text-xs text-wl-success">
              {slaMsg}
            </div>
          )}
        </section>
      </div>

      {/* Budgets */}
      <section className="wl-card overflow-hidden">
        <div className="flex items-center gap-2 border-b border-wl-border px-5 py-3.5">
          <Wallet className="h-4 w-4 text-wl-success" />
          <h2 className="text-sm font-semibold text-wl-text">Department Budgets (2026 Q4 · INR)</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-wl-panel/60 border-b border-wl-border text-wl-subtle">
              <tr>
                <th className="px-5 py-2.5 font-medium">Department</th>
                <th className="px-5 py-2.5 font-medium text-right">Allocated</th>
                <th className="px-5 py-2.5 font-medium text-right">Spent</th>
                <th className="px-5 py-2.5 font-medium text-right">Remaining</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-wl-border/50">
              {budgets.map((b) => (
                <tr key={b.department_name}>
                  <td className="px-5 py-2.5 font-medium text-wl-text">{b.department_name}</td>
                  <td className="px-5 py-2.5 text-right tabular-nums text-wl-muted">{formatINR(b.allocated_inr)}</td>
                  <td className="px-5 py-2.5 text-right tabular-nums text-wl-warning">{formatINR(b.spent_inr)}</td>
                  <td className="px-5 py-2.5 text-right tabular-nums font-semibold text-wl-success">{formatINR(b.remaining_inr)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Employees, Leave & Delegates */}
      <section className="wl-card overflow-hidden">
        <div className="border-b border-wl-border px-5 py-3.5">
          <h2 className="text-sm font-semibold text-wl-text">Employee Directory, Leave Windows &amp; Delegates (P-07)</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-wl-panel/60 border-b border-wl-border text-wl-subtle">
              <tr>
                <th className="px-4 py-2.5 font-medium">ID</th>
                <th className="px-4 py-2.5 font-medium">Name</th>
                <th className="px-4 py-2.5 font-medium">Dept</th>
                <th className="px-4 py-2.5 font-medium">Role</th>
                <th className="px-4 py-2.5 font-medium">Reports To</th>
                <th className="px-4 py-2.5 font-medium">Leave Window</th>
                <th className="px-4 py-2.5 font-medium">Delegate</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-wl-border/50">
              {users.map((u) => (
                <tr key={u.id}>
                  <td className="px-4 py-2 font-mono text-wl-accent">{u.id}</td>
                  <td className="px-4 py-2 font-medium text-wl-text">{u.name}</td>
                  <td className="px-4 py-2 text-wl-muted">{u.department_name}</td>
                  <td className="px-4 py-2 text-wl-muted">{u.role}</td>
                  <td className="px-4 py-2 text-wl-subtle">{u.reports_to_name || '—'}</td>
                  <td className="px-4 py-2 text-wl-warning">
                    {u.on_leave_from ? `${u.on_leave_from} → ${u.on_leave_to}` : 'Active'}
                  </td>
                  <td className="px-4 py-2 text-wl-violet">{u.delegate_name || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Policy Documents */}
      <section className="space-y-3">
        <div className="flex items-center gap-2">
          <BookOpen className="h-4.5 w-4.5 text-wl-accent" />
          <h2 className="text-sm font-semibold text-wl-text">Company Policy Documents (P-01 to P-10)</h2>
        </div>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {policies.map((p) => (
            <div key={p.id} className="wl-card p-4 space-y-1.5">
              <div className="flex items-center gap-2">
                <span className="font-mono text-xs font-bold text-wl-accent">{p.code}</span>
                <span className="text-xs font-semibold text-wl-text">{p.name}</span>
              </div>
              <pre className="whitespace-pre-wrap font-sans text-[11px] leading-relaxed text-wl-muted">
                {p.content_md.replace(/^#[^\n]*\n/, '').trim()}
              </pre>
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}
