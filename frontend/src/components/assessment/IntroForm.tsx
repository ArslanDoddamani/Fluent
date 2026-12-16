import { useState } from 'react'
import { Button, ErrorBox } from '../ui'
import { errorMessage } from '../../lib/api'
import { Chip } from './parts'

const SITUATIONS = ['Meetings', 'Phone calls', 'Presentations', 'Small talk', 'Interviews', 'Explaining technical ideas', 'Disagreeing politely']
const LEVELS = [['beginner', 'Beginner'], ['elementary', 'Elementary'], ['intermediate', 'Intermediate'], ['upper-intermediate', 'Upper-intermediate'], ['advanced', 'Advanced']]
const FREQ = [['daily', 'Every day'], ['few_times_week', 'A few times a week'], ['weekly', 'About once a week'], ['rarely', 'Rarely']]
const GOALS = [['fluent_conversation', 'Speak fluently in everyday conversation'], ['workplace', 'Communicate confidently at work'], ['interviews', 'Perform well in interviews'], ['presentations', 'Present and lead meetings'], ['accent', 'Be easily understood (accent clarity)'], ['general', 'General improvement']]
const MINUTES = [15, 30, 45, 60, 90]
const ACCENTS = [['en-IN', 'Indian English'], ['en-GB', 'British'], ['en-US', 'American']]

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return <div className="space-y-2"><div className="text-sm font-medium">{label}</div>{children}</div>
}

export function IntroForm({ onSubmit }: { onSubmit: (body: Record<string, unknown>) => Promise<void> }) {
  const [name, setName] = useState('')
  const [level, setLevel] = useState('')
  const [sit, setSit] = useState<string[]>([])
  const [other, setOther] = useState('')
  const [freq, setFreq] = useState('')
  const [think, setThink] = useState('')
  const [goal, setGoal] = useState('')
  const [minutes, setMinutes] = useState(45)
  const [accent, setAccent] = useState('en-US')
  const [accentGoal, setAccentGoal] = useState('en-US')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const toggle = (s: string) => setSit((x) => (x.includes(s) ? x.filter((y) => y !== s) : [...x, s]))
  const ready = level && freq && goal

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    if (!ready) return
    setBusy(true)
    setError(null)
    try {
      await onSubmit({
        name: name.trim(), self_level: level, speaking_frequency: freq, thinking_language: think.trim(), primary_goal: goal,
        uncomfortable_situations: [...sit.map((s) => s.toLowerCase()), ...(other.trim() ? [other.trim()] : [])],
        daily_minutes: minutes, reference_accent: accent, accent_goal: accentGoal,
      })
    } catch (err) {
      setError(errorMessage(err))
      setBusy(false)
    }
  }

  const sel = (v: string, set: (v: string) => void, opts: string[][], ph: string) => (
    <select className="input" value={v} onChange={(e) => set(e.target.value)}>
      <option value="">{ph}</option>
      {opts.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
    </select>
  )

  return (
    <form onSubmit={submit} className="space-y-6">
      <Field label="What should we call you? (optional)">
        <input className="input" value={name} onChange={(e) => setName(e.target.value)} autoComplete="off" />
      </Field>
      <Field label="How would you describe your current spoken English?">{sel(level, setLevel, LEVELS, 'Choose…')}</Field>
      <Field label="Which situations make you uncomfortable?">
        <div className="flex flex-wrap gap-2">{SITUATIONS.map((s) => <Chip key={s} active={sit.includes(s)} onClick={() => toggle(s)}>{s}</Chip>)}</div>
        <input className="input" placeholder="Anything else? (optional)" value={other} onChange={(e) => setOther(e.target.value)} autoComplete="off" />
      </Field>
      <Field label="How often do you speak English?">{sel(freq, setFreq, FREQ, 'Choose…')}</Field>
      <Field label="Which language do you normally think in?">
        <input className="input" placeholder="e.g. Kannada, Hindi, English" value={think} onChange={(e) => setThink(e.target.value)} autoComplete="off" />
      </Field>
      <Field label="What is your main goal?">{sel(goal, setGoal, GOALS, 'Choose…')}</Field>
      <Field label="How many minutes per day can you practise?">
        <div className="flex flex-wrap gap-2">{MINUTES.map((m) => <Chip key={m} active={minutes === m} onClick={() => setMinutes(m)}>{m} min</Chip>)}</div>
      </Field>
      <Field label="What is your accent goal?">
        <div className="flex flex-wrap gap-2">
          {[['en-US', 'American accent'], ['en-GB', 'British accent'], ['clarity', 'Clear English, keep my own accent']].map(([k, l]) => (
            <Chip key={k} active={accentGoal === k} onClick={() => { setAccentGoal(k); if (k !== 'clarity') setAccent(k) }}>{l}</Chip>
          ))}
        </div>
        <div className="text-xs text-zinc-500">With an accent goal, pronunciation practice includes accent-specific drills and an accent match score.</div>
      </Field>
      <Field label="Reference accent for listening practice">
        <div className="flex flex-wrap gap-2">{ACCENTS.map(([k, l]) => <Chip key={k} active={accent === k} onClick={() => setAccent(k)}>{l} ({k})</Chip>)}</div>
        <div className="text-xs text-zinc-500">Used for listening audio. You can change it later in Settings.</div>
      </Field>
      <ErrorBox error={error} />
      <Button type="submit" size="lg" disabled={!ready} loading={busy}>Save and continue</Button>
    </form>
  )
}
