import React, { useState } from 'react'
import { AlertCircle, ArrowRight, CheckCircle2, FileText, Info, Send } from 'lucide-react'
import { apiFetch, formatINR } from '../api'
import { useAuth } from '../context/AuthContext'
import { BusinessRequest } from '../types'

interface ExtractedPreview {
  extraction_engine: string
  sender_id: string | null
  sender_name: string
  department_name: string
  category: string
  item_description: string | null
  quantity: number | null
  unit_price_inr: number | null
  total_amount_inr: number | null
  vendor_id: string | null
  vendor_name: string | null
  is_new_vendor: boolean
  quote_count: number | null
  required_quote_count: number | null
  quotes_attached: boolean
  urgency: string
  urgency_reason: string | null
  required_date: string | null
  stores_employee_or_customer_data: boolean
  has_gst_doc: boolean
  has_pan_doc: boolean
  has_bank_proof: boolean
  justification: string | null
  missing_fields: string[]
  policy_answer: string | null
}

interface Props {
  onSubmitted: (requestId: string) => void
}

const SAMPLE_PROMPTS = [
  {
    label: 'New Vendor Example',
    subject: '',
    body: 'We need 20 SSD for the HR department.\nTotal cost is 70000.\nVendor is Susheela Kumai.',
  },
  {
    label: 'Blacklisted Vendor',
    subject: '20 SSDs for Engineering',
    body: 'Hello, we need 20 SSDs for the Engineering department. The estimated total is ₹60,000. We would like to purchase them from Apex IT Traders. Please arrange this as soon as possible.',
  },
  {
    label: 'Policy Question',
    subject: 'Keyboard purchase limit',
    body: 'What is the limit for buying a keyboard without approval?',
  },
]

