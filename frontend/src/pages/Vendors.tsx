import React, { useEffect, useState } from 'react'
import { AlertCircle, CheckCircle2, FileCheck, Plus, ShieldCheck, Store } from 'lucide-react'
import { apiFetch, formatINR } from '../api'
import { EmptyState, ErrorState, LoadingState } from '../components/States'
import { StatusBadge } from '../components/StatusBadge'
import { useAuth } from '../context/AuthContext'
import { VendorItem } from '../types'

export const Vendors: React.FC<{ onOpenRequest: (rid: string) => void }> = ({ onOpenRequest }) => {
  const { currentUser } = useAuth()
  const [vendors, setVendors] = useState<VendorItem[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [detail, setDetail] = useState<VendorItem | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [feedback, setFeedback] = useState<{ type: 'ok' | 'err'; text: string } | null>(null)
  const [showNew, setShowNew] = useState(false)
  const [newVendor, setNewVendor] = useState({
    name: '',
    category: 'office',
    note: '',
    gst_certificate: false,
    pan_document: false,
    bank_proof: false,
  })

  const loadList = () => {
    setLoading(true)
    apiFetch<{ items: VendorItem[] }>('/api/vendors')
      .then((res) => {
        setVendors(res.items)
        if (!selectedId && res.items.length > 0) setSelectedId(res.items[0].id)
      })
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false))
  }

  useEffect(loadList, [])

  useEffect(() => {
    if (!selectedId) return
    setFeedback(null)
    apiFetch<VendorItem>(`/api/vendors/${selectedId}`)
      .then(setDetail)
      .catch(() => setDetail(null))
  }, [selectedId])

  const createVendor = async (e: React.FormEvent) => {
    e.preventDefault()
    setFeedback(null)
    try {
      const created = await apiFetch<VendorItem>('/api/vendors', {
        method: 'POST',
        body: JSON.stringify({ ...newVendor, requester_id: currentUser?.id }),
      })
      setShowNew(false)
      setNewVendor({ name: '', category: 'office', note: '', gst_certificate: false, pan_document: false, bank_proof: false })
      loadList()
      setSelectedId(created.id)
      setFeedback({ type: 'ok', text: `Created onboarding record for ${created.name} (status: pending_onboarding).` })
    } catch (err) {
      setFeedback({ type: 'err', text: (err as Error).message })
    }
  }

  const toggleDoc = async (field: 'gst_certificate' | 'pan_document' | 'bank_proof', val: boolean) => {
    if (!detail || !currentUser) return
    setFeedback(null)
    try {
      const updated = await apiFetch<VendorItem>(`/api/vendors/${detail.id}/documents`, {
        method: 'PATCH',
        body: JSON.stringify({ [field]: val, actor_id: currentUser.id }),
      })
      setDetail(updated)
      loadList()
    } catch (err) {
      setFeedback({ type: 'err', text: (err as Error).message })
    }
  }

  const approveStage = async (stage: 'procurement' | 'finance') => {
    if (!detail || !currentUser) return
    setFeedback(null)
    try {
      const updated = await apiFetch<VendorItem>(`/api/vendors/${detail.id}/approve`, {
        method: 'POST',
        body: JSON.stringify({ stage, actor_id: currentUser.id, reason: `${stage} approval recorded by ${currentUser.name}` }),
      })
      setDetail(updated)
      loadList()
      setFeedback({
        type: 'ok',
        text: updated.status === 'approved'
          ? `${updated.name} is now APPROVED after GST, PAN, bank proof, and dual Procurement + Finance approvals.`
          : `${stage} onboarding approval recorded by ${currentUser.name}.`,
      })
    } catch (err) {
      setFeedback({ type: 'err', text: (err as Error).message })
    }
  }

  if (loading) return <LoadingState label="Loading vendor directory…" />
  if (error) return <ErrorState message={error} onRetry={loadList} />

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="wl-page-title">Vendors</h1>
          <p className="wl-page-subtitle">
            Approved, blacklisted, and pending vendors. New vendors need GST, PAN, bank proof, and Procurement + Finance approval.
          </p>
        </div>
        <button
          onClick={() => setShowNew((s) => !s)}
          className="inline-flex items-center gap-1.5 rounded-lg bg-[#0F2340] px-4 py-2 text-xs font-semibold text-[#F6F1E7] hover:bg-[#1B365D]"
        >
          <Plus className="h-3.5 w-3.5" />
          New Vendor Onboarding
        </button>
      </div>

      {showNew && (
        <form onSubmit={createVendor} className="wl-card p-5 space-y-4">
          <h3 className="text-sm font-semibold text-wl-text">Initiate Vendor Onboarding (P-03)</h3>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <input
              required
              value={newVendor.name}
              onChange={(e) => setNewVendor({ ...newVendor, name: e.target.value })}
              placeholder="Vendor legal name"
              className="rounded-lg border border-wl-border bg-wl-panel px-3 py-2 text-xs text-wl-text"
            />
            <select
              value={newVendor.category}
              onChange={(e) => setNewVendor({ ...newVendor, category: e.target.value })}
              className="rounded-lg border border-wl-border bg-wl-panel px-3 py-2 text-xs text-wl-text"
            >
              <option value="office">Office</option>
              <option value="it_hardware">IT Hardware</option>
              <option value="furniture">Furniture</option>
              <option value="software">Software</option>
              <option value="maintenance">Maintenance</option>
              <option value="logistics">Logistics</option>
            </select>
            <input
              value={newVendor.note}
              onChange={(e) => setNewVendor({ ...newVendor, note: e.target.value })}
              placeholder="Notes / context"
              className="rounded-lg border border-wl-border bg-wl-panel px-3 py-2 text-xs text-wl-text"
            />
          </div>
          <div className="flex flex-wrap gap-5 text-xs text-wl-muted">
            <label className="inline-flex items-center gap-2"><input type="checkbox" checked={newVendor.gst_certificate} onChange={(e) => setNewVendor({ ...newVendor, gst_certificate: e.target.checked })} className="accent-[#0F2340]" /> GST Certificate</label>
            <label className="inline-flex items-center gap-2"><input type="checkbox" checked={newVendor.pan_document} onChange={(e) => setNewVendor({ ...newVendor, pan_document: e.target.checked })} className="accent-[#0F2340]" /> PAN Document</label>
            <label className="inline-flex items-center gap-2"><input type="checkbox" checked={newVendor.bank_proof} onChange={(e) => setNewVendor({ ...newVendor, bank_proof: e.target.checked })} className="accent-[#0F2340]" /> Bank Proof</label>
          </div>
          <div className="flex gap-2">
            <button type="submit" className="rounded-lg bg-[#1B7A54] px-4 py-2 text-xs font-semibold text-[#FFFDF9]">Create Pending Vendor</button>
            <button type="button" onClick={() => setShowNew(false)} className="rounded-lg border border-wl-border px-4 py-2 text-xs text-wl-muted">Cancel</button>
          </div>
        </form>
      )}

      {feedback && (
        <div className={`flex items-center gap-2 rounded-lg border p-3 text-xs ${
          feedback.type === 'ok' ? 'border-wl-success/40 bg-wl-success/10 text-wl-success' : 'border-wl-danger/40 bg-wl-danger/10 text-wl-danger'
        }`}>
          {feedback.type === 'ok' ? <CheckCircle2 className="h-4 w-4 shrink-0" /> : <AlertCircle className="h-4 w-4 shrink-0" />}
          {feedback.text}
        </div>
      )}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Directory */}
        <div className="lg:col-span-6 space-y-2">
          {vendors.map((v) => (
            <button
              key={v.id}
              onClick={() => setSelectedId(v.id)}
              className={`w-full rounded-xl border p-3.5 text-left transition flex items-center justify-between gap-3 ${
                selectedId === v.id ? 'border-wl-accent/60 bg-wl-panel' : 'border-wl-border bg-wl-secondary hover:bg-wl-panel/60'
              }`}
            >
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span className="font-mono text-xs font-bold text-wl-accent">{v.id}</span>
                  <span className="text-sm font-semibold text-wl-text truncate">{v.name}</span>
                </div>
                <div className="mt-0.5 text-[11px] text-wl-muted capitalize">
                  {v.category.replace(/_/g, ' ')} · {v.related_request_count} related request(s)
                  {v.note ? ` · ${v.note}` : ''}
                </div>
              </div>
              <StatusBadge status={v.status} />
            </button>
          ))}
        </div>

        {/* Detail */}
        <div className="lg:col-span-6">
          {!detail ? (
            <EmptyState title="Select a vendor" description="Inspect onboarding compliance, risk notes, and linked business requests." />
          ) : (
            <div className="wl-card p-5 space-y-5">
              <div className="flex items-start justify-between border-b border-wl-border pb-4">
                <div>
                  <div className="flex items-center gap-2">
                    <Store className="h-4 w-4 text-wl-accent" />
                    <span className="font-mono text-xs font-bold text-wl-accent">{detail.id}</span>
                    <StatusBadge status={detail.status} />
                  </div>
                  <h2 className="mt-1 font-display text-lg font-bold text-wl-text">{detail.name}</h2>
                  <p className="text-xs text-wl-muted capitalize">{detail.category.replace(/_/g, ' ')}</p>
                </div>
              </div>

              {detail.note && (
                <div className={`rounded-lg border p-3 text-xs ${
                  detail.status === 'blacklisted'
                    ? 'border-wl-danger/40 bg-wl-danger/10 text-wl-danger'
                    : 'border-wl-warning/30 bg-wl-warning/10 text-wl-warning'
                }`}>
                  <strong>Risk / Policy Note:</strong> {detail.note}
                </div>
              )}

              {/* Onboarding checklist */}
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-wl-subtle mb-2.5 flex items-center gap-1.5">
                  <FileCheck className="h-3.5 w-3.5 text-wl-accent" />
                  Onboarding Requirements (P-03)
                </h3>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                  {([
                    ['gst_certificate', 'GST Certificate'],
                    ['pan_document', 'PAN Document'],
                    ['bank_proof', 'Bank Proof'],
                  ] as const).map(([key, label]) => (
                    <label
                      key={key}
                      className={`wl-panel flex items-center justify-between gap-2 p-3 text-xs cursor-pointer ${
                        detail[key] ? 'border-wl-success/40' : 'border-wl-border'
                      }`}
                    >
                      <span className="text-wl-text">{label}</span>
                      <input
                        type="checkbox"
                        checked={detail[key]}
                        disabled={detail.status === 'blacklisted' || detail.status === 'approved'}
                        onChange={(e) => toggleDoc(key, e.target.checked)}
                        className="accent-[#1B7A54]"
                      />
                    </label>
                  ))}
                </div>
              </div>

              {/* Dual approvals */}
              {detail.status === 'pending_onboarding' && (
                <div className="space-y-3 border-t border-wl-border pt-4">
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-wl-violet">
                    <ShieldCheck className="h-4 w-4" />
                    Mandatory Dual Approval (Acting as {currentUser?.name}, {currentUser?.department_name})
                  </div>
                  <div className="flex flex-wrap gap-2.5">
                    <button
                      onClick={() => approveStage('procurement')}
                      disabled={Boolean(detail.procurement_approved_by)}
                      className="rounded-lg border border-wl-accent/40 bg-wl-accent/15 px-3.5 py-2 text-xs font-semibold text-wl-accent hover:bg-wl-accent/25 disabled:opacity-50"
                    >
                      {detail.procurement_approved_by ? `Procurement ✓ (${detail.procurement_approved_by})` : 'Grant Procurement Approval'}
                    </button>
                    <button
                      onClick={() => approveStage('finance')}
                      disabled={Boolean(detail.finance_approved_by)}
                      className="rounded-lg border border-wl-success/40 bg-wl-success/15 px-3.5 py-2 text-xs font-semibold text-wl-success hover:bg-wl-success/25 disabled:opacity-50"
                    >
                      {detail.finance_approved_by ? `Finance ✓ (${detail.finance_approved_by})` : 'Grant Finance Approval'}
                    </button>
                  </div>
                </div>
              )}

              {/* Related requests */}
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-wl-subtle mb-2">
                  Related Requests ({detail.related_requests?.length || 0})
                </h3>
                {!detail.related_requests || detail.related_requests.length === 0 ? (
                  <p className="text-xs text-wl-subtle">No requests reference this vendor yet.</p>
                ) : (
                  <div className="space-y-2">
                    {detail.related_requests.map((r) => (
                      <button
                        key={r.id}
                        onClick={() => onOpenRequest(r.id)}
                        className="wl-panel w-full flex items-center justify-between gap-2 p-2.5 text-left hover:border-wl-accent/40"
                      >
                        <div className="min-w-0">
                          <span className="font-mono text-xs font-bold text-wl-accent mr-2">{r.id}</span>
                          <span className="text-xs text-wl-text">{r.subject}</span>
                          <div className="text-[10px] text-wl-subtle">{r.sender_name} · {r.department_name}</div>
                        </div>
                        <div className="flex items-center gap-2 shrink-0">
                          <span className="text-xs font-medium tabular-nums text-wl-text">{formatINR(r.total_amount_inr)}</span>
                          <StatusBadge status={r.status} />
                        </div>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
