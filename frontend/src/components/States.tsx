import React from 'react'
import { AlertTriangle, Inbox, Loader2, RefreshCw } from 'lucide-react'

export const LoadingState: React.FC<{ label?: string }> = ({ label = 'Loading…' }) => (
  <div className="wl-card flex flex-col items-center justify-center gap-3 p-12 text-wl-muted">
    <Loader2 className="h-6 w-6 animate-spin text-wl-navy" />
    <p className="text-sm font-medium">{label}</p>
  </div>
)

export const ErrorState: React.FC<{ message: string; onRetry?: () => void }> = ({ message, onRetry }) => (
  <div className="wl-card flex flex-col items-center justify-center gap-3 border-[#E8B8BC] bg-[#FCEBEC] p-8 text-center">
    <AlertTriangle className="h-6 w-6 text-wl-danger" />
    <p className="text-sm font-semibold text-wl-text">{message}</p>
    {onRetry && (
      <button
        onClick={onRetry}
        className="inline-flex items-center gap-2 rounded-lg border border-wl-border bg-[#FFFDF9] px-3.5 py-1.5 text-xs font-semibold text-wl-text hover:bg-wl-panel"
      >
        <RefreshCw className="h-3.5 w-3.5" />
        Try Again
      </button>
    )}
  </div>
)

export const EmptyState: React.FC<{ title: string; description: string; action?: React.ReactNode }> = ({
  title,
  description,
  action,
}) => (
  <div className="wl-card flex flex-col items-center justify-center gap-2 p-10 text-center">
    <div className="mb-1 flex h-10 w-10 items-center justify-center rounded-full bg-wl-panel text-wl-navy">
      <Inbox className="h-5 w-5" />
    </div>
    <h3 className="text-sm font-semibold text-wl-text">{title}</h3>
    <p className="max-w-md text-xs text-wl-muted">{description}</p>
    {action && <div className="mt-3">{action}</div>}
  </div>
)
