import { CheckCircle2, Download, HardDrive, KeyRound, RefreshCw, Upload, XCircle } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Badge, Button, Card, ErrorBox, InfoBox, Loading, PageHeader, Segmented } from '../components/ui'
import { api } from '../lib/api'
import { useApp } from '../lib/app-context'
import { useAction, useApi } from '../lib/hooks'
import { availableAccents } from '../lib/tts'

const CAP_LABELS: Record<string, string> = {
  chat: 'Text models (chat completions)',
  models_list: 'Model list (/models)',
  audio_input: 'Audio input to the audio model (real audio analysis)',
  transcription_endpoint: 'Transcription endpoint (/audio/transcriptions)',
  tts_endpoint: 'Text-to-speech endpoint (/audio/speech)',
  local_whisper: 'Local Whisper (offline transcription)',
}

export default function SettingsPage() {
  const s = useApi<any>('/api/settings')
  const backups = useApi<any>('/api/backups')
  const { refresh, setTheme } = useApp()
  const [baseUrl, setBaseUrl] = useState('')
  const [key, setKey] = useState('')
  const [models, setModels] = useState<Record<string, { model: string; temperature: number | null; max_tokens: number | null }>>({})
  const [available, setAvailable] = useState<string[]>([])
  const [accents, setAccents] = useState<Record<string, boolean>>({})
  const [saved, setSaved] = useState<string | null>(null)

  useEffect(() => {
    if (!s.data) return
    setBaseUrl(s.data.connection.base_url)
    setModels(Object.fromEntries(s.data.models.map((m: any) => [m.role, { model: m.model, temperature: m.temperature, max_tokens: m.max_tokens }])))
    const caps = s.data.capabilities?.models_list?.models
    if (caps) setAvailable(caps)
  }, [s.data])
  useEffect(() => { availableAccents().then(setAccents) }, [])

  const flash = (m: string) => { setSaved(m); setTimeout(() => setSaved(null), 2500) }
  const saveConn = useAction(async () => {
    const d = await api.put('/api/settings/connection', { base_url: baseUrl, ...(key ? { api_key: key } : {}) })
    setKey('')
    s.setData(d)
    await refresh()
    flash('Connection saved')
  })
  const saveModels = useAction(async () => {
    const d = await api.put('/api/settings/models', models)
    s.setData(d)
    flash('Models saved — run the capability test again to verify audio support')
  })
  const savePrefs = useAction(async (body: Record<string, unknown>) => {
    const d = await api.put('/api/settings/preferences', body)
    s.setData(d)
    await refresh()
    flash('Preferences saved')
  })
  const test = useAction(async () => {
    const caps = await api.post('/api/settings/test')
    s.setData({ ...s.data, capabilities: caps })
    if (caps.models_list?.models) setAvailable(caps.models_list.models)
    await refresh()
  })
  const listModels = useAction(async () => setAvailable((await api.get('/api/settings/available-models')).models))
  const makeBackup = useAction(async (audio: boolean) => { await api.post('/api/backups', { include_audio: audio }); await backups.reload(true) })
  const restore = useAction(async (f: File) => {
    if (!confirm('Restore this backup? Your current data will be replaced (a safety backup is created first).')) return
    const r = await api.upload('/api/backups/restore', { file: f })
    flash(`Restored. Safety backup: ${r.safety_backup}`)
    await refresh()
    await s.reload(true)
  })

  if (s.loading) return <Loading />
  if (s.error) return <ErrorBox error={s.error} onRetry={() => s.reload()} />
  const d = s.data
  const caps = d.capabilities || {}

  return (
    <div className="space-y-6">
      <PageHeader title="Settings" subtitle="AI configuration, preferences, privacy and backups" />
      {saved && <div className="rounded-xl bg-emerald-50 px-4 py-2 text-sm text-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-200">{saved}</div>}

      <Card>
        <div className="flex items-center gap-2 font-medium"><KeyRound className="h-4 w-4" /> AI provider connection</div>
        <p className="mt-1 text-sm text-zinc-500">The API key is stored only on this computer ({d.storage.data_dir}/secrets.env, readable only by you). It is never sent to the browser.</p>
        <div className="mt-4 grid gap-3 md:grid-cols-2">
          <label className="text-sm">API base URL<input className="input mt-1" value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} /></label>
          <label className="text-sm">API key {d.connection.api_key_masked ? <span className="text-zinc-500">(current: {d.connection.api_key_masked})</span> : <Badge tone="red">not set</Badge>}
            <input className="input mt-1" type="password" autoComplete="off" placeholder="Paste a new key to replace" value={key} onChange={(e) => setKey(e.target.value)} />
          </label>
        </div>
        <div className="mt-3 flex gap-2"><Button onClick={() => saveConn.run()} loading={saveConn.busy}>Save connection</Button></div>
        <ErrorBox error={saveConn.error} className="mt-3" />
      </Card>

      <Card>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="font-medium">Capabilities {caps.checked_at && <span className="text-xs font-normal text-zinc-500">· verified {new Date(caps.checked_at).toLocaleString()}</span>}</div>
          <Button variant="secondary" onClick={() => test.run()} loading={test.busy}><RefreshCw className="h-4 w-4" /> Test capabilities</Button>
        </div>
        <p className="mt-1 text-sm text-zinc-500">Fluent90 never assumes audio support: it sends a short real speech clip to each service and only uses what actually works.</p>
        {caps.stale && <InfoBox tone="amber" className="mt-3">Models changed since the last test — run the test again.</InfoBox>}
        <div className="mt-3 divide-y divide-zinc-100 dark:divide-zinc-800">
          {Object.entries(CAP_LABELS).map(([k, label]) => {
            const c = caps[k]
            return (
              <div key={k} className="flex items-start gap-3 py-2 text-sm">
                {c?.ok ? <CheckCircle2 className="mt-0.5 h-4 w-4 text-emerald-600" /> : <XCircle className={`mt-0.5 h-4 w-4 ${c ? 'text-red-500' : 'text-zinc-300'}`} />}
                <div className="flex-1"><div>{label}</div><div className="text-xs text-zinc-500">{c ? c.detail : 'Not tested yet'}</div></div>
              </div>
            )
          })}
        </div>
        {caps.checked_at && !caps.audio_input?.ok && (
          <InfoBox tone="amber" className="mt-3">Audio input is not verified, so pronunciation feedback will be <b>transcript-only</b> and audio-level scores (stress, rhythm, intonation…) will show as unavailable.</InfoBox>
        )}
        <ErrorBox error={test.error} className="mt-3" />
      </Card>

      <Card>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="font-medium">Models</div>
          <Button size="sm" variant="ghost" onClick={() => listModels.run()} loading={listModels.busy}>Load available models</Button>
        </div>
        <datalist id="model-list">{available.map((m) => <option key={m} value={m} />)}</datalist>
        <div className="mt-3 space-y-4">
          {d.models.map((m: any) => (
            <div key={m.role} className="grid gap-2 md:grid-cols-[1fr_110px_110px]">
              <label className="text-sm"><span className="font-medium capitalize">{m.role}</span> <span className="text-zinc-500">— {m.description}</span>
                <input className="input mt-1" list="model-list" value={models[m.role]?.model ?? ''} onChange={(e) => setModels({ ...models, [m.role]: { ...models[m.role], model: e.target.value } })} />
              </label>
              {m.temperature !== null || m.max_tokens !== null ? (
                <>
                  <label className="text-sm">Temperature<input className="input mt-1" type="number" step="0.1" min="0" max="2" value={models[m.role]?.temperature ?? ''} onChange={(e) => setModels({ ...models, [m.role]: { ...models[m.role], temperature: e.target.value === '' ? null : Number(e.target.value) } })} /></label>
                  <label className="text-sm">Max tokens<input className="input mt-1" type="number" min="50" value={models[m.role]?.max_tokens ?? ''} onChange={(e) => setModels({ ...models, [m.role]: { ...models[m.role], max_tokens: e.target.value === '' ? null : Number(e.target.value) } })} /></label>
                </>
              ) : <div className="md:col-span-2" />}
            </div>
          ))}
        </div>
        <Button className="mt-4" onClick={() => saveModels.run()} loading={saveModels.busy}>Save models</Button>
        <ErrorBox error={saveModels.error} className="mt-3" />
      </Card>

      <Card>
        <div className="font-medium">Speech & learning preferences</div>
        <div className="mt-4 grid gap-5 md:grid-cols-2">
          <div>
            <div className="mb-2 text-sm">Reference accent for listening & comparison</div>
            <Segmented value={d.preferences.reference_accent} onChange={(v) => savePrefs.run({ reference_accent: v })}
              options={[{ value: 'en-IN', label: 'Indian' }, { value: 'en-GB', label: 'British' }, { value: 'en-US', label: 'American' }]} />
            <div className="mt-1 text-xs text-zinc-500">Browser voices on this computer: {Object.entries(accents).map(([a, ok]) => `${a} ${ok ? '✓' : '✗'}`).join(' · ') || 'checking…'}</div>
          </div>
          <div>
            <div className="mb-2 text-sm">Accent goal</div>
            <Segmented value={d.preferences.accent_goal} onChange={(v) => savePrefs.run({ accent_goal: v, ...(v !== 'clarity' ? { reference_accent: v } : {}) })}
              options={[{ value: 'en-US', label: 'American' }, { value: 'en-GB', label: 'British' }, { value: 'clarity', label: 'Clear English (own accent)' }]} />
            <div className="mt-1 text-xs text-zinc-500">Accent goals add accent-specific drills on alternate days and an accent match score. Upcoming plan days are updated when you change this.</div>
          </div>
          <div>
            <div className="mb-2 text-sm">Voice for listening clips</div>
            <Segmented value={d.modes.tts_mode === 'auto' ? 'browser' : d.modes.tts_mode} onChange={(v) => savePrefs.run({ tts_mode: v })}
              options={[{ value: 'browser', label: 'Browser voices (local)' }, { value: 'endpoint', label: 'AI provider TTS' }]} />
            <div className="mt-1 text-xs text-zinc-500">Browser voices are free, private and accent-selectable. Provider TTS sounds more natural but sends the text externally.</div>
          </div>
          <div>
            <div className="mb-2 text-sm">Transcription</div>
            <Segmented value={d.modes.transcription_mode} onChange={(v) => savePrefs.run({ transcription_mode: v })}
              options={[{ value: 'auto', label: 'Auto' }, { value: 'audio_model', label: 'Audio model' }, { value: 'endpoint', label: 'Endpoint' }, { value: 'local_whisper', label: 'Local Whisper' }]} />
            <div className="mt-1 text-xs text-zinc-500">Auto uses the first verified option: audio model → transcription endpoint → local Whisper. Local Whisper keeps audio on this computer.</div>
          </div>
          <div>
            <div className="mb-2 text-sm">Theme</div>
            <Segmented value={d.preferences.theme} onChange={(v) => { setTheme(v as 'light'); void s.reload(true) }}
              options={[{ value: 'system', label: 'System' }, { value: 'light', label: 'Light' }, { value: 'dark', label: 'Dark' }]} />
          </div>
          <label className="text-sm">Daily time available (minutes)
            <input className="input mt-1" type="number" min="10" max="180" defaultValue={d.preferences.daily_minutes} onBlur={(e) => savePrefs.run({ daily_minutes: Number(e.target.value) })} />
          </label>
          <label className="text-sm">Keep audio recordings for (days, 0 = forever)
            <input className="input mt-1" type="number" min="0" defaultValue={d.preferences.audio_retention_days} onBlur={(e) => savePrefs.run({ audio_retention_days: Number(e.target.value) })} />
            <span className="text-xs text-zinc-500">Transcripts, scores and feedback are always kept; old audio files are deleted on startup.</span>
          </label>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={d.preferences.allow_early_next_day} onChange={(e) => savePrefs.run({ allow_early_next_day: e.target.checked })} />
            Allow starting the next day early (after finishing today)
          </label>
        </div>
        <ErrorBox error={savePrefs.error} className="mt-3" />
      </Card>

      <Card>
        <div className="flex items-center gap-2 font-medium"><HardDrive className="h-4 w-4" /> Data, privacy & backups</div>
        <ul className="mt-2 space-y-1 text-sm text-zinc-600 dark:text-zinc-300">
          <li>Database: <code className="text-xs">{d.storage.database}</code></li>
          <li>Recordings: <code className="text-xs">{d.storage.audio_dir}</code></li>
          <li>Backups: <code className="text-xs">{d.storage.backup_dir}</code></li>
          <li>Leaves your computer: recordings and text sent for analysis to <b>{d.connection.base_url}</b> (only the item being analysed plus a short summary of recurring mistakes — never your full history). No analytics, tracking or telemetry.</li>
        </ul>
        <div className="mt-4 flex flex-wrap gap-2">
          <Button variant="secondary" onClick={() => makeBackup.run(false)} loading={makeBackup.busy}><Download className="h-4 w-4" /> Back up data</Button>
          <Button variant="secondary" onClick={() => makeBackup.run(true)} loading={makeBackup.busy}><Download className="h-4 w-4" /> Back up data + audio</Button>
          <label className="inline-flex cursor-pointer items-center gap-2 rounded-xl border border-zinc-300 px-4 py-2 text-sm font-medium hover:bg-zinc-50 dark:border-zinc-700 dark:hover:bg-zinc-800">
            <Upload className="h-4 w-4" /> Restore from file
            <input type="file" accept=".zip" className="hidden" onChange={(e) => e.target.files?.[0] && restore.run(e.target.files[0])} />
          </label>
        </div>
        <ErrorBox error={makeBackup.error || restore.error} className="mt-3" />
        {backups.data?.backups?.length > 0 && (
          <table className="mt-4 w-full text-sm">
            <tbody>
              {backups.data.backups.map((b: any) => (
                <tr key={b.name} className="border-t border-zinc-100 dark:border-zinc-800">
                  <td className="py-1.5 font-mono text-xs">{b.name}</td>
                  <td className="text-zinc-500">{(b.size_bytes / 1024 / 1024).toFixed(1)} MB</td>
                  <td className="text-right"><a className="text-brand-600 hover:underline" href={`/api/backups/${encodeURIComponent(b.name)}`} download>Download</a></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  )
}
