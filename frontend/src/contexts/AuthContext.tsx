import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import {
  EmailAuthProvider,
  GoogleAuthProvider,
  createUserWithEmailAndPassword,
  onAuthStateChanged,
  reauthenticateWithCredential,
  reauthenticateWithPopup,
  sendEmailVerification,
  sendPasswordResetEmail,
  signInWithEmailAndPassword,
  signInWithPopup,
  signInAnonymously,
  signOut,
  updatePassword,
  updateProfile,
  type User,
} from 'firebase/auth'
import { doc, setDoc } from 'firebase/firestore'
import { firebaseAuth, firestore, isFirebaseConfigured } from '../firebase'
import { loadSettings } from '../lib/settings'

export class FirebaseNotConfiguredError extends Error {
  code = 'auth/firebase-missing'

  constructor() {
    super('Firebase is not configured')
    this.name = 'FirebaseNotConfiguredError'
  }
}

type AuthContextValue = {
  user: User | null
  displayName: string
  emailVerified: boolean
  accountDeleted: boolean
  loading: boolean
  configured: boolean
  getChatIdToken: () => Promise<string>
  signIn: (email: string, password: string) => Promise<void>
  signUp: (email: string, password: string, name: string) => Promise<void>
  signInWithGoogle: () => Promise<void>
  resetPassword: (email: string) => Promise<void>
  signOutUser: () => Promise<void>
  updateDisplayName: (name: string) => Promise<void>
  sendVerificationEmail: () => Promise<void>
  refreshUser: () => Promise<boolean>
  changePassword: (currentPassword: string, newPassword: string) => Promise<void>
  deleteAccount: (password?: string) => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)

function getAuthInstance() {
  if (!firebaseAuth) throw new FirebaseNotConfiguredError()
  return firebaseAuth
}

function createAuthError(code: string) {
  const error = new Error(code) as Error & { code: string }
  error.code = code
  return error
}

const CUSTOM_AUTH_MAIL = import.meta.env.VITE_CUSTOM_AUTH_MAIL === 'true'

