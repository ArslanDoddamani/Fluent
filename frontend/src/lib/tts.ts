/**
 * Text-to-speech for listening clips, word pronunciation and spelling dictation.
 *  - "browser": local Web Speech API voices (no data leaves the computer; accent-selectable)
 *  - "endpoint": the AI provider's /audio/speech via the backend (text is sent to the provider)
 */
import { api } from './api'

export type Accent = 'en-IN' | 'en-GB' | 'en-US'

let settings: { mode: string; accent: Accent } = { mode: 'browser', accent: 'en-IN' }
export function configureTTS(mode: string, accent: Accent) {
  settings = { mode: mode === 'auto' ? 'browser' : mode, accent }
}
export const ttsMode = () => settings.mode

function voicesReady(): Promise<SpeechSynthesisVoice[]> {
  return new Promise((resolve) => {
    if (!('speechSynthesis' in window)) return resolve([])
    const v = speechSynthesis.getVoices()
    if (v.length) return resolve(v)
    speechSynthesis.onvoiceschanged = () => resolve(speechSynthesis.getVoices())
    setTimeout(() => resolve(speechSynthesis.getVoices()), 1200)
  })
}

export async function pickVoices(accent: Accent): Promise<SpeechSynthesisVoice[]> {
  const all = (await voicesReady()).filter((v) => v.lang.toLowerCase().startsWith('en'))
  const exact = all.filter((v) => v.lang.replace('_', '-').toLowerCase() === accent.toLowerCase())
  const rest = all.filter((v) => !exact.includes(v))
  return [...exact, ...rest]
}

export async function availableAccents(): Promise<Record<Accent, boolean>> {
  const all = await voicesReady()
  const has = (a: string) => all.some((v) => v.lang.replace('_', '-').toLowerCase() === a.toLowerCase())
  return { 'en-IN': has('en-IN'), 'en-GB': has('en-GB'), 'en-US': has('en-US') }
}

let currentAudio: HTMLAudioElement | null = null

export function stopSpeaking() {
  if ('speechSynthesis' in window) speechSynthesis.cancel()
  currentAudio?.pause()
  currentAudio = null
}

/** Speak a single text. voiceIndex lets dialogues use different voices per speaker. */
export async function speak(text: string, opts: { rate?: number; voiceIndex?: number } = {}): Promise<void> {
  const rate = opts.rate ?? 1
  if (settings.mode === 'endpoint') {
    const voices = ['alloy', 'echo', 'nova', 'onyx', 'shimmer']
    const blob = await api.post<Blob>('/api/tts', { text, speed: rate, voice: voices[(opts.voiceIndex ?? 0) % voices.length] })
    const url = URL.createObjectURL(blob)
    await new Promise<void>((resolve, reject) => {
      const a = new Audio(url)
      currentAudio = a
      a.onended = () => resolve()
      a.onerror = () => reject(new Error('Audio playback failed'))
      a.play().catch(reject)
    })
    return
  }
  if (!('speechSynthesis' in window)) throw new Error('Speech synthesis is not available in this browser')
  const voices = await pickVoices(settings.accent)
  await new Promise<void>((resolve) => {
    const u = new SpeechSynthesisUtterance(text)
    const v = voices.length ? voices[(opts.voiceIndex ?? 0) % Math.min(voices.length, 3)] : undefined
    if (v) u.voice = v
    u.lang = v?.lang || settings.accent
    u.rate = rate
    u.onend = () => resolve()
    u.onerror = () => resolve()
    speechSynthesis.speak(u)
  })
}

/** Play a dialogue line by line with distinct voices per speaker. Returns a cancel function. */
export function playScript(lines: { speaker: string; text: string }[], rate = 1, onLine?: (i: number) => void) {
  let cancelled = false
  const speakers = [...new Set(lines.map((l) => l.speaker))]
  const done = (async () => {
    for (let i = 0; i < lines.length && !cancelled; i++) {
      onLine?.(i)
      await speak(lines[i].text, { rate, voiceIndex: speakers.indexOf(lines[i].speaker) })
      await new Promise((r) => setTimeout(r, 250))
    }
    onLine?.(-1)
  })()
  return {
    done,
    cancel: () => {
      cancelled = true
      stopSpeaking()
    },
  }
}

export const decodeB64 = (s: string) => {
  try {
    return new TextDecoder().decode(Uint8Array.from(atob(s), (c) => c.charCodeAt(0)))
  } catch {
    return ''
  }
}
