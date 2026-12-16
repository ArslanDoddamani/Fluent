import { encodeWav, fmtTime } from '../lib/audio'

test('encodes 16-bit mono PCM WAV with a correct header', async () => {
  const samples = new Float32Array([0, 0.5, -0.5, 1, -1])
  const blob = encodeWav(samples, 16000)
  const buf = new DataView(await blob.arrayBuffer())
  const str = (o: number) => String.fromCharCode(...[0, 1, 2, 3].map((i) => buf.getUint8(o + i)))
  expect(str(0)).toBe('RIFF')
  expect(str(8)).toBe('WAVE')
  expect(buf.getUint16(22, true)).toBe(1) // mono
  expect(buf.getUint32(24, true)).toBe(16000)
  expect(buf.getUint16(34, true)).toBe(16)
  expect(buf.getUint32(40, true)).toBe(samples.length * 2)
  expect(buf.getInt16(44 + 3 * 2, true)).toBe(0x7fff) // +1.0 clipped to max
  expect(buf.getInt16(44 + 4 * 2, true)).toBe(-0x8000)
})

test('formats timer values', () => {
  expect(fmtTime(0)).toBe('0:00')
  expect(fmtTime(75.4)).toBe('1:15')
})
