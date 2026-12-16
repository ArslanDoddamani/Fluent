/**
 * Chart primitives. Colours come from the validated reference palette (slots 1–2), with separately
 * stepped dark-mode values. Single-series charts have no legend; two-series charts always do.
 * Every chart can switch to a table view (accessibility / exact values).
 */
import { Table2, LineChart as LineIcon } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import {
  Bar, BarChart, CartesianGrid, Legend, Line, LineChart, PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar,
  RadarChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { Card, EmptyState } from './ui'

function useDark() {
  const [dark, setDark] = useState(document.documentElement.classList.contains('dark'))
  useEffect(() => {
    const o = new MutationObserver(() => setDark(document.documentElement.classList.contains('dark')))
    o.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] })
    return () => o.disconnect()
  }, [])
  return dark
}

export function useChartTheme() {
  const dark = useDark()
  return dark
    ? { s1: '#338ced', s2: '#e76624', grid: '#2a2a2e', axis: '#9c9c9c', text: '#efefef', surface: '#18181b' }
    : { s1: '#257de0', s2: '#f47230', grid: '#ececec', axis: '#666666', text: '#191919', surface: '#ffffff' }
}

function TooltipBox({ active, payload, label, unit, labelFmt }: any) {
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs shadow-lg dark:border-zinc-700 dark:bg-zinc-900">
      <div className="mb-1 font-medium text-zinc-900 dark:text-zinc-100">{labelFmt ? labelFmt(label) : label}</div>
      {payload.map((p: any) => (
        <div key={p.dataKey} className="flex items-center gap-2 text-zinc-600 dark:text-zinc-300">
          <span className="h-2 w-2 rounded-full" style={{ background: p.color || p.stroke || p.fill }} />
          <span>{p.name}</span>
          <span className="ml-auto pl-3 font-medium tabular-nums text-zinc-900 dark:text-zinc-100">
            {p.value == null ? '—' : typeof p.value === 'number' ? Math.round(p.value * 10) / 10 : p.value}
            {unit ?? ''}
          </span>
        </div>
      ))}
    </div>
  )
}

export interface Series {
  key: string
  name: string
}

