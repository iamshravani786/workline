import React, { useEffect, useMemo, useState } from 'react'
import {
  Background,
  Controls,
  Edge,
  Handle,
  MarkerType,
  Node,
  Position,
  ReactFlow,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { Clock, FileText, GitBranch, ShieldCheck, User, X } from 'lucide-react'
import { apiFetch, formatDateTime, formatINR } from '../api'
import { EmptyState, ErrorState, LoadingState } from '../components/States'
import { StatusBadge } from '../components/StatusBadge'
import { WorkflowStep, WorkflowSummary } from '../types'

interface WorkflowDetailResponse {
  workflow: {
    id: string
    request_id: string
    workflow_type: string
    status: string
    current_step_id: string | null
    sla_days_per_step: number
    is_urgent: boolean
    summary: string | null
  }
  request: {
    id: string
    subject: string
    sender_name: string
    department_name: string
    vendor_name: string | null
    total_amount_inr: number | null
    status: string
    urgency: string
  } | null
  steps: WorkflowStep[]
  timeline: Array<{
    event_uid: string
    timestamp: string | null
    actor_name: string
    actor_type: string
    action: string
    policy_ref: string | null
    reason: string
  }>
}

const NODE_COLORS: Record<string, { border: string; bg: string; dot: string }> = {
  completed: { border: '#1B7A54', bg: '#EDF7F2', dot: '#1B7A54' },
  in_progress: { border: '#142D52', bg: '#ECF1F8', dot: '#142D52' },
  ready: { border: '#142D52', bg: '#ECF1F8', dot: '#142D52' },
  waiting: { border: '#B68D40', bg: '#FBF4E6', dot: '#9A6312' },
  blocked: { border: '#A6323B', bg: '#FCEEEF', dot: '#A6323B' },
  escalated: { border: '#5A4A8A', bg: '#F2EFF9', dot: '#5A4A8A' },
  rejected: { border: '#A6323B', bg: '#FCEEEF', dot: '#A6323B' },
  pending: { border: '#C9BEA9', bg: '#FFFDF9', dot: '#6E7C8F' },
  skipped: { border: '#D6CCBC', bg: '#F6F1E7', dot: '#8D98A8' },
}

interface StepNodeData {
  step: WorkflowStep
  selected: boolean
  targetPos: Position
  sourcePos: Position
}

const StepNode: React.FC<{ data: StepNodeData }> = ({ data }) => {
  const { step, selected, targetPos, sourcePos } = data
  const c = NODE_COLORS[step.status] || NODE_COLORS.pending
  return (
    <div
      style={{
        borderColor: selected ? '#0F2340' : c.border,
        backgroundColor: c.bg,
        boxShadow: selected ? '0 0 0 2.5px rgba(15,35,64,0.22)' : '0 1px 3px rgba(15,35,64,0.06)',
      }}
      className="w-[244px] rounded-xl border-[1.5px] px-4 py-3 text-left transition"
    >
      <Handle
        type="target"
        position={targetPos}
        style={{ background: c.border, width: 8, height: 8, border: '1.5px solid #FFFDF9' }}
      />
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-mono font-semibold text-wl-subtle">Step {step.step_order}</span>
        <span className="inline-flex items-center gap-1.5 text-[11px] font-bold capitalize" style={{ color: c.dot }}>
          <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: c.dot }} />
          {step.status.replace(/_/g, ' ')}
        </span>
      </div>
      <div className="mt-1.5 text-[14px] font-bold text-[#0F2340] leading-snug">{step.step_name}</div>
      <div className="mt-2 flex items-center justify-between gap-2 text-[12px] text-wl-muted">
        <span className="truncate">{step.assigned_employee_name || step.department_name}</span>
        {step.policy_ref && (
          <span className="shrink-0 rounded bg-[#0F2340]/10 px-1.5 py-0.5 font-mono text-[10px] font-bold text-[#0F2340]">
            {step.policy_ref}
          </span>
        )}
      </div>
      <Handle
        type="source"
        position={sourcePos}
        style={{ background: c.border, width: 8, height: 8, border: '1.5px solid #FFFDF9' }}
      />
    </div>
  )
}

