/**
 * Microphone recording via MediaRecorder, converted in the browser to 16 kHz mono 16-bit WAV
 * (Web Audio API) so the backend can measure duration/pauses and every speech service accepts it.
 */

export type RecorderState = 'idle' | 'requesting' | 'recording' | 'processing' | 'done' | 'error'

export interface RecordingResult {
  wav: Blob
  url: string
  durationSeconds: number
}

export function audioSupport(): { ok: boolean; reason?: string } {
  if (typeof window === 'undefined') return { ok: false, reason: 'No browser environment' }
  if (!navigator.mediaDevices?.getUserMedia) return { ok: false, reason: 'This browser cannot access the microphone.' }
  if (typeof MediaRecorder === 'undefined') return { ok: false, reason: 'MediaRecorder is not supported in this browser.' }
  if (!window.isSecureContext) return { ok: false, reason: 'Microphone requires http://localhost (a secure context).' }
  return { ok: true }
}

export class MicRecorder {
  private stream?: MediaStream
  private rec?: MediaRecorder
  private chunks: BlobPart[] = []
  private ctx?: AudioContext
  private analyser?: AnalyserNode
  private levelBuf?: Uint8Array<ArrayBuffer>

  async start(): Promise<void> {
    this.stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
    })
    const mime = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg'].find((m) => MediaRecorder.isTypeSupported?.(m))
    this.rec = new MediaRecorder(this.stream, mime ? { mimeType: mime } : undefined)
    this.chunks = []
    this.rec.ondataavailable = (e) => e.data.size && this.chunks.push(e.data)
    this.rec.start(250)
    this.ctx = new AudioContext()
    const src = this.ctx.createMediaStreamSource(this.stream)
    this.analyser = this.ctx.createAnalyser()
    this.analyser.fftSize = 512
    src.connect(this.analyser)
    this.levelBuf = new Uint8Array(new ArrayBuffer(this.analyser.fftSize))
  }

  /** 0..1 input level for the live meter */
  level(): number {
    if (!this.analyser || !this.levelBuf) return 0
    this.analyser.getByteTimeDomainData(this.levelBuf)
    let sum = 0
    for (const v of this.levelBuf) sum += ((v - 128) / 128) ** 2
    return Math.min(1, Math.sqrt(sum / this.levelBuf.length) * 4)
  }

  async stop(): Promise<RecordingResult> {
    const rec = this.rec
    if (!rec) throw new Error('Not recording')
    const stopped = new Promise<void>((resolve) => (rec.onstop = () => resolve()))
    rec.stop()
    await stopped
    this.stream?.getTracks().forEach((t) => t.stop())
    await this.ctx?.close().catch(() => {})
    const blob = new Blob(this.chunks, { type: rec.mimeType || 'audio/webm' })
    const wav = await toWav16kMono(blob)
    const durationSeconds = (wav.size - 44) / 2 / 16000
    return { wav, url: URL.createObjectURL(wav), durationSeconds }
  }

  cancel() {
    try {
      this.rec?.state !== 'inactive' && this.rec?.stop()
    } catch {
      /* ignore */
    }
    this.stream?.getTracks().forEach((t) => t.stop())
    this.ctx?.close().catch(() => {})
  }
}

export async function toWav16kMono(blob: Blob): Promise<Blob> {
  const buf = await blob.arrayBuffer()
  const decodeCtx = new AudioContext()
  const decoded = await decodeCtx.decodeAudioData(buf.slice(0))
  await decodeCtx.close().catch(() => {})
  const targetRate = 16000
  const length = Math.max(1, Math.ceil(decoded.duration * targetRate))
  const offline = new OfflineAudioContext(1, length, targetRate)
  const src = offline.createBufferSource()
  src.buffer = decoded
  src.connect(offline.destination)
  src.start()
  const rendered = await offline.startRendering()
  return encodeWav(rendered.getChannelData(0), targetRate)
}

export function encodeWav(samples: Float32Array, sampleRate: number): Blob {
  const buffer = new ArrayBuffer(44 + samples.length * 2)
  const view = new DataView(buffer)
  const write = (off: number, s: string) => [...s].forEach((c, i) => view.setUint8(off + i, c.charCodeAt(0)))
  write(0, 'RIFF')
  view.setUint32(4, 36 + samples.length * 2, true)
  write(8, 'WAVE')
  write(12, 'fmt ')
  view.setUint32(16, 16, true)
  view.setUint16(20, 1, true) // PCM
  view.setUint16(22, 1, true) // mono
  view.setUint32(24, sampleRate, true)
  view.setUint32(28, sampleRate * 2, true)
  view.setUint16(32, 2, true)
  view.setUint16(34, 16, true)
  write(36, 'data')
  view.setUint32(40, samples.length * 2, true)
  let off = 44
  for (let i = 0; i < samples.length; i++, off += 2) {
    const s = Math.max(-1, Math.min(1, samples[i]))
    view.setInt16(off, s < 0 ? s * 0x8000 : s * 0x7fff, true)
  }
  return new Blob([buffer], { type: 'audio/wav' })
}

export const fmtTime = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`
