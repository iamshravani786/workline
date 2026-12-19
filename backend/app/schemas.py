from datetime import datetime
from typing import Optional, List, Any, Dict
from pydantic import BaseModel, Field


class ExtractRequestInput(BaseModel):
    sender_id: Optional[str] = None
    sender_name: Optional[str] = None
    department_name: Optional[str] = None
    subject: str = ""
    body: str


class CreateRequestInput(BaseModel):
    sender_id: str
    subject: str
    body: str
    category: Optional[str] = None
    department_name: Optional[str] = None
    vendor_name: Optional[str] = None
    item_description: Optional[str] = None
    quantity: Optional[int] = None
    unit_price_inr: Optional[float] = None
    total_amount_inr: Optional[float] = None
    quote_count: Optional[int] = None
    quotes_attached: bool = False
    single_source_reason: Optional[str] = None
    urgency: str = "normal"
    urgency_reason: Optional[str] = None
    required_date: Optional[str] = None
    stores_employee_or_customer_data: bool = False
    has_gst_doc: bool = False
    has_pan_doc: bool = False
    has_bank_proof: bool = False
    justification: Optional[str] = None
    received_at: Optional[str] = None
    auto_process: bool = True


class UpdateRequestInput(BaseModel):
    vendor_name: Optional[str] = None
    item_description: Optional[str] = None
    quantity: Optional[int] = None
    unit_price_inr: Optional[float] = None
    total_amount_inr: Optional[float] = None
    quote_count: Optional[int] = None
    quotes_attached: Optional[bool] = None
    single_source_reason: Optional[str] = None
    urgency: Optional[str] = None
    urgency_reason: Optional[str] = None
    required_date: Optional[str] = None
    stores_employee_or_customer_data: Optional[bool] = None
    has_gst_doc: Optional[bool] = None
    has_pan_doc: Optional[bool] = None
    has_bank_proof: Optional[bool] = None
    justification: Optional[str] = None
    reprocess: bool = False


class ApprovalDecisionInput(BaseModel):
    actor_id: Optional[str] = None
    decision: str = Field(..., pattern="^(approve|reject|request_info)$")
    reason: str = ""


class StepStatusUpdateInput(BaseModel):
    actor_id: Optional[str] = None
    status: str = Field(..., pattern="^(in_progress|completed|waiting|blocked)$")
    note: Optional[str] = None


class ReleasePOInput(BaseModel):
    actor_id: Optional[str] = None
    note: Optional[str] = None


class VendorOnboardInput(BaseModel):
    name: str
    category: str
    note: Optional[str] = None
    gst_certificate: bool = False
    pan_document: bool = False
    bank_proof: bool = False
    requester_id: Optional[str] = None


class VendorDocUpdateInput(BaseModel):
    gst_certificate: Optional[bool] = None
    pan_document: Optional[bool] = None
    bank_proof: Optional[bool] = None
    note: Optional[str] = None
    actor_id: Optional[str] = None


class VendorApproveInput(BaseModel):
    stage: str = Field(..., pattern="^(procurement|finance)$")
    actor_id: Optional[str] = None
    reason: str = ""


class WhatIfInput(BaseModel):
    stage_overrides: Dict[str, float] = Field(default_factory=dict)


class SettingsUpdateInput(BaseModel):
    mock_tools_mode: Optional[str] = None
    world_date: Optional[str] = None
    llm_provider: Optional[str] = None
