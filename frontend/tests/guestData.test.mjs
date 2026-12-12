import test from 'node:test'
import assert from 'node:assert/strict'
import { databaseName, verifyTarget } from '../src/lib/firebaseTarget.ts'

function storage() {
  const values = new Map()
  return {
    getItem: key => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, value),
    removeItem: key => values.delete(key),
  }
}

function chat(id) {
  return { id, title: id, messages: [{ id: 'm', content: id, role: 'user' }], createdAt: 1, updatedAt: 2 }
}

async function newPage() {
  return import('../src/lib/conversations/localStore.ts?test=' + crypto.randomUUID())
}

test('guest sessions are private by default and do not read the shared archive', async () => {
  globalThis.sessionStorage = storage()
  globalThis.localStorage = storage()
  localStorage.setItem('yanka.conversations.v1', JSON.stringify([chat('old')]))
  const first = await newPage()
  assert.equal(first.hasLocalConversations(), false)
  await first.localConversationStore.save(chat('first'))
  first.bindGuestSession({ uid: 'guest', isAnonymous: true })
  assert.equal(first.readLocalConversations().length, 1)
  assert.equal((await newPage()).hasLocalConversations(), false)
  assert.deepEqual(first.readLegacyArchive(), [chat('old')])
  const copies = []
  await first.transferSelected({ save: async item => copies.push(item) }, new Set(['old']), true)
  assert.equal(copies.length, 1)
  assert.notEqual(copies[0].id, 'old')
  assert.deepEqual(first.readLegacyArchive(), [chat('old')])
  first.clearLegacyArchive()
  assert.equal(first.readLegacyArchive().length, 0)
})

test('opt-in is scoped to the tab, can be revoked and ends on identity change', async () => {
  globalThis.sessionStorage = storage()
  const first = await newPage()
  first.bindGuestSession({ uid: 'one', isAnonymous: true })
  first.setRememberGuestChats(true)
  await first.localConversationStore.save(chat('private'))
  const reload = await newPage()
  assert.deepEqual(reload.readLocalConversations(), [chat('private')])
  reload.setRememberGuestChats(false)
  assert.equal((await newPage()).hasLocalConversations(), false)
  reload.setRememberGuestChats(true)
  reload.bindGuestSession({ uid: 'two', isAnonymous: true })
  assert.equal(reload.hasLocalConversations(), false)
  assert.equal((await newPage()).hasLocalConversations(), false)
})

test('only selected chats move and a failed save keeps the source', async () => {
  globalThis.sessionStorage = storage()
  const page = await newPage()
  page.bindGuestSession({ uid: 'guest', isAnonymous: true })
  for (const id of ['one', 'two', 'three']) await page.localConversationStore.save(chat(id))
  page.bindGuestSession({ uid: 'owner', isAnonymous: false })
  const copies = []
  const store = { save: async item => {
    if (item.title === 'two') throw new Error('offline')
    copies.push(item)
  } }
  await page.transferSelected(store, new Set(), false)
  assert.equal(copies.length, 0)
  await assert.rejects(page.transferSelected(store, new Set(['one', 'two']), false, 'owner'), /offline/)
  assert.equal(page.shouldOfferMigration('owner'), true)
  assert.equal(copies.length, 1)
  assert.notEqual(copies[0].id, 'one')
  assert.notEqual(copies[0].messages[0].id, 'm')
  assert.deepEqual(page.readLocalConversations().map(c => c.title), ['two', 'three'])
  await page.transferSelected(store, new Set(['three']), false, 'owner')
  assert.deepEqual(page.readLocalConversations().map(c => c.title), ['two'])
  assert.equal(page.shouldOfferMigration('owner'), false)
  page.bindGuestSession(null)
  assert.equal(page.hasLocalConversations(), false)
})

