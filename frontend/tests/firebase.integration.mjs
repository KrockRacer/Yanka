import assert from 'node:assert/strict'
import test from 'node:test'
import { deleteApp, initializeApp } from 'firebase/app'
import {
  connectAuthEmulator, createUserWithEmailAndPassword, getAuth, signInAnonymously,
  signInWithEmailAndPassword, signOut,
} from 'firebase/auth'
import { connectFirestoreEmulator, doc, getDoc, setDoc, writeBatch } from 'firebase/firestore'
import { createServer } from 'vite'
import { configuredFirestore, verifyTarget } from '../src/lib/firebaseTarget.ts'
import { readFileSync } from 'node:fs'
import { parseEnv } from 'node:util'

const database = parseEnv(readFileSync(new URL('../.env.example', import.meta.url), 'utf8')).VITE_FIREBASE_FIRESTORE_DATABASE_ID

const projectId = 'demo-yanka'
const admin = 'http://127.0.0.1:8080/v1/projects/demo-yanka/databases/(default)/documents'
const backend = 'http://127.0.0.1:18000/api/v1'

function client(name) {
  const app = initializeApp({ projectId, apiKey: 'demo-api-key' }, name)
  const auth = getAuth(app)
  const db = configuredFirestore(app, database)
  connectAuthEmulator(auth, 'http://127.0.0.1:9099', { disableWarnings: true })
  connectFirestoreEmulator(db, '127.0.0.1', 8080)
  return { app, auth, db }
}

