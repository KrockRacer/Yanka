import { existsSync, readFileSync } from 'node:fs'
import { parseEnv } from 'node:util'
import { loadEnv } from 'vite'

const read = path => readFileSync(new URL(path, import.meta.url), 'utf8')
const server = existsSync(new URL('../.env', import.meta.url)) ? parseEnv(read('../.env')) : {}
const client = loadEnv('production', process.cwd(), 'VITE_FIREBASE_')
const project = client.VITE_FIREBASE_PROJECT_ID
const database = client.VITE_FIREBASE_FIRESTORE_DATABASE_ID?.trim() || '(default)'
const rules = JSON.parse(read('../firebase.json')).firestore
const target = JSON.parse(read('../.firebaserc')).projects.default
const apiProject = (process.env.FIREBASE_PROJECT_ID ?? server.FIREBASE_PROJECT_ID)?.trim()
const apiDatabase = (process.env.FIRESTORE_DATABASE_ID ?? server.FIRESTORE_DATABASE_ID)?.trim() || '(default)'
const release = process.argv.includes('--release')
if (rules.database !== database || rules.rules !== 'firestore.rules' ||
    (project && target !== project) || (apiProject && (project !== apiProject || database !== apiDatabase)) ||
    (release && (!apiProject || !project || !client.VITE_FIREBASE_API_KEY ||
      !client.VITE_FIREBASE_APP_ID || !client.VITE_FIREBASE_AUTH_DOMAIN))) {
  throw new Error('Check the Firebase project, database and rules in the client, API and Firebase CLI.')
}
if (!apiProject || !project) console.warn('Firebase deployment not verified. Run npm run check:firebase before release.')
