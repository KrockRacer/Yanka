import assert from 'node:assert/strict'
import test from 'node:test'
import { deleteApp, initializeApp } from 'firebase/app'
import {
  connectAuthEmulator, createUserWithEmailAndPassword, getAuth, signInAnonymously,
  signInWithEmailAndPassword, signOut,
} from 'firebase/auth'
import { connectFirestoreEmulator, doc, getDoc, getFirestore, setDoc } from 'firebase/firestore'

const projectId = 'demo-yanka'
const admin = 'http://127.0.0.1:8080/v1/projects/demo-yanka/databases/(default)/documents'
const backend = 'http://127.0.0.1:18000/api/v1'

function client(name) {
  const app = initializeApp({ projectId, apiKey: 'demo-api-key' }, name)
  const auth = getAuth(app)
  const db = getFirestore(app)
  connectAuthEmulator(auth, 'http://127.0.0.1:9099', { disableWarnings: true })
  connectFirestoreEmulator(db, '127.0.0.1', 8080)
  return { app, auth, db }
}

test('Firebase emulators: login, ownership, legacy data, and retriable deletion', async (t) => {
  const owner = client('owner')
  const other = client('other')
  t.after(() => Promise.all([deleteApp(owner.app), deleteApp(other.app)]))

  const email = `owner-${crypto.randomUUID()}@example.test`
  const password = 'demo-password-only'
  await createUserWithEmailAndPassword(owner.auth, email, password)
  await signOut(owner.auth)
  const { user } = await signInWithEmailAndPassword(owner.auth, email, password)
  await signInAnonymously(other.auth)
  const chat = `users/${user.uid}/conversations/example`
  const message = `${chat}/messages/message1`
  const headers = { Authorization: 'Bearer owner', 'Content-Type': 'application/json' }

  // Seed the previous inline format using the emulator's admin identity.
  const legacy = await fetch(`${admin}/${chat}`, {
    method: 'PATCH', headers,
    body: JSON.stringify({
      fields: { messages: { arrayValue: { values: [{ stringValue: 'legacy' }] } } },
    }),
  })
  assert.equal(legacy.status, 200)
  assert.deepEqual((await getDoc(doc(owner.db, chat))).data().messages, ['legacy'])
  await assert.rejects(getDoc(doc(other.db, chat)), { code: 'permission-denied' })
  await assert.rejects(
    setDoc(doc(other.db, `users/${other.auth.currentUser.uid}`), {}),
    { code: 'permission-denied' },
  )

  // Exercise the new representation and validate the shape enforced by rules.
  await setDoc(doc(owner.db, chat), {
    schema: 2, title: 'Test chat', createdAt: 1, updatedAt: 2, messageCount: 1,
  })
  await setDoc(doc(owner.db, message), { role: 'user', content: 'Preserved', index: 0 })
  assert.equal((await getDoc(doc(owner.db, message))).data().content, 'Preserved')
  await assert.rejects(
    setDoc(doc(owner.db, message), { role: 'system', content: 'Invalid', index: 0 }),
    { code: 'permission-denied' },
  )

  const token = await user.getIdToken()
  const stream = await fetch(`${backend}/chat/stream`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({ message: 'Test request', history: [] }),
  })
  assert.equal(stream.status, 200)
  assert.match(stream.headers.get('content-type'), /text\/event-stream/)
  const events = (await stream.text()).trim().split('\n\n')
  assert.deepEqual(events.map((event) => event.split('\n')[0]), [
    'event: status', 'event: token', 'event: token', 'event: done',
  ])
  assert.match(events[1], /Test /)
  assert.match(events[2], /answer/)

  const remove = () => fetch(`${backend}/account`, {
    method: 'DELETE', headers: { Authorization: `Bearer ${token}` },
  })
  assert.equal((await fetch(`${backend}/account`, { method: 'DELETE' })).status, 401)
  const first = await remove()
  assert.equal(first.status, 204, await first.text())
  assert.equal((await remove()).status, 204)
  assert.equal((await fetch(`${admin}/${message}`, { headers })).status, 404)
  assert.equal((await fetch(`${admin}/${chat}`, { headers })).status, 404)
  await signOut(owner.auth)
  await assert.rejects(signInWithEmailAndPassword(owner.auth, email, password))
})
