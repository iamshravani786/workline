export interface Employee {
  id: string
  name: string
  email: string
  department_name: string
  role: string
  reports_to: string | null
  reports_to_name: string | null
  on_leave_from: string | null
  on_leave_to: string | null
  delegate_id: string | null
  delegate_name: string | null
  is_demo: boolean
}

export interface PolicyCheck {
  policy_id: string
  policy_code: string
  policy_name: string
  result: string
  evidence: string
  reason: string
  required_action: string
  responsible_person: string
  timestamp?: string
}

export interface BusinessRequest {
  id: string
  received_at: string | null
  sender_name: string
  sender_id: string | null
  department_name: string
  subject: string
  body: string
  category: string
  status: string
  vendor_id: string | null
  vendor_name: string | null
  item_description: string | null
  quantity: number | null
  unit_price_inr: number | null
  total_amount_inr: number | null
  quote_count: number | null
  quotes_attached: boolean
  single_source_reason: string | null
  urgency: string
  urgency_reason: string | null
  required_date: string | null
  stores_employee_or_customer_data: boolean
  has_gst_doc: boolean
  has_pan_doc: boolean
  has_bank_proof: boolean
  justification: string | null
  policy_answer: string | null
  duplicate_of_id: string | null
  related_request_ids: string[]
  split_group_amount_inr: number | null
  is_clarification_needed: boolean
  clarification_note: string | null
  missing_fields: string[]
  processed_at: string | null
  policy_checks?: PolicyCheck[]
  purchase_order?: PurchaseOrder | null
}

export interface PurchaseOrder {
  po_number: string
  vendor_name: string
  amount_inr: number
  status: string
  approved_by_ids: string[]
  released_by_id?: string | null
  released_by_name?: string | null
  released_at: string | null
}

export interface WorkflowSummary {
  id: string
  request_id: string
  subject: string
  sender_name: string
  department_name: string
  total_amount_inr: number | null
  vendor_name: string | null
  workflow_type: string
  status: string
  request_status: string | null
  is_urgent: boolean
  sla_days_per_step: number
  total_steps: number
  completed_steps: number
  summary: string | null
  started_at: string | null
  completed_at: string | null
}

export interface WorkflowStep {
  id: string
  step_order: number
  step_key: string
  step_name: string
  department_name: string
  assigned_employee_id: string | null
  assigned_employee_name: string | null
  responsible_type: string
  status: string
  depends_on: string[]
  policy_ref: string | null
  required_action: string
  reason_for_waiting: string | null
  notes?: string | null
  created_at: string | null
  became_ready_at: string | null
  work_started_at: string | null
  deadline_at: string | null
  completed_at: string | null
}

export interface ApprovalItem {
  id: string
  request_id: string
  subject: string
  sender_name: string
  department_name: string
  vendor_name: string | null
  total_amount_inr: number | null
  request_status: string | null
  sequence_order: number
  approval_type: string
  original_approver_id: string | null
  original_approver_name: string | null
  assigned_approver_id: string | null
  assigned_approver_name: string | null
  delegated_from_name: string | null
  escalated_from_name: string | null
  status: string
  policy_ref: string
  reason_required: string
  decision_reason: string | null
  decided_by_name: string | null
  decided_at: string | null
  deadline_at: string | null
  is_human_required: boolean
  is_escalated: boolean
}

export interface VendorItem {
  id: string
  name: string
  category: string
  status: string
  note: string | null
  gst_certificate: boolean
  pan_document: boolean
  bank_proof: boolean
  procurement_approved_by: string | null
  finance_approved_by: string | null
  related_request_count: number
  related_requests?: Array<{
    id: string
    subject: string
    sender_name: string
    department_name: string
    total_amount_inr: number | null
    status: string
    received_at: string | null
  }>
}

export interface AuditEventItem {
  id: number
  event_uid: string
  request_id: string | null
  timestamp: string | null
  actor_id: string | null
  actor_name: string
  actor_type: string
  department_name: string | null
  action: string
  policy_ref: string | null
  reason: string
  previous_status: string | null
  new_status: string | null
  execution_result: string | null
}

export interface ExecutionLogItem {
  id: number
  idempotency_key: string
  request_id: string | null
  tool: string
  endpoint: string
  payload: Record<string, unknown>
  response: Record<string, unknown> | null
  status: string
  error_message: string | null
  attempt_count: number
  executed_at: string | null
}
