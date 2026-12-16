import {
  BarChart3, BookOpen, BookText, CalendarDays, ClipboardCheck, Ear, Home, Menu, MessagesSquare, Mic, Moon,
  NotebookPen, PenLine, Settings, Speech, SpellCheck2, Sun, X,
} from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import { useApp } from '../lib/app-context'
import { clsx } from './ui'

const groups: { title?: string; items: { to: string; label: string; icon: ReactNode }[] }[] = [
  { items: [
    { to: '/', label: 'Today', icon: <Home className="h-4 w-4" /> },
    { to: '/plan', label: '90-day plan', icon: <CalendarDays className="h-4 w-4" /> },
  ] },
  { title: 'Practice', items: [
    { to: '/studio/vocabulary', label: 'Vocabulary', icon: <BookOpen className="h-4 w-4" /> },
    { to: '/studio/spelling', label: 'Spelling', icon: <SpellCheck2 className="h-4 w-4" /> },
    { to: '/studio/speaking', label: 'Speaking studio', icon: <Mic className="h-4 w-4" /> },
    { to: '/studio/pronunciation', label: 'Pronunciation', icon: <Speech className="h-4 w-4" /> },
    { to: '/studio/listening', label: 'Listening', icon: <Ear className="h-4 w-4" /> },
    { to: '/studio/grammar', label: 'Grammar', icon: <PenLine className="h-4 w-4" /> },
    { to: '/studio/conversation', label: 'AI conversation', icon: <MessagesSquare className="h-4 w-4" /> },
  ] },
  { title: 'Insights', items: [
    { to: '/progress', label: 'Progress', icon: <BarChart3 className="h-4 w-4" /> },
    { to: '/assessments', label: 'Assessments', icon: <ClipboardCheck className="h-4 w-4" /> },
    { to: '/notebook', label: 'Mistake notebook', icon: <NotebookPen className="h-4 w-4" /> },
    { to: '/words', label: 'Word bank', icon: <BookText className="h-4 w-4" /> },
  ] },
  { items: [{ to: '/settings', label: 'Settings', icon: <Settings className="h-4 w-4" /> }] },
]

export function Layout({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false)
  const { settings, setTheme } = useApp()
  const loc = useLocation()
  const dark = document.documentElement.classList.contains('dark')

  const nav = (
    <nav className="flex h-full flex-col gap-6 p-4" aria-label="Main">
      <div className="flex items-center gap-2 px-2">
        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-600 text-sm font-bold text-white">90</div>
        <div className="font-semibold tracking-tight">Fluent90</div>
      </div>
      <div className="flex-1 space-y-5 overflow-y-auto">
        {groups.map((g, i) => (
          <div key={i}>
            {g.title && <div className="label mb-1.5 px-2">{g.title}</div>}
            <div className="space-y-0.5">
              {g.items.map((it) => (
                <NavLink
                  key={it.to}
                  to={it.to}
                  end={it.to === '/'}
                  onClick={() => setOpen(false)}
                  className={({ isActive }) => clsx(
                    'flex items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-sm transition-colors',
                    isActive ? 'bg-brand-50 font-medium text-brand-700 dark:bg-brand-900/40 dark:text-brand-200'
                      : 'text-zinc-600 hover:bg-zinc-100 dark:text-zinc-400 dark:hover:bg-zinc-800/70',
                  )}
                >
                  {it.icon}
                  {it.label}
                </NavLink>
              ))}
            </div>
          </div>
        ))}
      </div>
      <button
        onClick={() => setTheme(dark ? 'light' : 'dark')}
        className="flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-sm text-zinc-600 hover:bg-zinc-100 dark:text-zinc-400 dark:hover:bg-zinc-800"
      >
        {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />} {dark ? 'Light' : 'Dark'} theme
      </button>
    </nav>
  )

  return (
    <div className="flex h-full">
      <aside className="hidden w-60 shrink-0 border-r border-zinc-200 bg-white/70 dark:border-zinc-800 dark:bg-zinc-900/50 lg:block">{nav}</aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/30" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-64 bg-white dark:bg-zinc-900">{nav}</aside>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-3 border-b border-zinc-200 px-4 py-3 dark:border-zinc-800 lg:hidden">
          <button onClick={() => setOpen(!open)} aria-label="Toggle menu">{open ? <X /> : <Menu />}</button>
          <span className="font-semibold">Fluent90</span>
        </header>
        {settings && !settings.apiKeySet && !loc.pathname.startsWith('/settings') && (
          <div className="border-b border-amber-200 bg-amber-50 px-6 py-2 text-sm text-amber-900 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
            AI provider API key is not configured. <NavLink to="/settings" className="font-medium underline">Open Settings</NavLink> to add it.
          </div>
        )}
        <main className="flex-1 overflow-y-auto">
          <div className="mx-auto max-w-6xl px-4 py-8 sm:px-8">{children}</div>
        </main>
      </div>
    </div>
  )
}
