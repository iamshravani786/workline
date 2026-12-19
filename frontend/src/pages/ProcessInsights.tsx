import React, { useEffect, useState } from 'react'
import { AlertTriangle, BarChart3, Clock, Info, RotateCcw, Sliders } from 'lucide-react'
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { apiFetch } from '../api'
import { ErrorState, LoadingState } from '../components/States'

interface StageMetric {
  stage: string
  label: string
  observation_count: number
  avg_wait_hours: number
  median_wait_hours: number
  p90_wait_hours: number
  avg_processing_hours: number
  is_external: boolean
  department_scope: string
  possible_reason_inference: string
  suggested_improvement: string
  evidence_summary: string
}

interface AnalyticsData {
  total_cases: number
  total_steps: number
  avg_case_duration_hours: number
  median_case_duration_hours: number
  avg_internal_wait_hours: number
  avg_external_delivery_hours: number
  sla_performance: {
    reference_threshold_hours: number
    total_approval_observations: number
    within_sla_count: number
    breached_sla_count: number
    compliance_pct: number
    note: string
  }
  stages: StageMetric[]
  departments: Array<{
    department: string
    is_external: boolean
    observations: number
    avg_wait_hours: number
    median_wait_hours: number
    avg_processing_hours: number
  }>
  approval_analysis: Array<{
    step: string
    label: string
    count: number
    avg_wait_hours: number
    median_wait_hours: number
    within_48h_pct: number
    breach_pct: number
  }>
  duration_distribution: Array<{ bucket: string; cases: number }>
  volume_by_month: Array<{ month: string; cases: number; avg_duration_hours: number; total_spend_inr: number }>
}

interface WhatIfResult {
  is_projection: boolean
  label: string
  current_avg_duration_hours: number
  proposed_avg_duration_hours: number
  time_saved_hours: number
  time_saved_pct: number
  assumptions: string[]
}