test('Firebase emulators: login, ownership, legacy data, and retriable deletion', async (t) => {
  const config = await (await fetch(`${backend}/config`)).json()
  verifyTarget(config, projectId, database)
  const owner = client('owner')
  const other = client('other')
  const vite = await createServer({
    configFile: false,
    envDir: false,
    server: { middlewareMode: true, ws: false },
  })
  t.after(() => Promise.all([deleteApp(owner.app), deleteApp(other.app), vite.close()]))

  const email = `owner-${crypto.randomUUID()}@example.test`
  const password = 'demo-password-only'
  await createUserWithEmailAndPassword(owner.auth, email, password)
  await signOut(owner.auth)
  const { user } = await signInWithEmailAndPassword(owner.auth, email, password)
  await signInAnonymously(other.auth)
  const chat = `users/${user.uid}/conversations/example`
  const message = `${chat}/messages/message1`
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
  const loaded = await store.get('example')
  assert.deepEqual(loaded?.messages, [{ id: 'message1', role: 'user', content: 'Preserved' }])
  await assert.rejects(getDoc(doc(other.db, chat)), { code: 'permission-denied' })
  await assert.rejects(
    setDoc(doc(other.db, `users/${other.auth.currentUser.uid}`), {}),
    { code: 'permission-denied' },
  )

  // Saving through the application store migrates the inline representation.
  await store.save(loaded)
  const migrated = (await getDoc(doc(owner.db, chat))).data()
  assert.equal(migrated.schema, 3)
  assert.equal(migrated.messages, undefined)
  assert.deepEqual((await store.get('example')).messages, loaded.messages)
  assert.equal((await getDoc(doc(owner.db, message))).data().content, 'Preserved')
  await assert.rejects(
    setDoc(doc(owner.db, message), { role: 'system', content: 'Invalid', index: 0 }),
    { code: 'permission-denied' },
  )

  // Two independent clients of the same account append from the same revision.
  const second = client('second')
  t.after(() => deleteApp(second.app))
  await signInWithEmailAndPassword(second.auth, email, password)
  const tab = createFirestoreConversationStore(user.uid, second.db)
  const original = { ...loaded, id: 'concurrent' }
  await store.save(original)
  const otherCopy = await tab.get(original.id)
  const append = (c, id) => ({ ...c, messages: [...c.messages, { id, role: 'user', content: id }] })
  await Promise.all([store.save(append(original, 'a')), tab.save(append(otherCopy, 'b'))])
  const combined = await store.get(original.id)
  assert.deepEqual(combined.messages.map(m => m.id).sort(), ['a', 'b', 'message1'])
  const parent = doc(owner.db, `users/${user.uid}/conversations/concurrent`)
  assert.equal((await getDoc(parent)).data().messageCount, 3)
  for (const [index, item] of combined.messages.entries()) {
    assert.equal((await getDoc(doc(parent, 'messages', item.id))).data().index, index)
  }
  await store.remove(original.id)
  await assert.rejects(tab.save(append(otherCopy, 'late')), /deleted/)
  await assert.rejects(setDoc(parent, migrated), { code: 'permission-denied' })
  assert.equal(await tab.get(original.id), null)
  assert.equal((await getDoc(doc(parent, 'messages', 'a'))).exists(), false)
  assert.equal((await getDoc(parent)).data().status, 'deleted')
  const long = { ...loaded, id: 'long', messages: Array.from({ length: 460 },
    (_, index) => ({ id: 'm' + index, role: 'user', content: String(index) })) }
  await store.save(long)
  assert.equal((await tab.get('long')).messages.length, 460)
  await store.remove('long')
  assert.equal(await tab.get('long'), null)

  // A schema 2 client could leave duplicate indices and an outdated count.
  const old = `users/${user.uid}/conversations/old-schema`
  const seed = async (target, fields) => {
    const result = await fetch(`${admin}/${target}`, {
      method: 'PATCH', headers, body: JSON.stringify({ fields }),
    })
    assert.equal(result.status, 200)
  }
  await seed(old, {
    schema: { integerValue: '2' }, messageCount: { integerValue: '1' },
    title: { stringValue: 'Old' }, createdAt: { integerValue: '1' }, updatedAt: { integerValue: '2' },
  })
  for (const id of ['one', 'two']) {
    await seed(`${old}/messages/${id}`, {
      role: { stringValue: 'user' }, content: { stringValue: id }, index: { integerValue: '0' },
    })
  }
  await store.save(append(await store.get('old-schema'), 'three'))
  const repaired = await tab.get('old-schema')
  assert.deepEqual(repaired.messages.map(m => m.id), ['one', 'two', 'three'])
  assert.equal((await getDoc(doc(owner.db, old))).data().messageCount, 3)

  await signOut(other.auth)
  await createUserWithEmailAndPassword(other.auth, `other-${crypto.randomUUID()}@example.test`, password)
  const pending = other.auth.currentUser
  const { normalizeSettings } = await vite.ssrLoadModule('/src/lib/settings.ts')
  const preferences = normalizeSettings({ language: 'ru' })
  const child = (await getDoc(doc(owner.db, message))).data()
  for (const [self, stranger] of [[owner, other], [other, owner]]) {
    const base = `users/${self.auth.currentUser.uid}`
    const prefs = `${base}/preferences/settings`
    const parentPath = `${base}/conversations/owned`
    const childPath = `${parentPath}/messages/message1`
    // A message creation needs a valid parent revision in the same commit.
    const saveChat = (db) => {
      const batch = writeBatch(db)
      batch.set(doc(db, parentPath), migrated)
      batch.set(doc(db, childPath), child)
      return batch.commit()
    }
    await assert.rejects(saveChat(stranger.db), { code: 'permission-denied' })
    await saveChat(self.db)
    await setDoc(doc(self.db, prefs), preferences)
    for (const [path, expected] of [[prefs, preferences], [parentPath, migrated], [childPath, child]]) {
      assert.deepEqual((await getDoc(doc(self.db, path))).data(), expected)
      await assert.rejects(getDoc(doc(stranger.db, path)), { code: 'permission-denied' })
    }
    const next = { ...migrated, title: 'Updated', revision: migrated.revision + 1 }
    for (const [path, data] of [[prefs, preferences], [parentPath, next]]) {
      await assert.rejects(setDoc(doc(stranger.db, path), data), { code: 'permission-denied' })
      await setDoc(doc(self.db, path), data)
    }
  }

  const ownChat = doc(other.db, `users/${pending.uid}/conversations/owned`)
  const mark = await fetch(`${admin}/accountDeletions/${pending.uid}`, {
    method: 'PATCH', headers,
    body: JSON.stringify({ fields: { completed: { booleanValue: false } } }),
  })
  assert.equal(mark.status, 200)
  await assert.rejects(getDoc(ownChat), { code: 'permission-denied' })
  await assert.rejects(setDoc(ownChat, { ...migrated, revision: migrated.revision + 2 }), { code: 'permission-denied' })
  const denied = await fetch(`${backend}/chat/stream`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${await pending.getIdToken()}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({ message: 'Test request' }),
  })
  assert.equal(denied.status, 403)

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

  const remove = (name = config.firestore_database_id) => fetch(`${backend}/account`, {
    method: 'DELETE', headers: { Authorization: `Bearer ${token}`, 'X-Yanka-Database': name },
  })
  assert.equal((await fetch(`${backend}/account`, { method: 'DELETE' })).status, 401)
  assert.equal((await remove('default')).status, 409)
  assert.equal((await getDoc(doc(owner.db, message))).exists(), true)
  const first = await remove()
  assert.equal(first.status, 204, await first.text())
  assert.equal((await remove()).status, 204)
  assert.equal((await fetch(`${admin}/${message}`, { headers })).status, 404)
  assert.equal((await fetch(`${admin}/${chat}`, { headers })).status, 404)
  const blocked = await fetch(`${backend}/chat`, {
    method: 'POST', headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({ message: 'Test request' }),
  })
  assert.ok([401, 403].includes(blocked.status))
  await signOut(owner.auth)
  await assert.rejects(signInWithEmailAndPassword(owner.auth, email, password))
})