export const CreateRequest: React.FC<Props> = ({ onSubmitted }) => {
  const { users, currentUser } = useAuth()
  const [mode, setMode] = useState<'natural' | 'structured'>('natural')
  const [senderId, setSenderId] = useState(currentUser?.id || 'E01')
  const [subject, setSubject] = useState('')
  const [body, setBody] = useState('')

  const [extracting, setExtracting] = useState(false)
  const [preview, setPreview] = useState<ExtractedPreview | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [createdReq, setCreatedReq] = useState<BusinessRequest | null>(null)

  const [form, setForm] = useState({
    category: 'procurement',
    department_name: currentUser?.department_name || 'Engineering',
    vendor_name: '',
    item_description: '',
    quantity: '',
    unit_price_inr: '',
    total_amount_inr: '',
    quote_count: '',
    quotes_attached: false,
    single_source_reason: '',
    urgency: 'normal',
    urgency_reason: '',
    required_date: '',
    stores_employee_or_customer_data: false,
    has_gst_doc: false,
    has_pan_doc: false,
    has_bank_proof: false,
    justification: '',
  })

  // Compute policy-required quotes strictly separate from requester-submitted quote_count
  const amountNum = form.total_amount_inr ? Number(form.total_amount_inr) : null
  const policyRequiredQuotes =
    form.category === 'policy_enquiry' || form.category === 'vendor_onboarding' || amountNum === null
      ? null
      : amountNum === 50000
      ? 'clarify'
      : amountNum > 200000
      ? 3
      : amountNum > 50000
      ? 2
      : 0

  const submittedQuotesNum = form.quote_count.trim() !== '' ? Number(form.quote_count) : null
  const liveMissingFields: string[] = []
  if (['procurement', 'software_subscription', 'maintenance', 'hr_request'].includes(form.category)) {
    if (amountNum === null) liveMissingFields.push('Total Amount (INR)')
    if (!form.vendor_name.trim()) liveMissingFields.push('Vendor Name')
    if (policyRequiredQuotes === 'clarify') {
      liveMissingFields.push('Quote Rule Clarification (exact ₹50,000 boundary under P-02)')
    } else if (
      typeof policyRequiredQuotes === 'number' &&
      policyRequiredQuotes > 0 &&
      (submittedQuotesNum === null || submittedQuotesNum < policyRequiredQuotes) &&
      !form.single_source_reason.trim()
    ) {
      liveMissingFields.push(`Written Quotes (${policyRequiredQuotes} required by P-02)`)
    }
  } else if (form.category === 'vendor_onboarding') {
    if (!form.vendor_name.trim()) liveMissingFields.push('Vendor Name')
    if (!form.has_gst_doc) liveMissingFields.push('GST Certificate')
    if (!form.has_pan_doc) liveMissingFields.push('PAN Document')
    if (!form.has_bank_proof) liveMissingFields.push('Bank Proof')
  }

  const runExtraction = async () => {
    if (!body.trim()) {
      setError('Please write your request before extracting details.')
      return
    }
    setExtracting(true)
    setError(null)
    setCreatedReq(null)
    try {
      const ext = await apiFetch<ExtractedPreview>('/api/requests/extract', {
        method: 'POST',
        body: JSON.stringify({ sender_id: senderId, subject, body }),
      })
      setPreview(ext)
      setForm((prev) => ({
        ...prev,
        category: ext.category || prev.category,
        department_name:
          ext.department_name && ext.department_name !== 'Unknown'
            ? ext.department_name
            : prev.department_name,
        // Map backend vendor_name directly into form.vendor_name
        vendor_name: ext.vendor_name ?? '',
        item_description: ext.item_description ?? (subject || prev.item_description),
        quantity: ext.quantity !== null && ext.quantity !== undefined ? String(ext.quantity) : '',
        unit_price_inr:
          ext.unit_price_inr !== null && ext.unit_price_inr !== undefined
            ? String(ext.unit_price_inr)
            : '',
        total_amount_inr:
          ext.total_amount_inr !== null && ext.total_amount_inr !== undefined
            ? String(ext.total_amount_inr)
            : '',
        // IMPORTANT: Keep Written Quote Count empty unless the requester explicitly submitted a count.
        // Never auto-populate with required_quote_count!
        quote_count:
          ext.quote_count !== null && ext.quote_count !== undefined ? String(ext.quote_count) : '',
        quotes_attached: Boolean(ext.quotes_attached),
        single_source_reason: '',
        urgency: ext.urgency || 'normal',
        urgency_reason: ext.urgency_reason ?? '',
        required_date: ext.required_date ?? '',
        stores_employee_or_customer_data: Boolean(ext.stores_employee_or_customer_data),
        has_gst_doc: Boolean(ext.has_gst_doc),
        has_pan_doc: Boolean(ext.has_pan_doc),
        has_bank_proof: Boolean(ext.has_bank_proof),
        justification: ext.justification ?? '',
      }))
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setExtracting(false)
    }
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setSubmitting(true)
    setError(null)
    try {
      const payload = {
        sender_id: senderId,
        subject: subject.trim() || form.item_description.trim() || 'Business Request',
        body: body.trim() || `${form.item_description} — ${form.justification}`,
        category: form.category,
        department_name: form.department_name,
        vendor_name: form.vendor_name.trim() || null,
        item_description: form.item_description.trim() || null,
        quantity: form.quantity ? Number(form.quantity) : null,
        unit_price_inr: form.unit_price_inr ? Number(form.unit_price_inr) : null,
        total_amount_inr: form.total_amount_inr ? Number(form.total_amount_inr) : null,
        quote_count: form.quote_count.trim() !== '' ? Number(form.quote_count) : null,
        quotes_attached: form.quotes_attached,
        single_source_reason: form.single_source_reason.trim() || null,
        urgency: form.urgency,
        urgency_reason: form.urgency_reason.trim() || null,
        required_date: form.required_date.trim() || null,
        stores_employee_or_customer_data: form.stores_employee_or_customer_data,
        has_gst_doc: form.has_gst_doc,
        has_pan_doc: form.has_pan_doc,
        has_bank_proof: form.has_bank_proof,
        justification: form.justification.trim() || null,
        auto_process: true,
      }
      const created = await apiFetch<BusinessRequest>('/api/requests', {
        method: 'POST',
        body: JSON.stringify(payload),
      })
      setCreatedReq(created)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="wl-page-title">What do you need to get done?</h1>
          <p className="wl-page-subtitle">
            Write your request in plain English, review the extracted fields on the right, and submit. Missing details are never guessed.
          </p>
        </div>
        <div className="inline-flex shrink-0 rounded-lg border border-wl-border bg-[#FFFDF9] p-1">
          <button
            onClick={() => setMode('natural')}
            className={`rounded-md px-3.5 py-2 text-[13px] font-semibold transition ${
              mode === 'natural'
                ? 'bg-[#0F2340] text-[#F6F1E7]'
                : 'text-wl-muted hover:text-wl-text'
            }`}
          >
            Plain-Text Input
          </button>
          <button
            onClick={() => setMode('structured')}
            className={`rounded-md px-3.5 py-2 text-[13px] font-semibold transition ${
              mode === 'structured'
                ? 'bg-[#0F2340] text-[#F6F1E7]'
                : 'text-wl-muted hover:text-wl-text'
            }`}
          >
            Form Only
          </button>
        </div>
      </div>

      {/* Created confirmation */}
      {createdReq && (
        <div className="wl-card border-[#B4DEC9] bg-[#E6F5EE] p-5 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-3">
            <CheckCircle2 className="mt-0.5 h-5 w-5 text-[#1B7A54] shrink-0" />
            <div>
              <h3 className="text-[15px] font-bold text-[#0F2340]">
                Request {createdReq.id} submitted — status: {createdReq.status.replace(/_/g, ' ')}
              </h3>
              <p className="mt-0.5 text-[13px] text-[#334A69]">
                Policies P-01 to P-10 were checked and a workflow was created automatically.
              </p>
              {createdReq.policy_answer && (
                <div className="mt-3 rounded-lg bg-[#FFFDF9] p-3.5 text-[13px] text-wl-text whitespace-pre-line border border-wl-border">
                  {createdReq.policy_answer}
                </div>
              )}
            </div>
          </div>
          <button
            onClick={() => onSubmitted(createdReq.id)}
            className="inline-flex shrink-0 items-center gap-2 rounded-lg bg-[#1B7A54] px-4 py-2.5 text-[13px] font-semibold text-[#FFFDF9] hover:brightness-110"
          >
            View Decision History
            <ArrowRight className="h-4 w-4" />
          </button>
        </div>
      )}

      {error && (
        <div className="flex items-center gap-2.5 rounded-lg border border-[#E8B8BC] bg-[#FCEBEC] p-3.5 text-[13px] font-medium text-[#A6323B]">
          <AlertCircle className="h-4 w-4 shrink-0" />
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        {/* Left: Step 1 — Describe Request */}
        <div className="xl:col-span-5 space-y-4">
          <div className="wl-card p-6 space-y-5">
            <div className="border-b border-wl-border pb-3">
              <div className="text-[11px] font-bold uppercase tracking-wider text-wl-gold">Step 1</div>
              <h2 className="wl-section-title mt-0.5">Write Your Request</h2>
            </div>

            <div>
              <label className="wl-label">Who is asking?</label>
              <select
                value={senderId}
                onChange={(e) => {
                  const id = e.target.value
                  setSenderId(id)
                  const u = users.find((x) => x.id === id)
                  if (u) setForm((f) => ({ ...f, department_name: u.department_name }))
                }}
                className="wl-input"
              >
                {users.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.name} ({u.department_name} · {u.role})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="wl-label">Subject (optional)</label>
              <input
                value={subject}
                onChange={(e) => setSubject(e.target.value)}
                placeholder="e.g., 20 SSD for HR"
                className="wl-input"
              />
            </div>

            <div>
              <label className="wl-label">
                {mode === 'natural' ? 'Request Message' : 'Notes / Context'}
              </label>
              <textarea
                rows={6}
                value={body}
                onChange={(e) => setBody(e.target.value)}
                placeholder={'We need 20 SSD for the HR department.\nTotal cost is 70000.\nVendor is Susheela Kumai.'}
                className="wl-input leading-relaxed"
              />
            </div>

            {/* Quick Examples */}
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[12px] font-medium text-wl-subtle">Try an example:</span>
              {SAMPLE_PROMPTS.map((sp) => (
                <button
                  key={sp.label}
                  type="button"
                  onClick={() => {
                    setSubject(sp.subject)
                    setBody(sp.body)
                    setPreview(null)
                  }}
                  className="rounded-md border border-wl-border bg-wl-panel px-2.5 py-1 text-[12px] font-medium text-wl-text hover:border-[#0F2340]"
                >
                  {sp.label}
                </button>
              ))}
            </div>

            {mode === 'natural' && (
              <button
                type="button"
                onClick={runExtraction}
                disabled={extracting}
                className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-[#0F2340] px-4 py-3 text-[14px] font-semibold text-[#F6F1E7] shadow-sm transition hover:bg-[#1B365D] disabled:opacity-60"
              >
                <FileText className="h-4 w-4" />
                {extracting ? 'Extracting Details…' : 'Extract Details to Review Form'}
              </button>
            )}
          </div>

          {preview?.policy_answer && (
            <div className="wl-card border-[#B4DEC9] bg-[#E6F5EE] p-5">
              <div className="text-[14px] font-bold text-[#1B7A54] mb-1.5">Direct Policy Answer</div>
              <div className="text-[13px] text-wl-text whitespace-pre-line leading-relaxed">{preview.policy_answer}</div>
            </div>
          )}
        </div>

        {/* Right: Step 2 — Review & Confirm */}
        <form onSubmit={handleSubmit} className="xl:col-span-7 wl-card p-6 space-y-5">
          <div className="flex flex-wrap items-start justify-between gap-2 border-b border-wl-border pb-3">
            <div>
              <div className="text-[11px] font-bold uppercase tracking-wider text-wl-gold">Step 2</div>
              <h2 className="wl-section-title mt-0.5">
                {preview ? 'Review & Edit Extracted Details' : 'Request Details'}
              </h2>
            </div>
            {preview && (
              <span className="rounded-full border border-wl-border bg-wl-panel px-3 py-1 text-[11px] font-semibold text-[#0F2340]">
                {preview.extraction_engine.replace(/_/g, ' ')}
              </span>
            )}
          </div>

          {/* Clarification banner — reflects live form values */}
          {preview && liveMissingFields.length > 0 && (
            <div className="flex items-start gap-2.5 rounded-lg border border-[#E8CFA0] bg-[#FCF3E3] p-3.5 text-[13px] text-[#7D4F0C]">
              <Info className="h-4 w-4 shrink-0 mt-0.5 text-[#9A6312]" />
              <div>
                <strong>Needs clarification:</strong> {liveMissingFields.join(' • ')}
              </div>
            </div>
          )}

          {/* New vendor notice (distinct from missing vendor name!) */}
          {preview?.vendor_name && preview.is_new_vendor && (
            <div className="flex items-start gap-2.5 rounded-lg border border-[#B8CEE8] bg-[#E8F0FA] p-3.5 text-[13px] text-[#142D52]">
              <Info className="h-4 w-4 shrink-0 mt-0.5 text-[#1D4E89]" />
              <div>
                <strong>{preview.vendor_name}</strong> is not yet in the approved vendor list. Under Policy <strong>P-03</strong>, onboarding (GST, PAN, bank proof, Procurement &amp; Finance approval) is required before ordering.
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="wl-label">Category</label>
              <select
                value={form.category}
                onChange={(e) => setForm({ ...form, category: e.target.value })}
                className="wl-input"
              >
                <option value="procurement">Procurement</option>
                <option value="vendor_onboarding">Vendor Onboarding</option>
                <option value="software_subscription">Software Subscription</option>
                <option value="maintenance">Maintenance</option>
                <option value="hr_request">HR Request</option>
                <option value="policy_enquiry">Policy Enquiry</option>
              </select>
            </div>
            <div>
              <label className="wl-label">Department</label>
              <select
                value={form.department_name}
                onChange={(e) => setForm({ ...form, department_name: e.target.value })}
                className="wl-input"
              >
                {['Engineering', 'IT', 'Finance', 'Procurement', 'HR', 'Operations', 'Admin'].map((d) => (
                  <option key={d} value={d}>{d}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="wl-label">Vendor</label>
              <input
                value={form.vendor_name}
                onChange={(e) => setForm({ ...form, vendor_name: e.target.value })}
                placeholder="Enter vendor or supplier name"
                className="wl-input"
              />
            </div>
            <div>
              <label className="wl-label">Item Description</label>
              <input
                value={form.item_description}
                onChange={(e) => setForm({ ...form, item_description: e.target.value })}
                placeholder="e.g., 20 SSD"
                className="wl-input"
              />
            </div>
            <div>
              <label className="wl-label">Quantity</label>
              <input
                type="number"
                value={form.quantity}
                onChange={(e) => setForm({ ...form, quantity: e.target.value })}
                placeholder="e.g., 20"
                className="wl-input"
              />
            </div>
            <div>
              <label className="wl-label">
                Total Estimated Amount (INR){' '}
                {amountNum !== null && !Number.isNaN(amountNum) && (
                  <span className="text-[#0F2340] font-bold">· {formatINR(amountNum)}</span>
                )}
              </label>
              <input
                type="number"
                value={form.total_amount_inr}
                onChange={(e) => setForm({ ...form, total_amount_inr: e.target.value })}
                placeholder="e.g., 70000"
                className="wl-input"
              />
            </div>
            <div>
              <label className="wl-label">Written Quotes Submitted</label>
              <input
                type="number"
                min={0}
                value={form.quote_count}
                onChange={(e) => setForm({ ...form, quote_count: e.target.value })}
                placeholder="Leave blank if not received yet"
                className="wl-input"
              />
              {policyRequiredQuotes !== null && (
                <p className="mt-1 text-[11px] font-medium text-[#4B5E7A]">
                  {policyRequiredQuotes === 'clarify'
                    ? 'Policy P-02: Exact ₹50,000 requires Procurement clarification.'
                    : policyRequiredQuotes === 0
                    ? 'Policy P-02: No written quotes required below ₹50,000.'
                    : `Policy P-02 requires ${policyRequiredQuotes} written quotes. Enter how many you actually have.`}
                </p>
              )}
            </div>
            <div>
              <label className="wl-label">Required Date</label>
              <input
                value={form.required_date}
                onChange={(e) => setForm({ ...form, required_date: e.target.value })}
                placeholder="Optional (e.g., 2026-12-15)"
                className="wl-input"
              />
            </div>
            <div>
              <label className="wl-label">Urgency</label>
              <select
                value={form.urgency}
                onChange={(e) => setForm({ ...form, urgency: e.target.value })}
                className="wl-input"
              >
                <option value="normal">Normal (2 working days / step)</option>
                <option value="urgent">Urgent (1 working day with reason)</option>
              </select>
            </div>
            <div>
              <label className="wl-label">Urgency Reason (if Urgent)</label>
              <input
                value={form.urgency_reason}
                onChange={(e) => setForm({ ...form, urgency_reason: e.target.value })}
                placeholder="e.g., Packing line is down"
                className="wl-input"
              />
            </div>
          </div>

          <div className="flex flex-wrap gap-5 pt-1 text-[13px] text-wl-text">
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={form.stores_employee_or_customer_data}
                onChange={(e) => setForm({ ...form, stores_employee_or_customer_data: e.target.checked })}
                className="h-4 w-4 rounded accent-[#0F2340]"
              />
              Stores employee or customer data (IT security review)
            </label>
            {form.category === 'vendor_onboarding' && (
              <>
                <label className="inline-flex items-center gap-2"><input type="checkbox" checked={form.has_gst_doc} onChange={(e) => setForm({ ...form, has_gst_doc: e.target.checked })} className="h-4 w-4 accent-[#0F2340]" /> GST Certificate</label>
                <label className="inline-flex items-center gap-2"><input type="checkbox" checked={form.has_pan_doc} onChange={(e) => setForm({ ...form, has_pan_doc: e.target.checked })} className="h-4 w-4 accent-[#0F2340]" /> PAN</label>
                <label className="inline-flex items-center gap-2"><input type="checkbox" checked={form.has_bank_proof} onChange={(e) => setForm({ ...form, has_bank_proof: e.target.checked })} className="h-4 w-4 accent-[#0F2340]" /> Bank Proof</label>
              </>
            )}
          </div>

          <div>
            <label className="wl-label">Single-Source Reason (only if fewer quotes than required)</label>
            <input
              value={form.single_source_reason}
              onChange={(e) => setForm({ ...form, single_source_reason: e.target.value })}
              placeholder="Optional — needs Procurement Head approval (P-02)"
              className="wl-input"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-[#1B7A54] px-4 py-3 text-[14px] font-semibold text-[#FFFDF9] shadow-sm transition hover:brightness-110 disabled:opacity-60"
          >
            <Send className="h-4 w-4" />
            {submitting ? 'Submitting & Checking Policies…' : 'Submit Request & Start Workflow'}
          </button>
        </form>
      </div>
    </div>
  )
}
