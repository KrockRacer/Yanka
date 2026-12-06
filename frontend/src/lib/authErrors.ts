import type { PageText } from '../i18n.pages'

type ErrorWithCode = {
  code?: unknown
}

export function getAuthErrorMessage(error: unknown, text: PageText): string {
  const code =
    error && typeof error === 'object' && 'code' in error
      ? String((error as ErrorWithCode).code ?? '')
      : ''

  switch (code) {
    case 'auth/account-cleanup-incomplete':
      return text.profileDeleteIncomplete
    case 'auth/account-cleanup-unavailable':
      return text.profileDeleteUnavailable
    case 'auth/invalid-email':
      return text.errors.invalidEmail
    case 'auth/user-disabled':
      return text.errors.userDisabled
    case 'auth/user-not-found':
      return text.errors.userNotFound
    case 'auth/wrong-password':
      return text.errors.wrongPassword
    case 'auth/invalid-credential':
    case 'auth/invalid-login-credentials':
      return text.errors.invalidCredential
    case 'auth/email-already-in-use':
    case 'auth/account-exists-with-different-credential':
      return text.errors.emailInUse
    case 'auth/weak-password':
      return text.errors.weakPassword
    case 'auth/too-many-requests':
      return text.errors.tooManyRequests
    case 'auth/popup-closed-by-user':
    case 'auth/cancelled-popup-request':
      return text.errors.popupClosed
    case 'auth/popup-blocked':
      return text.errors.popupBlocked
    case 'auth/operation-not-allowed':
      return text.errors.operationNotAllowed
    case 'auth/network-request-failed':
      return text.errors.network
    case 'auth/missing-password':
      return text.errors.missingPassword
    case 'auth/requires-recent-login':
      return text.errors.reauthRequired
    case 'auth/firebase-missing':
      return text.errors.firebaseMissing
    default:
      return text.errors.generic
  }
}
