import React, { useState } from 'react'
import {
  LayoutDashboard,
  Inbox,
  FilePlus2,
  GitBranch,
  CheckSquare,
  Building2,
  Store,
  BarChart3,
  FileClock,
  Settings,
  PanelLeftClose,
  PanelLeftOpen,
  Menu,
  X,
  ShieldCheck,
} from 'lucide-react'
import { useAuth } from '../context/AuthContext'

export type NavKey =
  | 'overview'
  | 'inbox'
  | 'create'
  | 'workflows'
  | 'approvals'
  | 'desk'
  | 'vendors'
  | 'insights'
  | 'records'
  | 'settings'

interface NavItem {
  key: NavKey
  num: string
  label: string
  icon: React.FC<{ className?: string }>
}

const NAV_ITEMS: NavItem[] = [
  { key: 'overview', num: '01', label: 'Overview', icon: LayoutDashboard },
  { key: 'inbox', num: '02', label: 'Request Inbox', icon: Inbox },
  { key: 'create', num: '03', label: 'Create Request', icon: FilePlus2 },
  { key: 'workflows', num: '04', label: 'Workflow Centre', icon: GitBranch },
  { key: 'approvals', num: '05', label: 'Approvals', icon: CheckSquare },
  { key: 'desk', num: '06', label: 'Department Desk', icon: Building2 },
  { key: 'vendors', num: '07', label: 'Vendors', icon: Store },
  { key: 'insights', num: '08', label: 'Process Insights', icon: BarChart3 },
  { key: 'records', num: '09', label: 'Decision Records', icon: FileClock },
  { key: 'settings', num: '10', label: 'Settings', icon: Settings },
]

interface LayoutProps {
  active: NavKey
  onNavigate: (key: NavKey) => void
  pendingApprovalsCount?: number
  children: React.ReactNode
}