const nodeTypes = { stepNode: StepNode }

interface Props {
  initialRequestId?: string
  onOpenDecisionHistory: (requestId: string) => void
}

export const WorkflowCentre: React.FC<Props> = ({ initialRequestId, onOpenDecisionHistory }) => {
  const [list, setList] = useState<WorkflowSummary[]>([])
  const [selectedReqId, setSelectedReqId] = useState<string>(initialRequestId || '')
  const [detail, setDetail] = useState<WorkflowDetailResponse | null>(null)
  const [activeStep, setActiveStep] = useState<WorkflowStep | null>(null)
  const [loadingList, setLoadingList] = useState(true)
  const [loadingDetail, setLoadingDetail] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    apiFetch<{ items: WorkflowSummary[] }>('/api/workflows')
      .then((res) => {
        setList(res.items)
        if (!selectedReqId && res.items.length > 0) {
          const defaultWf = res.items.find((w) => w.request_id === 'R011') || res.items[0]
          setSelectedReqId(initialRequestId || defaultWf.request_id)
        }
      })
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoadingList(false))
  }, [])

  useEffect(() => {
    if (initialRequestId) setSelectedReqId(initialRequestId)
  }, [initialRequestId])

  useEffect(() => {
    if (!selectedReqId) return
    setLoadingDetail(true)
    setActiveStep(null)
    apiFetch<WorkflowDetailResponse>(`/api/workflows/${selectedReqId}`)
      .then((d) => {
        setDetail(d)
        // Auto-select the first blocked/waiting step so the right panel is immediately helpful
        const highlight = d.steps.find((s) => s.status === 'blocked' || s.status === 'waiting' || s.status === 'rejected') || d.steps[0]
        setActiveStep(highlight || null)
      })
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoadingDetail(false))
  }, [selectedReqId])

  const { nodes, edges } = useMemo(() => {
    if (!detail) return { nodes: [] as Node[], edges: [] as Edge[] }
    const cols = 3
    const colGap = 300
    const rowGap = 152

    const ns: Node[] = detail.steps.map((s, idx) => {
      const row = Math.floor(idx / cols)
      const colInRow = idx % cols
      const isOddRow = row % 2 === 1
      const visualCol = isOddRow ? cols - 1 - colInRow : colInRow
      const isFirstInRow = colInRow === 0
      const isLastInRow = colInRow === cols - 1 || idx === detail.steps.length - 1

      // Proper serpentine handle directions so arrows NEVER loop behind cards!
      let targetPos = isOddRow ? Position.Right : Position.Left
      if (isFirstInRow && row > 0) targetPos = Position.Top

      let sourcePos = isOddRow ? Position.Left : Position.Right
      if (isLastInRow && idx < detail.steps.length - 1) sourcePos = Position.Bottom

      return {
        id: s.id,
        type: 'stepNode',
        position: { x: visualCol * colGap, y: row * rowGap },
        data: { step: s, selected: activeStep?.id === s.id, targetPos, sourcePos },
      }
    })

    const es: Edge[] = []
    detail.steps.forEach((s) => {
      s.depends_on.forEach((depId) => {
        const isDone = s.status === 'completed'
        const isBlocked = s.status === 'blocked' || s.status === 'rejected'
        const stroke = isDone ? '#1B7A54' : isBlocked ? '#A6323B' : '#94A1B2'
        es.push({
          id: `${depId}-${s.id}`,
          source: depId,
          target: s.id,
          type: 'smoothstep',
          animated: s.status === 'in_progress' || s.status === 'waiting',
          style: { stroke, strokeWidth: 2 },
          markerEnd: { type: MarkerType.ArrowClosed, color: stroke, width: 16, height: 16 },
        })
      })
    })
    return { nodes: ns, edges: es }
  }, [detail, activeStep])

  if (loadingList) return <LoadingState label="Loading workflow centre…" />
  if (error) return <ErrorState message={error} />

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="wl-page-title">Workflow Centre</h1>
          <p className="wl-page-subtitle">
            Follow each request step by step. Click any box to see who owns it and why it is waiting.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <select
            value={selectedReqId}
            onChange={(e) => setSelectedReqId(e.target.value)}
            className="wl-input min-w-[260px] sm:w-auto py-2 text-[13px] font-medium"
          >
            {list.map((w) => (
              <option key={w.id} value={w.request_id}>
                {w.request_id} — {w.subject} ({w.status.replace(/_/g, ' ')})
              </option>
            ))}
          </select>
          {selectedReqId && (
            <button
              onClick={() => onOpenDecisionHistory(selectedReqId)}
              className="inline-flex items-center gap-2 rounded-lg border border-wl-border bg-[#FFFDF9] px-3.5 py-2 text-[13px] font-semibold text-[#0F2340] hover:bg-wl-panel"
            >
              <FileText className="h-4 w-4 text-wl-navy" />
              Decision History
            </button>
          )}
        </div>
      </div>

      {/* Simple status legend */}
      <div className="flex flex-wrap items-center gap-5 text-[12px] font-medium text-wl-muted">
        {[
          { label: 'Completed', color: '#1B7A54' },
          { label: 'In Progress', color: '#142D52' },
          { label: 'Waiting', color: '#B68D40' },
          { label: 'Blocked / Rejected', color: '#A6323B' },
          { label: 'Escalated', color: '#5A4A8A' },
          { label: 'Pending', color: '#8D98A8' },
        ].map((l) => (
          <span key={l.label} className="inline-flex items-center gap-2">
            <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: l.color }} />
            {l.label}
          </span>
        ))}
      </div>

      {loadingDetail || !detail ? (
        <LoadingState label="Rendering workflow steps…" />
      ) : (
        <div className="space-y-5">
          {/* Request summary bar */}
          <div className="wl-card p-4 lg:px-5 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
            <div className="flex items-start gap-3">
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-wl-panel text-[#0F2340]">
                <GitBranch className="h-5 w-5" />
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-2.5">
                  <span className="font-mono text-[13px] font-bold text-[#0F2340]">{detail.workflow.id}</span>
                  <span className="text-[16px] font-bold text-[#0F2340]">{detail.request?.subject}</span>
                  <StatusBadge status={detail.workflow.status} />
                </div>
                <p className="mt-0.5 text-[13px] text-wl-muted">{detail.workflow.summary}</p>
              </div>
            </div>
            <div className="flex flex-wrap gap-5 text-[13px] shrink-0">
              <div><span className="text-wl-subtle">Dept:</span> <strong className="text-[#0F2340]">{detail.request?.department_name}</strong></div>
              <div><span className="text-wl-subtle">Amount:</span> <strong className="text-[#0F2340] tabular-nums">{formatINR(detail.request?.total_amount_inr)}</strong></div>
              <div><span className="text-wl-subtle">SLA:</span> <strong className="text-[#0F2340]">{detail.workflow.sla_days_per_step} wd/step</strong></div>
            </div>
          </div>

          {/* React Flow Canvas + Node Detail Drawer */}
          <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
            <div className="xl:col-span-8 wl-card overflow-hidden h-[560px] bg-[#FAF6EE]">
              <ReactFlow
                nodes={nodes}
                edges={edges}
                nodeTypes={nodeTypes}
                fitView
                fitViewOptions={{ padding: 0.2 }}
                nodesDraggable={false}
                onNodeClick={(_, node) => {
                  const found = detail.steps.find((s) => s.id === node.id)
                  setActiveStep(found || null)
                }}
              >
                <Background color="#DCD1BD" gap={24} size={1.2} />
                <Controls showInteractive={false} />
              </ReactFlow>
            </div>

            <div className="xl:col-span-4 space-y-4">
              {activeStep ? (
                <div className="wl-card p-5 space-y-4">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="font-mono text-[11px] font-semibold text-wl-subtle">
                        Step {activeStep.step_order} · {activeStep.id}
                      </div>
                      <h3 className="text-[17px] font-bold text-[#0F2340] mt-0.5">{activeStep.step_name}</h3>
                    </div>
                    <button onClick={() => setActiveStep(null)} className="text-wl-subtle hover:text-[#0F2340]">
                      <X className="h-4 w-4" />
                    </button>
                  </div>
                  <StatusBadge status={activeStep.status} />
                  <div className="space-y-2.5 text-[13px] pt-1">
                    <div className="flex items-center gap-2 text-wl-muted">
                      <User className="h-4 w-4 text-[#0F2340] shrink-0" />
                      <span>Owner: <strong className="text-[#0F2340]">{activeStep.assigned_employee_name || 'System'}</strong> ({activeStep.department_name})</span>
                    </div>
                    <div className="flex items-center gap-2 text-wl-muted">
                      <ShieldCheck className="h-4 w-4 text-wl-violet shrink-0" />
                      <span>Policy: <strong className="font-mono text-[#0F2340]">{activeStep.policy_ref || '—'}</strong></span>
                    </div>
                    <div className="flex items-center gap-2 text-wl-muted">
                      <Clock className="h-4 w-4 text-wl-gold shrink-0" />
                      <span>Started: {formatDateTime(activeStep.work_started_at || activeStep.created_at)}</span>
                    </div>
                    {activeStep.completed_at && (
                      <div className="text-wl-muted pl-6">Completed: {formatDateTime(activeStep.completed_at)}</div>
                    )}
                    {activeStep.deadline_at && (
                      <div className="text-wl-warning font-medium pl-6">Due: {formatDateTime(activeStep.deadline_at)}</div>
                    )}
                    <div className="wl-panel p-3.5">
                      <div className="text-[11px] font-bold uppercase tracking-wider text-wl-subtle mb-1">Required Action</div>
                      <p className="text-[#132642] leading-relaxed">{activeStep.required_action}</p>
                    </div>
                    {activeStep.reason_for_waiting && (
                      <div className="rounded-lg border border-[#E8CFA0] bg-[#FCF3E3] p-3.5">
                        <div className="text-[11px] font-bold uppercase tracking-wider text-[#9A6312] mb-1">Why It Is Waiting</div>
                        <p className="text-[#5C3A08] leading-relaxed">{activeStep.reason_for_waiting}</p>
                      </div>
                    )}
                    {activeStep.notes && (
                      <div className="rounded-lg border border-[#B4DEC9] bg-[#E6F5EE] p-3.5">
                        <div className="text-[11px] font-bold uppercase tracking-wider text-[#1B7A54] mb-1">Resolution Note</div>
                        <p className="text-[#124E36] leading-relaxed">{activeStep.notes}</p>
                      </div>
                    )}
                  </div>
                </div>
              ) : (
                <EmptyState
                  title="Select a workflow step"
                  description="Click any box in the diagram to see its owner, policy rule, and status details."
                />
              )}

              {/* Activity Timeline */}
              <div className="wl-card p-5">
                <h3 className="text-[12px] font-bold uppercase tracking-wider text-wl-subtle mb-3">
                  Activity Log
                </h3>
                <div className="space-y-3 max-h-[210px] overflow-y-auto pr-1">
                  {detail.timeline.map((ev) => (
                    <div key={ev.event_uid} className="border-l-2 border-wl-border pl-3">
                      <div className="text-[13px] font-semibold text-[#0F2340] capitalize">{ev.action.replace(/_/g, ' ')}</div>
                      <div className="text-[11px] text-wl-subtle">{ev.actor_name} · {formatDateTime(ev.timestamp)}</div>
                      <div className="mt-0.5 text-[12px] text-wl-muted">{ev.reason}</div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