test('database names and public configuration must match exactly', () => {
  const config = {
    firebase_project_id: 'demo-yanka', firestore_database_id: '(default)',
    knowledge_enabled: true, language_rules_enabled: false,
  }
  assert.equal(databaseName(' '), '(default)')
  assert.equal(databaseName('default'), 'default')
  assert.deepEqual(verifyTarget(config, 'demo-yanka', ''), {
    knowledge_enabled: true, language_rules_enabled: false,
  })
  assert.throws(() => verifyTarget(config, 'demo-yanka', 'default'))
  assert.throws(() => verifyTarget(config, 'demo-other', ''))
  assert.throws(() => verifyTarget({ ...config, knowledge_enabled: 'false' }, 'demo-yanka'))
})

test('a failed tab write remains recoverable and a failed delete leaves the chat intact', async () => {
  globalThis.sessionStorage = storage()
  const page = await newPage()
  const store = page.localConversationStore
  page.setRememberGuestChats(true)
  const set = sessionStorage.setItem
  sessionStorage.setItem = () => { throw new Error('full') }
  await assert.rejects(store.save(chat('reply')), /full/)
  assert.deepEqual(await store.get('reply'), chat('reply'))
  await assert.rejects(store.remove('reply'), /full/)
  assert.deepEqual(await store.get('reply'), chat('reply'))
  sessionStorage.setItem = set
  await store.save(await store.get('reply'))
  assert.deepEqual(await (await newPage()).localConversationStore.get('reply'), chat('reply'))
})

test('interrupted imports reuse the same target chat and message IDs on retry', async () => {
  globalThis.sessionStorage = storage()
  const page = await newPage()
  await page.localConversationStore.save(chat('transfer'))
  const attempts = []
  const destination = { save: async copy => {
    attempts.push(copy)
    if (attempts.length === 1) throw Error('interrupted')
  } }
  const transfer = () => page.transferSelected(destination, new Set(['transfer']), false)
  await assert.rejects(transfer(), /interrupted/)
  await transfer()
  assert.deepEqual(attempts[0], attempts[1])
  assert.equal(page.hasLocalConversations(), false)
})


test('deferral applies to this tab and batch only and allows manual transfer', async () => {
  const tab = storage()
  globalThis.sessionStorage = tab
  const page = await newPage()
  const owner = { uid: 'owner', isAnonymous: false }
  page.bindGuestSession({ uid: 'guest', isAnonymous: true })
  page.setRememberGuestChats(true)
  await page.localConversationStore.save(chat('first'))
  page.bindGuestSession(owner)
  assert.equal(page.shouldOfferMigration(owner.uid), true)
  page.deferMigration(owner.uid)
  const reload = await newPage()
  assert.equal(reload.shouldOfferMigration(owner.uid), false)
  globalThis.sessionStorage = storage()
  const adjacent = await newPage()
  adjacent.setRememberGuestChats(true)
  await adjacent.localConversationStore.save(chat('adjacent'))
  const adjacentTab = sessionStorage
  globalThis.sessionStorage = tab
  const copies = []
  await reload.transferSelected({ save: async copy => copies.push(copy) }, new Set(['first']), false)
  assert.equal(copies.length, 1)
  assert.equal(reload.hasLocalConversations(), false)
  reload.bindGuestSession(null)
  reload.bindGuestSession({ uid: 'next', isAnonymous: true })
  await reload.localConversationStore.save(chat('second'))
  reload.bindGuestSession(owner)
  assert.equal(reload.shouldOfferMigration(owner.uid), true)
  globalThis.sessionStorage = adjacentTab
  assert.deepEqual((await newPage()).readLocalConversations(), [chat('adjacent')])
})

test('a guest edit during transfer survives and triggers a new offer', async () => {
  globalThis.sessionStorage = storage()
  const page = await newPage()
  await page.localConversationStore.save(chat('original'))
  page.bindGuestSession({ uid: 'owner', isAnonymous: false })
  page.deferMigration('owner')
  const updated = { ...chat('original'), updatedAt: 3 }
  const store = { save: async () => page.localConversationStore.save(updated) }
  await page.transferSelected(store, new Set(['original']), false, 'owner')
  assert.deepEqual(page.readLocalConversations(), [updated])
  assert.equal(page.shouldOfferMigration('owner'), true)
})