export const Layout: React.FC<LayoutProps> = ({
  active,
  onNavigate,
  pendingApprovalsCount = 0,
  children,
}) => {
  const [collapsed, setCollapsed] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)
  const { users, currentUser, setCurrentUserId } = useAuth()

  const handleNav = (key: NavKey) => {
    onNavigate(key)
    setMobileOpen(false)
  }

  const SidebarContent = ({ isMobile = false }: { isMobile?: boolean }) => (
    <div className="flex h-full flex-col bg-[#0F2340] text-[#F6F1E7] border-r border-[#0B1A30]">
      {/* Brand Header */}
      <div className="flex h-16 items-center justify-between px-4 border-b border-white/10 shrink-0">
        <div className="flex items-center gap-2.5 overflow-hidden">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#E8D8BE] text-[#0F2340]">
            <svg viewBox="0 0 24 24" className="h-4.5 w-4.5" fill="none" stroke="currentColor" strokeWidth="2.3" strokeLinecap="round" strokeLinejoin="round">
              <path d="M4 6h6l4 12h6" />
              <circle cx="4" cy="6" r="1.5" fill="currentColor" />
              <circle cx="10" cy="6" r="1.5" />
              <circle cx="14" cy="18" r="1.5" />
              <circle cx="20" cy="18" r="1.5" fill="currentColor" />
            </svg>
          </div>
          {(!collapsed || isMobile) && (
            <div className="leading-tight min-w-0">
              <div className="font-display text-sm font-bold tracking-[0.14em] text-[#FFFDF9]">
                WORKLINE
              </div>
              <div className="text-[10px] text-[#C9B99F] truncate">
                Meridian Components
              </div>
            </div>
          )}
        </div>
        {isMobile ? (
          <button
            onClick={() => setMobileOpen(false)}
            className="rounded-lg p-1.5 text-[#C9B99F] hover:bg-white/10 hover:text-white"
            aria-label="Close navigation"
          >
            <X className="h-4 w-4" />
          </button>
        ) : (
          <button
            onClick={() => setCollapsed((c) => !c)}
            className="hidden lg:inline-flex rounded-lg p-1.5 text-[#C9B99F] hover:bg-white/10 hover:text-white"
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
          </button>
        )}
      </div>

      {/* Navigation */}
      <nav className="flex-1 overflow-y-auto px-2.5 py-3 space-y-0.5">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon
          const isActive = active === item.key
          return (
            <button
              key={item.key}
              onClick={() => handleNav(item.key)}
              title={collapsed && !isMobile ? item.label : undefined}
              className={`group flex w-full items-center gap-3 rounded-lg px-2.5 py-2.5 text-left text-[13px] font-medium transition-colors ${
                isActive
                  ? 'bg-[#E8D8BE] text-[#0F2340] shadow-sm'
                  : 'text-[#DCE3EE]/85 hover:bg-white/10 hover:text-[#FFFDF9]'
              }`}
            >
              <Icon className={`h-4 w-4 shrink-0 ${isActive ? 'text-[#0F2340]' : 'text-[#C9B99F] group-hover:text-[#FFFDF9]'}`} />
              {(!collapsed || isMobile) && (
                <>
                  <span className="flex-1 truncate">{item.label}</span>
                  {item.key === 'approvals' && pendingApprovalsCount > 0 ? (
                    <span className={`rounded-full px-1.5 py-0.5 text-[10px] font-bold ${
                      isActive ? 'bg-[#0F2340] text-[#E8D8BE]' : 'bg-[#E8D8BE]/20 text-[#E8D8BE]'
                    }`}>
                      {pendingApprovalsCount}
                    </span>
                  ) : (
                    <span className={`text-[10px] font-mono ${isActive ? 'text-[#0F2340]/60' : 'text-white/35'}`}>
                      {item.num}
                    </span>
                  )}
                </>
              )}
            </button>
          )
        })}
      </nav>

      {/* Footer tagline */}
      {(!collapsed || isMobile) && (
        <div className="border-t border-white/10 px-4 py-3.5 text-[11px] leading-relaxed text-[#C9B99F]">
          <div className="flex items-center gap-1.5 text-[#FFFDF9] font-medium mb-0.5">
            <ShieldCheck className="h-3.5 w-3.5 text-[#E8D8BE]" />
            Simple &amp; Auditable
          </div>
          Every request has a route. Every action has an owner.
        </div>
      )}
    </div>
  )

  return (
    <div className="flex h-screen overflow-hidden bg-wl-bg text-wl-text">
      {/* Desktop Sidebar */}
      <aside
        className={`hidden lg:block shrink-0 transition-all duration-200 ${
          collapsed ? 'w-[68px]' : 'w-[248px]'
        }`}
      >
        <SidebarContent />
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-[#0F2340]/50"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative z-10 w-[264px] max-w-[85vw] h-full">
            <SidebarContent isMobile />
          </aside>
        </div>
      )}

      {/* Main content area */}
      <div className="flex flex-1 flex-col min-w-0 overflow-hidden">
        {/* Top bar */}
        <header className="flex h-16 shrink-0 items-center justify-between gap-3 border-b border-wl-border bg-[#FFFDF9] px-4 lg:px-7">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden rounded-lg border border-wl-border bg-wl-panel p-2 text-wl-text hover:bg-wl-panelHover"
              aria-label="Open menu"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="hidden sm:block truncate">
              <span className="text-xs font-semibold text-wl-text">
                The Business Workflow Management System
              </span>
              <span className="mx-2 text-wl-border">|</span>
              <span className="text-xs text-wl-subtle">2026 Q4 · INR</span>
            </div>
          </div>

          {/* Demo identity switcher */}
          <div className="flex items-center gap-2.5 shrink-0">
            <span className="hidden md:inline-flex items-center rounded-md border border-[#E8CFA0] bg-[#FCF3E3] px-2 py-0.5 text-[10px] font-semibold text-[#9A6312]">
              Demo User
            </span>
            <select
              value={currentUser?.id || ''}
              onChange={(e) => setCurrentUserId(e.target.value)}
              aria-label="Select demonstration employee identity"
              className="max-w-[220px] rounded-lg border border-wl-border bg-wl-bg px-3 py-1.5 text-xs font-medium text-wl-text focus:border-wl-navy focus:outline-none"
            >
              {users.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.name} — {u.role}
                </option>
              ))}
            </select>
          </div>
        </header>

        {/* Scrollable page body */}
        <main className="flex-1 overflow-y-auto px-4 py-6 lg:px-8 lg:py-7">
          <div className="mx-auto max-w-[1380px]">{children}</div>
        </main>
      </div>
    </div>
  )
}
