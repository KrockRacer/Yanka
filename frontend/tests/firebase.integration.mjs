import assert from 'node:assert/strict'
import test from 'node:test'
import { deleteApp, initializeApp } from 'firebase/app'
import {
  connectAuthEmulator, createUserWithEmailAndPassword, getAuth, signInAnonymously,
  signInWithEmailAndPassword, signOut,
} from 'firebase/auth'
import { connectFirestoreEmulator, doc, getDoc, getFirestore, setDoc } from 'firebase/firestore'
import { createServer } from 'vite'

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
  const guest = client('guest')
  const vite = await createServer({
    configFile: false,
    envDir: false,
    server: { middlewareMode: true, ws: false },
  })
  t.after(() => Promise.all([deleteApp(owner.app), deleteApp(other.app), deleteApp(guest.app), vite.close()]))

  const email = `owner-${crypto.randomUUID()}@example.test`
  const password = 'demo-password-only'
  await createUserWithEmailAndPassword(owner.auth, email, password)
  await signOut(owner.auth)
  const { user } = await signInWithEmailAndPassword(owner.auth, email, password)
  await createUserWithEmailAndPassword(other.auth, `other-${crypto.randomUUID()}@example.test`, password)
  await signInAnonymously(guest.auth)
  const ownerPath = `users/${user.uid}`
  const otherPath = `users/${other.auth.currentUser.uid}`
  const marker = `accountDeletions/${user.uid}`
  const profile = { displayName: 'Test user', email, photoURL: '', updatedAt: 1 }
  await setDoc(doc(owner.db, ownerPath), profile)
  await setDoc(doc(other.db, otherPath), { ...profile, email: other.auth.currentUser.email })
  await assert.rejects(getDoc(doc(other.db, ownerPath)), { code: 'permission-denied' })
  await assert.rejects(setDoc(doc(other.db, ownerPath), profile), { code: 'permission-denied' })
  await assert.rejects(setDoc(doc(owner.db, marker), { completed: true }), { code: 'permission-denied' })
  const preferences = doc(owner.db, `users/${user.uid}/preferences/settings`)
  const previousSettings = {
    version: 2, theme: 'system', textSize: 'medium', animations: true,
    language: 'en', customColor: '#315efb', accentColor: 'yellow',
  }
  await setDoc(preferences, previousSettings)
  const selectedSettings = { ...previousSettings, version: 3, responseLanguage: 'ru' }
  await setDoc(preferences, selectedSettings)
  await assert.rejects(setDoc(preferences, { ...selectedSettings, responseLanguage: 'en' }), { code: 'permission-denied' })
  assert.deepEqual((await getDoc(preferences)).data(), selectedSettings)

  const chat = `users/${user.uid}/conversations/example`
  const message = `${chat}/messages/message1`
  const orphan = `${ownerPath}/conversations/orphan/messages/message2`
  const headers = { Authorization: 'Bearer owner', 'Content-Type': 'application/json' }

  const { createFirestoreConversationStore } = await vite.ssrLoadModule(
    '/src/lib/conversations/firestoreStore.ts',
  )
  const store = createFirestoreConversationStore(user.uid, owner.db)
  // Seed the previous inline format using the emulator's admin identity.
  const legacy = await fetch(`${admin}/${chat}`, {
    method: 'PATCH', headers,
    body: JSON.stringify({
      fields: {
        title: { stringValue: 'Legacy chat' },
        createdAt: { integerValue: '1' },
        updatedAt: { integerValue: '2' },
        messages: {
          arrayValue: {
            values: [{
              mapValue: {
                fields: {
                  id: { stringValue: 'message1' },
                  role: { stringValue: 'user' },
                  content: { stringValue: 'Preserved' },
                },
              },
            }],
          },
        },
      },
    }),
  })
  assert.equal(legacy.status, 200)
  const orphanMessage = await fetch(`${admin}/${orphan}`, {
    method: 'PATCH', headers,
    body: JSON.stringify({ fields: {
      role: { stringValue: 'user' }, content: { stringValue: 'Unparented' }, index: { integerValue: '0' },
    } }),
  })
  assert.equal(orphanMessage.status, 200)
  const loaded = await store.get('example')
  assert.deepEqual(loaded?.messages, [{ id: 'message1', role: 'user', content: 'Preserved' }])
  await assert.rejects(getDoc(doc(other.db, chat)), { code: 'permission-denied' })
  await assert.rejects(
    setDoc(doc(guest.db, `users/${guest.auth.currentUser.uid}`), profile),
    { code: 'permission-denied' },
  )

  // Saving through the application store migrates the inline representation.
  await store.save(loaded)
  const migrated = (await getDoc(doc(owner.db, chat))).data()
  assert.equal(migrated.schema, 2)
  assert.equal(migrated.messages, undefined)
  assert.deepEqual((await store.get('example')).messages, loaded.messages)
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
  const guestToken = await guest.auth.currentUser.getIdToken()
  assert.equal((await fetch(`${backend}/account`, {
    method: 'DELETE', headers: { Authorization: `Bearer ${guestToken}` },
  })).status, 403)
  const first = await remove()
  assert.equal(first.status, 204, await first.text())
  assert.equal((await remove()).status, 204)
  assert.equal((await fetch(`${admin}/${message}`, { headers })).status, 404)
  assert.equal((await fetch(`${admin}/${orphan}`, { headers })).status, 404)
  assert.equal((await fetch(`${admin}/${chat}`, { headers })).status, 404)
  assert.equal((await fetch(`${admin}/${ownerPath}/preferences/settings`, { headers })).status, 404)
  assert.equal((await fetch(`${admin}/${ownerPath}`, { headers })).status, 404)
  assert.equal((await fetch(`${admin}/${otherPath}`, { headers })).status, 200)
  const deletedMarker = await fetch(`${admin}/${marker}`, { headers })
  assert.equal((await deletedMarker.json()).fields.completed.booleanValue, true)
  await signOut(owner.auth)
  await assert.rejects(signInWithEmailAndPassword(owner.auth, email, password))
})
