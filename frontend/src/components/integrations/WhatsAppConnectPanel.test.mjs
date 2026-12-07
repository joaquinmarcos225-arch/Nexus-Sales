import assert from 'node:assert/strict'
import test from 'node:test'
import {
  mergeSessionQr,
  sessionNeedsQrFetch,
  visibleWhatsappSessions,
  whatsappSessionNeedsPolling,
} from '../../utils/whatsappConnectPoll.js'

test('polling only while QR pending or connecting', () => {
  assert.equal(whatsappSessionNeedsPolling('qr_ready'), true)
  assert.equal(whatsappSessionNeedsPolling('pending_qr'), true)
  assert.equal(whatsappSessionNeedsPolling('connecting'), true)
  assert.equal(whatsappSessionNeedsPolling('connected'), false)
  assert.equal(whatsappSessionNeedsPolling('cancelled'), false)
  assert.equal(whatsappSessionNeedsPolling('error'), false)
})

test('hides cancelled and disconnected sessions; keeps QR from a later list without png', () => {
  const visible = visibleWhatsappSessions([
    { session_uuid: 'a', status: 'qr_ready' },
    { session_uuid: 'b', status: 'cancelled' },
    { session_uuid: 'c', status: 'disconnected' },
  ])
  assert.equal(visible.length, 1)
  assert.equal(visible[0].session_uuid, 'a')

  const cached = mergeSessionQr(
    {},
    { session_uuid: 'a', qr_code: '2@abc', qr_png_base64: 'png' },
  )
  const kept = mergeSessionQr(cached, { session_uuid: 'a', status: 'qr_ready' })
  assert.equal(kept.a.qr_png_base64, 'png')
  assert.equal(kept.a.qr_code, '2@abc')
  assert.equal(sessionNeedsQrFetch({ session_uuid: 'a', status: 'qr_ready' }, kept), false)
  assert.equal(sessionNeedsQrFetch({ session_uuid: 'a', status: 'qr_ready' }, {}), true)
})