export const ProcessInsights: React.FC = () => {
  const [data, setData] = useState<AnalyticsData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [overrides, setOverrides] = useState<Record<string, number>>({})
  const [simResult, setSimResult] = useState<WhatIfResult | null>(null)

  useEffect(() => {
    apiFetch<AnalyticsData>('/api/analytics')
      .then((res) => {
        setData(res)
        const init: Record<string, number> = {}
        const fin = res.stages.find((s) => s.stage === 'finance_approval')
        const dir = res.stages.find((s) => s.stage === 'director_approval')
        const qt = res.stages.find((s) => s.stage === 'quote_collection')
        if (fin) init.finance_approval = 24
        if (dir) init.director_approval = 20
        if (qt) init.quote_collection = 10
        setOverrides(init)
      })
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    if (!data || Object.keys(overrides).length === 0) return
    const t = setTimeout(() => {
      apiFetch<WhatIfResult>('/api/analytics/what-if', {
        method: 'POST',
        body: JSON.stringify({ stage_overrides: overrides }),
      })
        .then(setSimResult)
        .catch(() => {})
    }, 180)
    return () => clearTimeout(t)
  }, [overrides, data])

  if (loading) return <LoadingState label="Calculating historical process metrics…" />
  if (error || !data) return <ErrorState message={error || 'Analytics unavailable'} />

  const topBottlenecks = data.stages.slice(0, 5)
  const tooltipStyle = { backgroundColor: '#FFFDF9', borderColor: '#DFD3BE', borderRadius: 8, fontSize: 12, color: '#132642' }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="wl-page-title">Process Insights</h1>
        <p className="wl-page-subtitle">
          See where requests wait the longest, based on <strong className="text-[#0F2340]">{data.total_cases}</strong> completed past cases (<strong className="text-[#0F2340]">{data.total_steps.toLocaleString()}</strong> steps).
        </p>
      </div>

      {/* Summary KPIs */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <div className="wl-card p-4">
          <div className="text-[11px] text-wl-muted">Completed Cases</div>
          <div className="mt-1 font-display text-2xl font-bold text-wl-text tabular-nums">{data.total_cases}</div>
          <div className="text-[10px] text-wl-subtle">{data.total_steps.toLocaleString()} step rows</div>
        </div>
        <div className="wl-card p-4">
          <div className="text-[11px] text-wl-muted">Avg Total Duration</div>
          <div className="mt-1 font-display text-2xl font-bold text-wl-accent tabular-nums">{data.avg_case_duration_hours}h</div>
          <div className="text-[10px] text-wl-subtle">Median {data.median_case_duration_hours}h</div>
        </div>
        <div className="wl-card p-4">
          <div className="text-[11px] text-wl-muted">Avg Internal Wait</div>
          <div className="mt-1 font-display text-2xl font-bold text-wl-violet tabular-nums">{data.avg_internal_wait_hours}h</div>
          <div className="text-[10px] text-wl-subtle">Excludes external vendor delivery</div>
        </div>
        <div className="wl-card p-4">
          <div className="text-[11px] text-wl-muted">Vendor Delivery Wait</div>
          <div className="mt-1 font-display text-2xl font-bold text-wl-warning tabular-nums">{data.avg_external_delivery_hours}h</div>
          <div className="text-[10px] text-wl-warning/80">External Vendor Stage</div>
        </div>
        <div className="wl-card p-4">
          <div className="text-[11px] text-wl-muted">Approval ≤ 48h Ref.</div>
          <div className="mt-1 font-display text-2xl font-bold text-wl-success tabular-nums">{data.sla_performance.compliance_pct}%</div>
          <div className="text-[10px] text-wl-subtle">{data.sla_performance.breached_sla_count} of {data.sla_performance.total_approval_observations} &gt; 48h</div>
        </div>
      </div>

      {/* Charts Grid */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
        {/* 1. Average Waiting Time by Stage */}
        <section className="wl-card p-5">
          <h2 className="wl-section-title">Average Waiting Time by Stage (hours)</h2>
          <p className="text-xs text-wl-muted mb-3">Gold = external Vendor Delivery · Red = top internal bottleneck · Navy = other stages</p>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.stages} layout="vertical" margin={{ left: 32, right: 16 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5DAC6" horizontal={false} />
                <XAxis type="number" tick={{ fill: '#4B5E7A', fontSize: 11 }} />
                <YAxis type="category" dataKey="label" width={115} tick={{ fill: '#132642', fontSize: 11 }} />
                <Tooltip contentStyle={tooltipStyle} />
                <Bar dataKey="avg_wait_hours" name="Avg Wait (h)" radius={[0, 4, 4, 0]}>
                  {data.stages.map((s) => (
                    <Cell key={s.stage} fill={s.is_external ? '#B68D40' : s.stage === 'finance_approval' ? '#A6323B' : '#142D52'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        {/* 2. Median Waiting Time by Stage */}
        <section className="wl-card p-5">
          <h2 className="wl-section-title">Median Waiting Time by Stage (hours)</h2>
          <p className="text-xs text-wl-muted mb-3">Less skewed by extreme outliers than the mean</p>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.stages} layout="vertical" margin={{ left: 32, right: 16 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5DAC6" horizontal={false} />
                <XAxis type="number" tick={{ fill: '#4B5E7A', fontSize: 11 }} />
                <YAxis type="category" dataKey="label" width={115} tick={{ fill: '#132642', fontSize: 11 }} />
                <Tooltip contentStyle={tooltipStyle} />
                <Bar dataKey="median_wait_hours" name="Median Wait (h)" fill="#5A4A8A" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        {/* 3. Department Delay Comparison */}
        <section className="wl-card p-5">
          <h2 className="wl-section-title">Department Delay Comparison</h2>
          <p className="text-xs text-wl-muted mb-3">Average wait vs active processing time per stage owner</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.departments} margin={{ left: -12, right: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5DAC6" vertical={false} />
                <XAxis dataKey="department" tick={{ fill: '#4B5E7A', fontSize: 10 }} />
                <YAxis tick={{ fill: '#4B5E7A', fontSize: 11 }} />
                <Tooltip contentStyle={tooltipStyle} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="avg_wait_hours" name="Avg Wait (h)" fill="#142D52" radius={[4, 4, 0, 0]} />
                <Bar dataKey="avg_processing_hours" name="Avg Processing (h)" fill="#1B7A54" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        {/* 4. Workflow Duration Distribution */}
        <section className="wl-card p-5">
          <h2 className="wl-section-title">Workflow Duration Distribution</h2>
          <p className="text-xs text-wl-muted mb-3">End-to-end duration across 300 completed requests</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.duration_distribution} margin={{ left: -12, right: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5DAC6" vertical={false} />
                <XAxis dataKey="bucket" tick={{ fill: '#4B5E7A', fontSize: 11 }} />
                <YAxis tick={{ fill: '#4B5E7A', fontSize: 11 }} />
                <Tooltip contentStyle={tooltipStyle} />
                <Bar dataKey="cases" name="Completed Cases" fill="#B68D40" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        {/* 5. Approval Delay & SLA Performance */}
        <section className="wl-card p-5">
          <h2 className="wl-section-title">Approval Delay &amp; 48h Reference Compliance</h2>
          <p className="text-xs text-wl-muted mb-3">{data.sla_performance.note}</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.approval_analysis} margin={{ left: -12, right: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5DAC6" vertical={false} />
                <XAxis dataKey="label" tick={{ fill: '#4B5E7A', fontSize: 10 }} />
                <YAxis tick={{ fill: '#4B5E7A', fontSize: 11 }} />
                <Tooltip contentStyle={tooltipStyle} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="within_48h_pct" name="Within 48h (%)" fill="#1B7A54" stackId="a" />
                <Bar dataKey="breach_pct" name="Over 48h (%)" fill="#A6323B" stackId="a" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        {/* 6. Historical Request Volume */}
        <section className="wl-card p-5">
          <h2 className="wl-section-title">Historical Request Volume</h2>
          <p className="text-xs text-wl-muted mb-3">Monthly completed request count from imported history</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data.volume_by_month} margin={{ left: -12, right: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5DAC6" vertical={false} />
                <XAxis dataKey="month" tick={{ fill: '#4B5E7A', fontSize: 11 }} />
                <YAxis tick={{ fill: '#4B5E7A', fontSize: 11 }} />
                <Tooltip contentStyle={tooltipStyle} />
                <Area type="monotone" dataKey="cases" name="Cases" stroke="#142D52" fill="#142D52" fillOpacity={0.14} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>

      {/* WHERE WORK GETS STUCK */}
      <section className="space-y-3">
        <div className="flex items-center gap-2">
          <AlertTriangle className="h-5 w-5 text-wl-warning" />
          <h2 className="font-display text-lg font-bold tracking-tight text-wl-text">
            Where Work Gets Stuck
          </h2>
        </div>
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {topBottlenecks.map((b) => (
            <div key={b.stage} className={`wl-card p-5 space-y-2.5 ${b.stage === 'finance_approval' ? 'border-wl-danger/40' : ''}`}>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <h3 className="text-sm font-bold text-wl-text">{b.label}</h3>
                    {b.is_external ? (
                      <span className="rounded bg-wl-warning/20 px-2 py-0.5 text-[10px] font-semibold text-wl-warning">
                        External Vendor Stage
                      </span>
                    ) : (
                      <span className="rounded bg-wl-accent/15 px-2 py-0.5 text-[10px] font-semibold text-wl-accent">
                        Internal · {b.department_scope}
                      </span>
                    )}
                  </div>
                  <p className="mt-1 text-[11px] text-wl-subtle">{b.observation_count} observations · Active processing avg: {b.avg_processing_hours}h</p>
                </div>
                <div className="text-right shrink-0">
                  <div className="font-display text-lg font-bold text-wl-text tabular-nums">{b.avg_wait_hours}h</div>
                  <div className="text-[10px] text-wl-subtle">median {b.median_wait_hours}h</div>
                </div>
              </div>
              <p className="text-xs text-wl-muted">{b.evidence_summary}</p>
              <div className="wl-panel p-3 text-xs text-wl-muted">
                <strong className="text-wl-violet">Possible Reason (Inference):</strong> {b.possible_reason_inference.replace(/^Inference:\s*/i, '')}
              </div>
              <div className="text-xs text-wl-success">
                <strong>Suggested Improvement:</strong> {b.suggested_improvement}
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* WHAT-IF SIMULATOR */}
      <section className="wl-card p-6 space-y-5">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <div className="flex items-center gap-2">
              <Sliders className="h-4.5 w-4.5 text-wl-accent" />
              <h2 className="font-display text-lg font-bold text-wl-text">What-If Simulator</h2>
              <span className="rounded-full border border-wl-violet/40 bg-wl-violet/15 px-2 py-0.5 text-[10px] font-semibold text-wl-violet">
                Projected Estimate
              </span>
            </div>
            <p className="mt-0.5 text-xs text-wl-muted">
              Adjust assumed waiting times to model expected workflow duration. No company approval policy (P-01 to P-10) is modified.
            </p>
          </div>
          <button
            onClick={() => {
              const reset: Record<string, number> = {}
              data.stages.forEach((s) => {
                if (['finance_approval', 'director_approval', 'quote_collection', 'stock_check', 'delivery'].includes(s.stage)) {
                  reset[s.stage] = s.avg_wait_hours
                }
              })
              setOverrides(reset)
            }}
            className="inline-flex items-center gap-1.5 rounded-lg border border-wl-border bg-wl-panel px-3 py-1.5 text-xs text-wl-muted hover:text-wl-text"
          >
            <RotateCcw className="h-3.5 w-3.5" /> Reset to Baseline
          </button>
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="lg:col-span-7 space-y-4">
            {data.stages
              .filter((s) => ['finance_approval', 'director_approval', 'quote_collection', 'stock_check', 'delivery'].includes(s.stage))
              .map((s) => {
                const val = overrides[s.stage] ?? s.avg_wait_hours
                return (
                  <div key={s.stage} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium text-wl-text">
                        {s.label} {s.is_external && <span className="text-[10px] text-wl-warning">(External)</span>}
                      </span>
                      <span className="font-mono text-wl-accent">
                        {val.toFixed(1)}h <span className="text-wl-subtle">(current {s.avg_wait_hours}h)</span>
                      </span>
                    </div>
                    <input
                      type="range"
                      min={2}
                      max={Math.ceil(s.avg_wait_hours * 1.2)}
                      step={1}
                      value={val}
                      onChange={(e) => setOverrides((o) => ({ ...o, [s.stage]: Number(e.target.value) }))}
                      className="w-full accent-[#0F2340]"
                    />
                  </div>
                )
              })}
          </div>

          <div className="lg:col-span-5 wl-panel p-5 flex flex-col justify-between gap-4">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <div className="text-[10px] uppercase tracking-wider text-wl-subtle">Current Avg Duration</div>
                <div className="mt-1 font-display text-2xl font-bold text-wl-text tabular-nums">
                  {simResult?.current_avg_duration_hours ?? data.avg_case_duration_hours}h
                </div>
              </div>
              <div>
                <div className="text-[10px] uppercase tracking-wider text-wl-accent">Proposed Avg Duration</div>
                <div className="mt-1 font-display text-2xl font-bold text-wl-accent tabular-nums">
                  {simResult?.proposed_avg_duration_hours ?? data.avg_case_duration_hours}h
                </div>
              </div>
            </div>
            <div className="rounded-lg border border-wl-success/30 bg-wl-success/10 p-3 flex items-center justify-between">
              <span className="text-xs font-medium text-wl-text flex items-center gap-1.5">
                <Clock className="h-4 w-4 text-wl-success" /> Projected Time Saved
              </span>
              <span className="font-display text-lg font-bold text-wl-success tabular-nums">
                {simResult?.time_saved_hours ?? 0}h ({simResult?.time_saved_pct ?? 0}%)
              </span>
            </div>
            <div className="space-y-1">
              <div className="flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wide text-wl-subtle">
                <Info className="h-3 w-3" /> Projection Assumptions
              </div>
              <ul className="space-y-1 text-[11px] text-wl-muted list-disc list-inside">
                {(simResult?.assumptions || []).map((a, i) => <li key={i}>{a}</li>)}
              </ul>
            </div>
          </div>
        </div>
      </section>
    </div>
  )
}