export function ChartCard({
  title, subtitle, data, x, series, kind = 'line', unit, height = 220, yDomain, xLabel, empty, footer,
}: {
  title: string
  subtitle?: ReactNode
  data: Record<string, any>[]
  x: string
  series: Series[]
  kind?: 'line' | 'bar'
  unit?: string
  height?: number
  yDomain?: [number | 'auto', number | 'auto']
  xLabel?: (v: any) => string
  empty?: string
  footer?: ReactNode
}) {
  const t = useChartTheme()
  const [table, setTable] = useState(false)
  const colors = [t.s1, t.s2]
  const hasData = data.length > 0 && data.some((d) => series.some((s) => d[s.key] != null))
  const axisProps = { stroke: t.axis, tick: { fill: t.axis, fontSize: 11 }, tickLine: false, axisLine: false }
  return (
    <Card>
      <div className="mb-3 flex items-start justify-between gap-2">
        <div>
          <div className="font-medium">{title}</div>
          {subtitle && <div className="text-xs text-zinc-500">{subtitle}</div>}
        </div>
        {hasData && (
          <button onClick={() => setTable(!table)} className="rounded-lg p-1.5 text-zinc-400 hover:bg-zinc-100 dark:hover:bg-zinc-800" aria-label={table ? 'Show chart' : 'Show table'} title={table ? 'Show chart' : 'Show table'}>
            {table ? <LineIcon className="h-4 w-4" /> : <Table2 className="h-4 w-4" />}
          </button>
        )}
      </div>
      {!hasData ? (
        <EmptyState title="No data yet">{empty || 'This chart fills in as you practise.'}</EmptyState>
      ) : table ? (
        <div className="max-h-64 overflow-auto text-sm">
          <table className="w-full">
            <thead><tr className="text-left text-xs text-zinc-500"><th className="py-1 pr-3">{x}</th>{series.map((s) => <th key={s.key} className="py-1 pr-3">{s.name}</th>)}</tr></thead>
            <tbody>
              {data.map((d, i) => (
                <tr key={i} className="border-t border-zinc-100 dark:border-zinc-800">
                  <td className="py-1 pr-3">{xLabel ? xLabel(d[x]) : d[x]}</td>
                  {series.map((s) => <td key={s.key} className="py-1 pr-3 tabular-nums">{d[s.key] ?? '—'}{d[s.key] != null ? unit ?? '' : ''}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <ResponsiveContainer width="100%" height={height}>
          {kind === 'line' ? (
            <LineChart data={data} margin={{ top: 6, right: 8, left: -18, bottom: 0 }}>
              <CartesianGrid stroke={t.grid} vertical={false} />
              <XAxis dataKey={x} {...axisProps} tickFormatter={xLabel} minTickGap={16} />
              <YAxis {...axisProps} domain={yDomain || ['auto', 'auto']} />
              <Tooltip content={<TooltipBox unit={unit} labelFmt={xLabel} />} cursor={{ stroke: t.axis, strokeDasharray: '3 3' }} />
              {series.length > 1 && <Legend wrapperStyle={{ fontSize: 12, color: t.text }} iconType="circle" />}
              {series.map((s, i) => (
                <Line key={s.key} type="monotone" dataKey={s.key} name={s.name} stroke={colors[i % 2]} strokeWidth={2}
                  dot={{ r: 4, strokeWidth: 2, stroke: t.surface, fill: colors[i % 2] }} activeDot={{ r: 5 }} connectNulls />
              ))}
            </LineChart>
          ) : (
            <BarChart data={data} margin={{ top: 6, right: 8, left: -18, bottom: 0 }} barGap={2}>
              <CartesianGrid stroke={t.grid} vertical={false} />
              <XAxis dataKey={x} {...axisProps} tickFormatter={xLabel} minTickGap={8} />
              <YAxis {...axisProps} domain={yDomain || [0, 'auto']} />
              <Tooltip content={<TooltipBox unit={unit} labelFmt={xLabel} />} cursor={{ fill: t.grid, opacity: 0.5 }} />
              {series.length > 1 && <Legend wrapperStyle={{ fontSize: 12, color: t.text }} iconType="circle" />}
              {series.map((s, i) => (
                <Bar key={s.key} dataKey={s.key} name={s.name} fill={colors[i % 2]} radius={[4, 4, 0, 0]} maxBarSize={28} stroke={t.surface} strokeWidth={1} />
              ))}
            </BarChart>
          )}
        </ResponsiveContainer>
      )}
      {footer && <div className="mt-3 text-xs text-zinc-500">{footer}</div>}
    </Card>
  )
}

export function SkillRadar({ data, height = 300 }: { data: { label: string; baseline: number | null; latest: number | null }[]; height?: number }) {
  const t = useChartTheme()
  const two = data.some((d) => d.baseline != null) && data.some((d, i) => d.latest !== data[i].baseline)
  return (
    <ResponsiveContainer width="100%" height={height}>
      <RadarChart data={data.map((d) => ({ ...d, baseline: d.baseline ?? 0, latest: d.latest ?? 0 }))} outerRadius="72%">
        <PolarGrid stroke={t.grid} />
        <PolarAngleAxis dataKey="label" tick={{ fill: t.axis, fontSize: 11 }} />
        <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
        {two && <Radar name="Baseline" dataKey="baseline" stroke={t.s2} fill={t.s2} fillOpacity={0.08} strokeWidth={2} />}
        <Radar name={two ? 'Latest' : 'Score'} dataKey="latest" stroke={t.s1} fill={t.s1} fillOpacity={0.15} strokeWidth={2} />
        <Tooltip content={<TooltipBox />} />
        {two && <Legend wrapperStyle={{ fontSize: 12, color: t.text }} iconType="circle" />}
      </RadarChart>
    </ResponsiveContainer>
  )
}

/** Tiny single-series trend for small multiples (one per skill). */
export function Sparkline({ data, k }: { data: Record<string, any>[]; k: string }) {
  const t = useChartTheme()
  return (
    <ResponsiveContainer width="100%" height={48}>
      <LineChart data={data} margin={{ top: 4, right: 4, left: 4, bottom: 4 }}>
        <YAxis hide domain={[0, 100]} />
        <Tooltip content={<TooltipBox />} />
        <Line type="monotone" dataKey={k} name="Score" stroke={t.s1} strokeWidth={2} dot={{ r: 3, fill: t.s1, stroke: t.surface }} connectNulls />
      </LineChart>
    </ResponsiveContainer>
  )
}