async function requestCustomMail(action: 'verify' | 'reset', payload: object, token?: string) {
  const response = await fetch(`/api/v1/mail/${action}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ ...payload, locale: loadSettings().language }),
  })
  if (!response.ok) throw createAuthError('auth/mail-unavailable')
}

async function requestVerification(user: User) {
  if (CUSTOM_AUTH_MAIL) {
    await requestCustomMail('verify', {}, await user.getIdToken())
  } else {
    getAuthInstance().languageCode = loadSettings().language
    await sendEmailVerification(user)
  }
}

function syncProfile(user: User) {
  if (!firestore || user.isAnonymous) return

  void setDoc(
    doc(firestore, 'users', user.uid),
    {
      displayName: user.displayName ?? '',
      email: user.email ?? '',
      photoURL: user.photoURL ?? '',
      updatedAt: Date.now(),
    },
    { merge: true },
  ).catch(() => undefined)
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [displayName, setDisplayName] = useState('')
  const [emailVerified, setEmailVerified] = useState(false)
  const [accountDeleted, setAccountDeleted] = useState(false)
  const [loading, setLoading] = useState(Boolean(firebaseAuth))

  useEffect(() => {
    if (!firebaseAuth) return undefined

    return onAuthStateChanged(firebaseAuth, (nextUser) => {
      setUser(nextUser)
      setDisplayName(nextUser?.displayName ?? '')
      setEmailVerified(nextUser?.emailVerified ?? false)
      setLoading(false)
      if (nextUser) {
        setAccountDeleted(false)
        syncProfile(nextUser)
      }
    })
  }, [])

  const signIn = useCallback(async (email: string, password: string) => {
    const auth = getAuthInstance()
    await signInWithEmailAndPassword(auth, email.trim(), password)
  }, [])

  const signUp = useCallback(async (email: string, password: string, name: string) => {
    const auth = getAuthInstance()
    const result = await createUserWithEmailAndPassword(auth, email.trim(), password)
    const trimmedName = name.trim()

    if (trimmedName) {
      await updateProfile(result.user, { displayName: trimmedName })
      setDisplayName(trimmedName)
      syncProfile(result.user)
    }

    void requestVerification(result.user).catch(() => undefined)
  }, [])

  const signInWithGoogle = useCallback(async () => {
    const auth = getAuthInstance()
    const provider = new GoogleAuthProvider()
    provider.setCustomParameters({ prompt: 'select_account' })
    await signInWithPopup(auth, provider)
  }, [])

  const getChatIdToken = useCallback(async () => {
    const auth = getAuthInstance()
    const currentUser = auth.currentUser ?? (await signInAnonymously(auth)).user
    return currentUser.getIdToken()
  }, [])

  const resetPassword = useCallback(async (email: string) => {
    const auth = getAuthInstance()
    if (CUSTOM_AUTH_MAIL) {
      await requestCustomMail('reset', { email: email.trim() })
    } else {
      auth.languageCode = loadSettings().language
      try {
        await sendPasswordResetEmail(auth, email.trim())
      } catch (error) {
        const code = error && typeof error === 'object' && 'code' in error ? error.code : undefined
        if (code !== 'auth/user-not-found' && code !== 'auth/user-disabled') throw error
      }
    }
  }, [])

  const signOutUser = useCallback(async () => {
    const auth = getAuthInstance()
    await signOut(auth)
    setAccountDeleted(false)
  }, [])

  const updateDisplayName = useCallback(async (name: string) => {
    const auth = getAuthInstance()
    if (!auth.currentUser) throw new FirebaseNotConfiguredError()

    const trimmedName = name.trim()
    await updateProfile(auth.currentUser, { displayName: trimmedName })
    setDisplayName(trimmedName)
    syncProfile(auth.currentUser)
  }, [])

  const sendVerificationEmail = useCallback(async () => {
    const auth = getAuthInstance()
    if (!auth.currentUser) throw new FirebaseNotConfiguredError()
    await requestVerification(auth.currentUser)
  }, [])

  const refreshUser = useCallback(async () => {
    const auth = getAuthInstance()
    if (!auth.currentUser) return false

    await auth.currentUser.reload()
    setUser(auth.currentUser)
    setDisplayName(auth.currentUser.displayName ?? '')
    setEmailVerified(auth.currentUser.emailVerified)
    return auth.currentUser.emailVerified
  }, [])

  const changePassword = useCallback(async (currentPassword: string, newPassword: string) => {
    const auth = getAuthInstance()
    const currentUser = auth.currentUser
    if (!currentUser || !currentUser.email) throw new FirebaseNotConfiguredError()

    const credential = EmailAuthProvider.credential(currentUser.email, currentPassword)
    await reauthenticateWithCredential(currentUser, credential)
    await updatePassword(currentUser, newPassword)
  }, [])

  const deleteAccount = useCallback(async (password?: string) => {
    const auth = getAuthInstance()
    const currentUser = auth.currentUser
    if (!currentUser) throw new FirebaseNotConfiguredError()

    const hasPassword = currentUser.providerData.some((provider) => provider.providerId === 'password')
    const hasGoogle = currentUser.providerData.some((provider) => provider.providerId === 'google.com')

    if (hasPassword && password) {
      if (!currentUser.email) throw createAuthError('auth/missing-password')
      const credential = EmailAuthProvider.credential(currentUser.email, password)
      await reauthenticateWithCredential(currentUser, credential)
    } else if (hasGoogle) {
      const provider = new GoogleAuthProvider()
      provider.setCustomParameters({ prompt: 'select_account' })
      await reauthenticateWithPopup(currentUser, provider)
    } else if (hasPassword) {
      throw createAuthError('auth/missing-password')
    } else {
      throw createAuthError('auth/operation-not-allowed')
    }

    if (auth.currentUser?.uid !== currentUser.uid) {
      throw createAuthError('auth/user-mismatch')
    }

    const token = await currentUser.getIdToken(true)
    const request = () => fetch('/api/v1/account', {
      method: 'DELETE',
      headers: { Authorization: `Bearer ${token}` },
    })
    let response = await request().catch(() => undefined)
    if (!response || response.status >= 500) response = await request().catch(() => undefined)
    if (response?.status === 403) throw createAuthError('auth/requires-recent-login')
    if (response?.status === 503) {
      const body: unknown = await response.json().catch(() => undefined)
      if (body && typeof body === 'object' && 'detail' in body && body.detail === 'account_cleanup_unavailable') {
        throw createAuthError('auth/account-cleanup-unavailable')
      }
    }
    if (response?.status !== 204) throw createAuthError('auth/account-cleanup-incomplete')

    setAccountDeleted(true)
    if (auth.currentUser?.uid === currentUser.uid) await signOut(auth)
    setUser(null)
    setDisplayName('')
    setEmailVerified(false)
  }, [])

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      displayName: displayName || user?.displayName || user?.email?.split('@')[0] || '',
      emailVerified,
      accountDeleted,
      loading,
      configured: isFirebaseConfigured,
      getChatIdToken,
      signIn,
      signUp,
      signInWithGoogle,
      resetPassword,
      signOutUser,
      updateDisplayName,
      sendVerificationEmail,
      refreshUser,
      changePassword,
      deleteAccount,
    }),
    [
      user,
      displayName,
      emailVerified,
      accountDeleted,
      loading,
      getChatIdToken,
      signIn,
      signUp,
      signInWithGoogle,
      resetPassword,
      signOutUser,
      updateDisplayName,
      sendVerificationEmail,
      refreshUser,
      changePassword,
      deleteAccount,
    ],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used inside AuthProvider')
  return context
}
