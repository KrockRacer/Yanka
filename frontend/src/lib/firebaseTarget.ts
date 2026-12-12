import type { FirebaseApp } from 'firebase/app'
import { getFirestore } from 'firebase/firestore'

export function databaseName(database?: string) {
  return database?.trim() || '(default)'
}

export function configuredFirestore(app: FirebaseApp, database?: string) {
  const name = databaseName(database)
  return name === '(default)' ? getFirestore(app) : getFirestore(app, name)
}

export type Features = { knowledge_enabled: boolean, language_rules_enabled: boolean }

export function verifyTarget(config: unknown, project?: string, database?: string): Features {
  if (
    !project || !config || typeof config !== 'object' ||
    !('firebase_project_id' in config) || config.firebase_project_id !== project ||
    !('firestore_database_id' in config) || config.firestore_database_id !== databaseName(database) ||
    !('knowledge_enabled' in config) || typeof config.knowledge_enabled !== 'boolean' ||
    !('language_rules_enabled' in config) || typeof config.language_rules_enabled !== 'boolean'
  ) throw new Error('Firebase configuration mismatch')
  return {
    knowledge_enabled: config.knowledge_enabled,
    language_rules_enabled: config.language_rules_enabled,
  }
}
