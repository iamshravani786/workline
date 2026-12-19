import React from 'react'

const STYLES: Record<string, string> = {
  completed: 'bg-[#E6F5EE] text-[#1B7A54] border-[#B4DEC9]',
  passed: 'bg-[#E6F5EE] text-[#1B7A54] border-[#B4DEC9]',
  approved: 'bg-[#E6F5EE] text-[#1B7A54] border-[#B4DEC9]',
  answered: 'bg-[#E6F5EE] text-[#1B7A54] border-[#B4DEC9]',
  released: 'bg-[#E6F5EE] text-[#1B7A54] border-[#B4DEC9]',
  success: 'bg-[#E6F5EE] text-[#1B7A54] border-[#B4DEC9]',
  sent: 'bg-[#E6F5EE] text-[#1B7A54] border-[#B4DEC9]',

  in_progress: 'bg-[#E8F0FA] text-[#1D4E89] border-[#B8CEE8]',
  ready: 'bg-[#E8F0FA] text-[#1D4E89] border-[#B8CEE8]',
  ready_for_po: 'bg-[#E8F0FA] text-[#1D4E89] border-[#B8CEE8]',
  active: 'bg-[#E8F0FA] text-[#1D4E89] border-[#B8CEE8]',

  waiting: 'bg-[#FCF3E3] text-[#9A6312] border-[#E8CFA0]',
  waiting_approval: 'bg-[#FCF3E3] text-[#9A6312] border-[#E8CFA0]',
  pending: 'bg-[#EFEBE3] text-[#4B5E7A] border-[#D6CCBC]',
  pending_onboarding: 'bg-[#FCF3E3] text-[#9A6312] border-[#E8CFA0]',
  clarification_required: 'bg-[#FCF3E3] text-[#9A6312] border-[#E8CFA0]',
  'requires clarification': 'bg-[#FCF3E3] text-[#9A6312] border-[#E8CFA0]',
  'requires human approval': 'bg-[#EFEBF7] text-[#5A4A8A] border-[#CFC4E6]',
  on_hold: 'bg-[#FCF3E3] text-[#9A6312] border-[#E8CFA0]',
  draft: 'bg-[#EFEBE3] text-[#4B5E7A] border-[#D6CCBC]',
  info_requested: 'bg-[#FCF3E3] text-[#9A6312] border-[#E8CFA0]',

  blocked: 'bg-[#FCEBEC] text-[#A6323B] border-[#E8B8BC]',
  escalated: 'bg-[#EFEBF7] text-[#5A4A8A] border-[#CFC4E6]',
  rejected: 'bg-[#FCEBEC] text-[#A6323B] border-[#E8B8BC]',
  failed: 'bg-[#FCEBEC] text-[#A6323B] border-[#E8B8BC]',
  blacklisted: 'bg-[#FCEBEC] text-[#A6323B] border-[#E8B8BC]',
  urgent: 'bg-[#FCEBEC] text-[#A6323B] border-[#E8B8BC]',

  'not applicable': 'bg-[#EFEBE3] text-[#6E7C8F] border-[#DFD5C5]',
  skipped: 'bg-[#EFEBE3] text-[#6E7C8F] border-[#DFD5C5]',
}

export const StatusBadge: React.FC<{ status: string; label?: string; className?: string }> = ({
  status,
  label,
  className = '',
}) => {
  const key = status.toLowerCase()
  const style = STYLES[key] || 'bg-[#EFEBE3] text-[#4B5E7A] border-[#D6CCBC]'
  const text = label || status.replace(/_/g, ' ')
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold capitalize whitespace-nowrap ${style} ${className}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current" />
      {text}
    </span>
  )
}
