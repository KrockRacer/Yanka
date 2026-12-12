import { getApps, initializeApp, type FirebaseApp } from 'firebase/app'
import { getAuth } from 'firebase/auth'
import { configuredFirestore, databaseName, verifyTarget, type Features } from './lib/firebaseTarget'

const firebaseConfig = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY as string | undefined,
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN as string | undefined,
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID as string | undefined,
  storageBucket: import.meta.env.VITE_FIREBASE_STORAGE_BUCKET as string | undefined,
  messagingSenderId: import.meta.env.VITE_FIREBASE_MESSAGING_SENDER_ID as string | undefined,
  appId: import.meta.env.VITE_FIREBASE_APP_ID as string | undefined,
}

export const firestoreDatabaseId = databaseName(import.meta.env.VITE_FIREBASE_FIRESTORE_DATABASE_ID)
export let serviceFeatures: Features | null = null

export async function checkService() {
  const response = await fetch('/api/v1/config', {
    cache: 'no-store', signal: AbortSignal.timeout(10000),
  })
  if (!response.ok || app?.options.projectId !== firebaseConfig.projectId) {
    throw new Error('Firebase configuration unavailable')
  }
  serviceFeatures = verifyTarget(await response.json(), firebaseConfig.projectId, firestoreDatabaseId)
}

export const isFirebaseConfigured = Boolean(
  firebaseConfig.apiKey &&
  firebaseConfig.authDomain &&
  firebaseConfig.projectId &&
  firebaseConfig.appId,
)

let app: FirebaseApp | null = null

if (isFirebaseConfigured) {
  app = getApps()[0] ?? initializeApp(firebaseConfig)
}

export const firebaseAuth = app ? getAuth(app) : null
export const firestore = app ? configuredFirestore(app, firestoreDatabaseId) : null
export const auth = firebaseAuth
export const db = firestore
export default app
