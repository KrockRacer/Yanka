import { useCallback, useEffect, useLayoutEffect, useRef, useState, type FormEvent } from 'react'
import { ArrowUp, Code2, Lightbulb, Sparkles, Square } from 'lucide-react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import MessageContent from '../components/MessageContent'
import Zorka from '../components/Zorka'
import { useChats } from '../contexts/ChatsContext'
import { useAuth } from '../contexts/AuthContext'
import { useSettings } from '../contexts/SettingsContext'
import { useMediaQuery } from '../hooks/useMediaQuery'
import { getUiText } from '../i18n'
import { getPageText } from '../i18n.pages'
import { buildChatHistory, MAX_MESSAGE_CHARS } from '../lib/chatHistory'
import { knowledgeAppendix, knowledgeLabels } from '../lib/knowledge'
import { chatStatus } from '../lib/chatStatus'
import { privacy } from '../lib/privacy'
import { rememberGuestChats } from '../lib/conversations/localStore'
import { serviceFeatures } from '../firebase'
import { generateId } from '../lib/ids'
import {
  getServerErrorInfo,
  getServerLimit,
  getServerRemaining,
  parseSSEBlock,
  parseServerErrorResponse,
} from '../lib/sse'
import type { ChatErrorState, Conversation, Message, SSEEvent } from '../lib/types'

const API_URL = '/api/v1/chat/stream'
const FIRST_EVENT_TIMEOUT_MS = 30_000
const TOTAL_TIMEOUT_MS = 120_000
const INITIAL_SAVE_GRACE_MS = 1200
const SCROLL_STICK_THRESHOLD = 80

type ChatRequestSnapshot = {
  text: string
  rawText: string
  previousMessages: Message[]
  previousChat: Conversation
  baseChat: Conversation
}

function isAbortError(reason: unknown): boolean {
  return Boolean(
    reason &&
    typeof reason === 'object' &&
    'name' in reason &&
    reason.name === 'AbortError',
  )
}

function createDraftConversation(): Conversation {
  const now = Date.now()
  return {
    id: generateId(),
    title: '',
    messages: [],
    createdAt: now,
    updatedAt: now,
  }
}

function isLastInGroup(messages: Message[], index: number): boolean {
  return messages[index + 1]?.role !== messages[index].role
}

function getErrorCode(reason: unknown): string | undefined {
  if (!reason || typeof reason !== 'object' || !('code' in reason)) return undefined
  return typeof reason.code === 'string' ? reason.code : undefined
}

function classifyAuthFailure(reason: unknown): NonNullable<ChatErrorState['auth']> {
  const code = getErrorCode(reason)
  console.error('Chat authentication failed', { code })

  if (code === 'auth/network-request-failed' || code === 'auth/timeout') return 'network'
  if (code === 'auth/too-many-requests') return 'rateLimit'
  return 'other'
}

function getApiErrorMessage(status: number | undefined, t: ReturnType<typeof getUiText>): string {
  if (status === 400 || status === 422) return t.apiErrorBadRequest
  if (status === 401 || status === 403) return t.apiErrorUnauthorized
  if (status === 429) return t.apiErrorRateLimit
  if (status !== undefined && status >= 500) return t.apiErrorServer
  return t.apiErrorOther
}

function getCodeErrorMessage(
  code: string | undefined,
  t: ReturnType<typeof getUiText>,
): string | undefined {
  switch (code) {
    case 'model_unavailable': return t.errorModelUnavailable
    case 'quota_exceeded': return t.errorQuotaExceeded
    case 'llm_unavailable': return t.errorLlmUnavailable
    case 'provider_request_error': return t.apiErrorBadRequest
    case 'provider_auth_error': return t.errorProviderAuthError
    case 'llm_timeout': return t.errorLlmTimeout
    case 'rate_limited': return t.errorRateLimited
    case 'daily_limit_reached': return t.errorDailyLimitReached
    case 'guest_ip_limit': return t.errorGuestIpLimit
    case 'daily_capacity_reached': return t.errorDailyCapacity
    case 'service_paused': return t.errorServicePaused
    case 'concurrent_request': return t.errorConcurrentRequest
    case 'service_unavailable': return t.errorServiceUnavailable
    case 'guest_limit': return t.guestLimitTitle
    default: return undefined
  }
}

export default function ChatPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const { getChatIdToken, user } = useAuth()
  const { getConversation, saveConversation, saves, retrySave } = useChats()
  const { settings } = useSettings()
  const prefersReducedMotion = useMediaQuery('(prefers-reduced-motion: reduce)')
  const isFinePointer = useMediaQuery('(pointer: fine)')
  const canSmoothScroll = settings.animations && !prefersReducedMotion
  const t = getUiText(settings.language)
  const [searchingKnowledge, setSearchingKnowledge] = useState<'wikipedia' | 'language' | null>(null)
  const notice = privacy[settings.language]
  const pageText = getPageText(settings.language)

  const [activeChat, setActiveChat] = useState<Conversation>(createDraftConversation)
  const [loadingChat, setLoadingChat] = useState(Boolean(id))
  const [loadError, setLoadError] = useState(false)
  const [loadAttempt, setLoadAttempt] = useState(0)
  const [copyStatus, setCopyStatus] = useState<'copied' | 'copyError' | null>(null)
  const statusText = chatStatus[settings.language]
  const saveState = saves.get(activeChat.id)
  const [notFound, setNotFound] = useState(false)
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<ChatErrorState | null>(null)
  const [canRetry, setCanRetry] = useState(false)
  const [answerAnnouncement, setAnswerAnnouncement] = useState('')
  const [remaining, setRemaining] = useState<number | null>(null)
  const [guestLimit, setGuestLimit] = useState<number | null>(null)
  const [guestLimitReached, setGuestLimitReached] = useState(false)
  const [retryLocked, setRetryLocked] = useState(false)

  const conversationRef = useRef<HTMLDivElement>(null)
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const stickRef = useRef(true)
  const scrollFrameRef = useRef<number | null>(null)
  const pendingScrollBehaviorRef = useRef<ScrollBehavior | null>(null)
  const smoothScrollRef = useRef(false)
  const scrollChatIdRef = useRef(activeChat.id)
  const [newMessageIds, setNewMessageIds] = useState<ReadonlySet<string>>(() => new Set())
  const [showJump, setShowJump] = useState(false)
  const controllerRef = useRef<AbortController | null>(null)
  const stopRequestedRef = useRef(false)
  const requestIdRef = useRef(0)
  const activeChatIdRef = useRef<string | null>(activeChat.id)
  const lastRequestRef = useRef<ChatRequestSnapshot | null>(null)
  const justCreatedRef = useRef<string | null>(null)
  const activeChatRef = useRef(activeChat)
  const getConversationRef = useRef(getConversation)
  const retryTimerRef = useRef<number | undefined>(undefined)

  const isAnonymous = user?.isAnonymous ?? true
  const savedLabel = isAnonymous
    ? (rememberGuestChats() ? statusText.tab : statusText.memory)
    : statusText.saved
  const guestLimitBlocked = isAnonymous && guestLimitReached
  const showRemaining = !loading && isAnonymous && remaining !== null && remaining <= 3

  useEffect(() => {
    activeChatRef.current = activeChat
  }, [activeChat])

  useEffect(() => {
    getConversationRef.current = getConversation
  }, [getConversation])

  const clearRetryLock = useCallback(() => {
    if (retryTimerRef.current !== undefined) {
      window.clearTimeout(retryTimerRef.current)
      retryTimerRef.current = undefined
    }
    setRetryLocked(false)
  }, [])

  const lockRetry = useCallback((seconds: number) => {
    if (!Number.isFinite(seconds) || seconds <= 0) return

    if (retryTimerRef.current !== undefined) {
      window.clearTimeout(retryTimerRef.current)
    }

    setRetryLocked(true)
    retryTimerRef.current = window.setTimeout(() => {
      retryTimerRef.current = undefined
      setRetryLocked(false)
    }, seconds * 1000)
  }, [])

  function applyUsage(data: unknown) {
    const nextLimit = getServerLimit(data)
    const nextRemaining = getServerRemaining(data)

    if (nextLimit !== undefined) setGuestLimit(nextLimit)

    setRemaining(nextRemaining ?? null)
    setGuestLimitReached(nextRemaining === 0)
  }

  useEffect(() => () => {
    if (retryTimerRef.current !== undefined) {
      window.clearTimeout(retryTimerRef.current)
    }
  }, [])

  useEffect(() => {
    if (!user?.isAnonymous) {
      setGuestLimitReached(false)
      setGuestLimit(null)
      setRemaining(null)
    }
  }, [user])

  const cancelScheduledScroll = useCallback(() => {
    if (scrollFrameRef.current !== null) {
      window.cancelAnimationFrame(scrollFrameRef.current)
      scrollFrameRef.current = null
    }
    pendingScrollBehaviorRef.current = null
  }, [])

  const markNewMessage = useCallback((id: string) => {
    setNewMessageIds((current) => {
      const next = new Set(current)
      next.add(id)
      return next
    })
  }, [setNewMessageIds])

  const resizeTextarea = useCallback(() => {
    const textarea = textareaRef.current
    if (!textarea) return

    textarea.style.height = 'auto'
    const maxHeight = Number.parseFloat(window.getComputedStyle(textarea).maxHeight)
    const nextHeight = Number.isFinite(maxHeight)
      ? Math.min(textarea.scrollHeight, maxHeight)
      : textarea.scrollHeight

    textarea.style.height = `${nextHeight}px`
    textarea.style.overflowY = textarea.scrollHeight > nextHeight ? 'auto' : 'hidden'
  }, [])

  useLayoutEffect(() => {
    resizeTextarea()
  }, [input, resizeTextarea])

  useEffect(() => {
    window.addEventListener('resize', resizeTextarea)
    return () => window.removeEventListener('resize', resizeTextarea)
  }, [resizeTextarea])

  const scheduleConversationScroll = useCallback((behavior: ScrollBehavior) => {
    if (!stickRef.current) return

    const nextBehavior: ScrollBehavior =
      behavior === 'smooth' && canSmoothScroll ? 'smooth' : 'auto'

    pendingScrollBehaviorRef.current =
      pendingScrollBehaviorRef.current === 'smooth' ? 'smooth' : nextBehavior

    if (scrollFrameRef.current !== null) return

    scrollFrameRef.current = window.requestAnimationFrame(() => {
      scrollFrameRef.current = null
      const element = conversationRef.current
      const pendingBehavior = pendingScrollBehaviorRef.current
      pendingScrollBehaviorRef.current = null

      if (!element || !stickRef.current) return
      element.scrollTo({
        top: element.scrollHeight,
        behavior: pendingBehavior ?? 'auto',
      })
    })
  }, [canSmoothScroll])

  function isCurrentRequest(requestId: number, chatId: string): boolean {
    return requestIdRef.current === requestId && activeChatIdRef.current === chatId
  }

  const isGuestLimitError = error?.kind === 'server' && error.code === 'guest_limit'
  const errorMessage = error && !isGuestLimitError && (error.kind === 'server'
    ? getCodeErrorMessage(error.code, t) ?? error.detail ?? t.serverFallback
    : error.kind === 'api'
      ? getApiErrorMessage(error.status, t)
      : error.kind === 'auth'
        ? (error.auth === 'network'
            ? t.authNetwork
            : error.auth === 'rateLimit' ? t.authRateLimit : t.authFailed)
        : error.kind === 'timeout'
          ? (error.phase === 'firstEvent' ? t.timeoutFirstEvent : t.timeoutOverall)
          : t[error.kind])

  useEffect(() => {
    setLoadError(false)
    setCopyStatus(null)
    if (id && justCreatedRef.current === id) {
      justCreatedRef.current = null
      activeChatIdRef.current = id
      setLoadingChat(false)
      setNotFound(false)
      return
    }

    requestIdRef.current += 1
    activeChatIdRef.current = null
    controllerRef.current?.abort()
    controllerRef.current = null
    stopRequestedRef.current = false
    cancelScheduledScroll()
    smoothScrollRef.current = false
    setNewMessageIds(new Set())
    setAnswerAnnouncement('')
    setLoading(false)
    setError(null)
    setInput('')
    lastRequestRef.current = null
    setCanRetry(false)
    clearRetryLock()
    stickRef.current = true
    setShowJump(false)

    if (!id) {
      const draft = createDraftConversation()
      activeChatIdRef.current = draft.id
      setActiveChat(draft)
      setLoadingChat(false)
      setNotFound(false)
      return
    }

    let cancelled = false
    const loadRequestId = requestIdRef.current
    setLoadingChat(true)
    setNotFound(false)

    void getConversationRef.current(id)
      .then((conversation) => {
        if (cancelled || requestIdRef.current !== loadRequestId) return

        if (!conversation) {
          activeChatIdRef.current = null
          setNotFound(true)
          setLoadingChat(false)
          return
        }

        activeChatIdRef.current = conversation.id
        setActiveChat(conversation)
        setLoadingChat(false)
      })
      .catch(() => {
        if (cancelled || requestIdRef.current !== loadRequestId) return
        activeChatIdRef.current = null
        setLoadError(true)
        setLoadingChat(false)
      })

    return () => {
      cancelled = true
    }
  }, [id, loadAttempt, cancelScheduledScroll, clearRetryLock])

  useEffect(() => () => {
    requestIdRef.current += 1
    activeChatIdRef.current = null
    controllerRef.current?.abort()
    cancelScheduledScroll()
  }, [cancelScheduledScroll])

  useLayoutEffect(() => {
    const element = conversationRef.current
    if (!element || scrollChatIdRef.current === activeChat.id) return

    scrollChatIdRef.current = activeChat.id
    cancelScheduledScroll()
    smoothScrollRef.current = false
    stickRef.current = true
    setShowJump(false)
    element.scrollTop = element.scrollHeight
  }, [activeChat.id, cancelScheduledScroll])

  // Автопрокрутка только если человек и так внизу. Если он пролистал вверх
  // во время генерации, чат его не дёргает, а появляется кнопка «вниз».
  useEffect(() => {
    const shouldSmooth = smoothScrollRef.current
    smoothScrollRef.current = false

    if (!stickRef.current) {
      if (activeChat.messages.length > 0) setShowJump(true)
      return
    }

    setShowJump(false)
    scheduleConversationScroll(shouldSmooth ? 'smooth' : 'auto')
  }, [activeChat, scheduleConversationScroll])

  function handleConversationScroll() {
    const element = conversationRef.current
    if (!element) return
    const distance = element.scrollHeight - element.scrollTop - element.clientHeight
    const atBottom = distance <= SCROLL_STICK_THRESHOLD
    stickRef.current = atBottom
    setShowJump(!atBottom && activeChat.messages.length > 0)
  }

  function scrollToBottom() {
    const element = conversationRef.current
    if (!element) return
    stickRef.current = true
    setShowJump(false)
    cancelScheduledScroll()
    element.scrollTo({
      top: element.scrollHeight,
      behavior: canSmoothScroll ? 'smooth' : 'auto',
    })
  }

  const jumpLabel = t.scrollToBottom

  async function requestAnswer(snapshot: ChatRequestSnapshot, animateNewMessages: boolean) {
    const { text, previousMessages, baseChat } = snapshot
    const baseMessages = baseChat.messages
    const chatId = baseChat.id
    const requestId = ++requestIdRef.current
    const isCurrent = () => isCurrentRequest(requestId, chatId)
    const assistantId = generateId()

    stopRequestedRef.current = false
    setSearchingKnowledge(null)
    setAnswerAnnouncement('')
    if (animateNewMessages) markNewMessage(assistantId)

    activeChatIdRef.current = chatId
    setActiveChat({
      ...baseChat,
      messages: [...baseMessages, { id: assistantId, role: 'assistant', content: '' }],
    })
    setError(null)
    setLoading(true)
    clearRetryLock()

    setCopyStatus(null)
    const controller = new AbortController()
    controllerRef.current = controller
    const { signal } = controller
    function checkActive() {
      signal.throwIfAborted()
      if (!isCurrent()) throw new DOMException('Chat changed', 'AbortError')
    }
    let answer = ''
    let appendix = ''
    let receivedDoneEvent = false
    let reservedUsage: unknown
    let timeoutPhase: 'firstEvent' | 'overall' | null = null
    let firstEventTimer: number | undefined
    let totalTimer: number | undefined

    function clearFirstEventTimer() {
      if (firstEventTimer !== undefined) {
        window.clearTimeout(firstEventTimer)
        firstEventTimer = undefined
      }
    }

    function clearTimers() {
      clearFirstEventTimer()
      if (totalTimer !== undefined) {
        window.clearTimeout(totalTimer)
        totalTimer = undefined
      }
    }

    function abortForTimeout(phase: 'firstEvent' | 'overall') {
      if (timeoutPhase || stopRequestedRef.current) return
      timeoutPhase = phase
      controller.abort()
    }

    firstEventTimer = window.setTimeout(
      () => abortForTimeout('firstEvent'),
      FIRST_EVENT_TIMEOUT_MS,
    )
    totalTimer = window.setTimeout(
      () => abortForTimeout('overall'),
      TOTAL_TIMEOUT_MS,
    )

    function updateAssistantMessage(content: string) {
      setActiveChat((current) => {
        if (!isCurrent() || current.id !== chatId) return current

        const messages = [...current.messages]
        const lastIndex = messages.length - 1

        if (messages[lastIndex]?.role === 'assistant') {
          messages[lastIndex] = { ...messages[lastIndex], content }
        }

        return { ...current, messages, updatedAt: Date.now() }
      })
    }

    function handleSSEEvent(sseEvent: SSEEvent) {
      if (!isCurrent()) return
      clearFirstEventTimer()
      const data = sseEvent.data

      switch (sseEvent.event) {
        case 'token':
          if (
            data &&
            typeof data === 'object' &&
            'text' in data &&
            typeof data.text === 'string'
          ) {
            answer += data.text
            updateAssistantMessage(answer)
          }
          break

        case 'status':
          reservedUsage = data
          if (data && typeof data === 'object' && 'status' in data) {
            setSearchingKnowledge(
              data.status === 'searching_language' ? 'language' : data.status === 'searching' ? 'wikipedia' : null,
            )
          }
          break

        case 'done':
          applyUsage(data)
          appendix = knowledgeAppendix(data, settings.language)
          receivedDoneEvent = true
          break

        case 'error': {
          applyUsage(data)
          const info = getServerErrorInfo(data)

          if (info.code === 'guest_limit') {
            setGuestLimitReached(true)
            setRemaining(0)
            setCanRetry(false)
            setInput(snapshot.rawText)

            if (info.limit !== undefined) setGuestLimit(info.limit)
          }

          if (info.retryAfter !== undefined) lockRetry(info.retryAfter)

          if (info.code || info.detail) {
            throw { kind: 'server', ...info } satisfies ChatErrorState
          }

          throw { kind: 'serverFallback' } satisfies ChatErrorState
        }
      }
    }

    try {
      let idToken: string
      try {
        // Start auth and persistence together. A slow store gets a short
        // head start, but cannot hold the composer or block Stop indefinitely.
        const initialSave = animateNewMessages ? saveConversation(baseChat) : Promise.resolve(true)
        let graceTimer: number | undefined
        const grace = new Promise<void>(resolve => {
          graceTimer = window.setTimeout(resolve, INITIAL_SAVE_GRACE_MS)
        })
        const cancelled = new Promise<never>((_, reject) => {
          signal.addEventListener('abort', () => reject(signal.reason), { once: true })
        })
        try {
          const prepared = Promise.all([getChatIdToken(), Promise.race([initialSave, grace])])
          const [token] = await Promise.race([prepared, cancelled])
          checkActive()
          idToken = token
        } finally {
          window.clearTimeout(graceTimer)
        }
      } catch (reason) {
        checkActive()
        throw {
          kind: 'auth',
          auth: classifyAuthFailure(reason),
        } satisfies ChatErrorState
      }

      // Hide the previous balance until a reservation or final event arrives.
      setRemaining(null)
      const response = await fetch(API_URL, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'text/event-stream',
          Authorization: `Bearer ${idToken}`,
        },
        signal: controller.signal,
        body: JSON.stringify({
          message: text,
          history: buildChatHistory(previousMessages),
        }),
      })

      checkActive()
      if (!response.ok) {
        const rawBody = await response.text().catch(() => '')
        checkActive()
        const info = parseServerErrorResponse(rawBody)
        console.error('Chat API request failed', { status: response.status, code: info.code })

        if (info.code === 'guest_limit') {
          setGuestLimitReached(true)
          setRemaining(0)
          setCanRetry(false)
          setInput(snapshot.rawText)

          if (info.limit !== undefined) setGuestLimit(info.limit)
        }

        if (info.retryAfter !== undefined) lockRetry(info.retryAfter)

        if (info.code) {
          throw { kind: 'server', ...info } satisfies ChatErrorState
        }

        throw {
          kind: 'api',
          status: response.status,
        } satisfies ChatErrorState
      }

      if (!response.body) {
        throw { kind: 'noStream' } satisfies ChatErrorState
      }

      const contentType = response.headers.get('content-type') ?? ''
      if (!contentType.includes('text/event-stream')) {
        throw { kind: 'badFormat' } satisfies ChatErrorState
      }

      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''

      while (true) {
        const { value, done } = await reader.read()
        checkActive()
        buffer += decoder.decode(value, { stream: !done })
        buffer = buffer.replace(/\r\n/g, '\n')

        let separatorIndex = buffer.indexOf('\n\n')
        while (separatorIndex !== -1) {
          const block = buffer.slice(0, separatorIndex)
          buffer = buffer.slice(separatorIndex + 2)
          const parsedEvent = parseSSEBlock(block)
          if (parsedEvent) handleSSEEvent(parsedEvent)
          separatorIndex = buffer.indexOf('\n\n')
        }

        if (done) break
      }

      if (buffer.trim()) {
        const finalEvent = parseSSEBlock(buffer)
        if (finalEvent) handleSSEEvent(finalEvent)
      }

      if (!receivedDoneEvent) {
        throw { kind: 'streamEnded' } satisfies ChatErrorState
      }

      if (!answer.trim()) {
        throw { kind: 'emptyAnswer' } satisfies ChatErrorState
      }

      if (!isCurrent()) return

      setAnswerAnnouncement(t.answerReady)

      const finishedChat: Conversation = {
        ...baseChat,
        messages: [...baseMessages, { id: assistantId, role: 'assistant', content: answer + appendix }],
        updatedAt: Date.now(),
      }

      smoothScrollRef.current = true
      setActiveChat(finishedChat)
      lastRequestRef.current = null
      setCanRetry(false)

      void saveConversation(finishedChat)
    } catch (reason) {
      if (!isCurrent()) return

      let chatError: ChatErrorState

      if (isAbortError(reason)) {
        if (stopRequestedRef.current && !timeoutPhase) {
          // A confirmed reservation is charged when the user stops the answer.
          if (reservedUsage) applyUsage(reservedUsage)
          const stoppedChat: Conversation = answer.trim()
            ? {
                ...baseChat,
                messages: [
                  ...baseMessages,
                  { id: assistantId, role: 'assistant', content: answer },
                ],
                updatedAt: Date.now(),
              }
            : baseChat

          setActiveChat(stoppedChat)
          setAnswerAnnouncement(t.answerStopped)
          lastRequestRef.current = null
          setCanRetry(false)

          if (stoppedChat !== baseChat) void saveConversation(stoppedChat)
          return
        }

        if (!timeoutPhase) return
        chatError = { kind: 'timeout', phase: timeoutPhase }
      } else if (reason instanceof TypeError) {
        chatError = { kind: 'network' }
      } else if (reason && typeof reason === 'object' && 'kind' in reason) {
        chatError = reason as ChatErrorState
      } else {
        chatError = { kind: 'unknown' }
      }

      setError(chatError)

      const guestDenied = chatError.kind === 'server' && chatError.code === 'guest_limit'
      if (guestDenied) setCanRetry(false)

      const fallbackChat: Conversation = answer.trim()
        ? {
            ...baseChat,
            messages: [...baseMessages, { id: assistantId, role: 'assistant', content: answer }],
            updatedAt: Date.now(),
          }
        : guestDenied && animateNewMessages
          ? snapshot.previousChat
          : baseChat

      setActiveChat(fallbackChat)

      // Keep every partial answer as its own message. A retry sends the
      // original question and context, without duplicating them in the chat.
      if (answer.trim()) lastRequestRef.current = { ...snapshot, baseChat: fallbackChat }
      if (fallbackChat !== baseChat) void saveConversation(fallbackChat)
    } finally {
      clearTimers()
      if (controllerRef.current === controller) {
        controllerRef.current = null
        stopRequestedRef.current = false
        if (isCurrent()) setLoading(false)
      }
    }
  }

  function stopAnswer() {
    if (!loading) return
    stopRequestedRef.current = true
    controllerRef.current?.abort()
  }

  async function sendMessage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const text = input.trim()
    const chat = activeChatRef.current

    if (!text || loading || !chat || notFound || guestLimitBlocked) return
    stickRef.current = true

    const previousMessages = chat.messages
    const firstUserMessage = chat.messages.find((message) => message.role === 'user')
    const title = firstUserMessage
      ? chat.title
      : text.length > 32
        ? `${text.slice(0, 32)}…`
        : text
    const userMessage: Message = { id: generateId(), role: 'user', content: text }
    const baseMessages: Message[] = [...chat.messages, userMessage]
    const now = Date.now()
    const baseChat: Conversation = {
      ...chat,
      title,
      messages: baseMessages,
      updatedAt: now,
    }

    markNewMessage(userMessage.id)
    smoothScrollRef.current = true

    const snapshot: ChatRequestSnapshot = {
      text,
      rawText: input,
      previousMessages,
      previousChat: chat,
      baseChat,
    }
    lastRequestRef.current = snapshot
    setCanRetry(true)
    setInput('')

    if (isFinePointer) {
      window.requestAnimationFrame(() => textareaRef.current?.focus())
    }

    if (!id) {
      justCreatedRef.current = chat.id
      navigate(`/chat/${chat.id}`, { replace: true })
    }

    await requestAnswer(snapshot, true)
  }

  async function retryLastRequest() {
    const snapshot = lastRequestRef.current
    if (!snapshot || loading || retryLocked || guestLimitBlocked) return
    stickRef.current = true
    smoothScrollRef.current = true
    await requestAnswer(snapshot, false)
  }

  async function copyChat() {
    try {
      await navigator.clipboard.writeText(activeChat.messages.map(message => message.content).join('\n\n'))
      setCopyStatus('copied')
    } catch {
      setCopyStatus('copyError')
    }
  }

  if (loadError) {
    return (
      <div className="chat-not-found" role="alert">
        <h1>{statusText.loadError}</h1>
        <button type="button" className="button-primary" onClick={() => setLoadAttempt(n => n + 1)}>
          {pageText.historyRetry}
        </button>
      </div>
    )
  }

  if (notFound) {
    return (
      <div className="chat-not-found">
        <span aria-hidden="true">◷</span>
        <h1>{pageText.chatNotFoundTitle}</h1>
        <p>{pageText.chatNotFoundText}</p>
        <Link className="button-primary" to="/chat">{pageText.chatNew}</Link>
      </div>
    )
  }

  if (loadingChat) {
    return (
      <div className="chat-loading" role="status" aria-live="polite">
        <Zorka size={46} />
        <span>{t.chatLoading}</span>
        <i />
      </div>
    )
  }

  return (
    <>
      <div className="sr-only" role="status" aria-live="polite" aria-atomic="true">
        {answerAnnouncement}
      </div>

      <div
        ref={conversationRef}
        onScroll={handleConversationScroll}
        className={`conversation ${activeChat.messages.length === 0 ? 'conversation-empty' : ''}`}
      >
        {activeChat.messages.length === 0 ? (
          <div className="welcome">
            <Zorka className="welcome-symbol" size={62} />
            <p className="eyebrow">{t.welcomeEyebrow}</p>
            <h1>{t.welcomeTitle}</h1>
            <p className="welcome-description">{t.welcomeDescription}</p>

            <div className="suggestions">
              <button onClick={() => setInput(t.suggestLearnPrompt)}>
                <span><Sparkles size={20} strokeWidth={1.8} aria-hidden="true" /></span>
                <strong>{t.suggestLearn}</strong>
                <small>{t.suggestLearnDescription}</small>
              </button>
              <button onClick={() => setInput(t.suggestCodePrompt)}>
                <span><Code2 size={20} strokeWidth={1.8} aria-hidden="true" /></span>
                <strong>{t.suggestCode}</strong>
                <small>{t.suggestCodeDescription}</small>
              </button>
              <button onClick={() => setInput(t.suggestIdeaPrompt)}>
                <span><Lightbulb size={20} strokeWidth={1.8} aria-hidden="true" /></span>
                <strong>{t.suggestIdea}</strong>
                <small>{t.suggestIdeaDescription}</small>
              </button>
            </div>
          </div>
        ) : (
          <div className="message-list">
            {activeChat.messages.map((message, index) => (
              <article
                className={`message ${message.role}${
                  isLastInGroup(activeChat.messages, index) ? ' is-group-last' : ''
                }${newMessageIds.has(message.id) ? ' is-new' : ''}`}
                key={message.id}
              >
                {message.role === 'assistant' && (
                  <div className="message-avatar">
                    <Zorka size={32} title={t.assistantSymbol} />
                  </div>
                )}

                <div className="message-body">
                  <div className="message-author">
                    {message.role === 'user' ? t.user : t.assistant}
                  </div>
                  <div
                    className={`message-content ${
                      loading && message.role === 'assistant' && index === activeChat.messages.length - 1
                        ? 'is-streaming'
                        : ''
                    }`}
                  >
                    {message.content ? (
                      message.role === 'assistant' ? (
                        <MessageContent content={message.content} />
                      ) : (
                        message.content
                      )
                    ) : loading && index === activeChat.messages.length - 1 ? (
                      <span className="thinking" role="status" aria-live="polite">
                        <span className="typing" aria-hidden="true">
                          <i />
                          <i />
                          <i />
                        </span>
                        <span className="thinking-label">
                          {searchingKnowledge === 'language'
                            ? knowledgeLabels(settings.language).searchingRules
                            : searchingKnowledge === 'wikipedia' ? knowledgeLabels(settings.language).searching : t.thinking}
                        </span>
                      </span>
                    ) : null}
                  </div>
                </div>
              </article>
            ))}
          </div>
        )}
      </div>

      <div className="composer-area">
        <button
          type="button"
          className={`scroll-down-button ${showJump && activeChat.messages.length > 0 ? 'visible' : ''}`}
          onClick={scrollToBottom}
          aria-label={jumpLabel}
          title={jumpLabel}
          tabIndex={showJump ? 0 : -1}
          aria-hidden={!showJump}
        >
          <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 4v12m0 0 5-5m-5 5-5-5" /></svg>
        </button>

        {saveState === 'failed' && (
          <div className="save-warning" role="alert">
            <span>{statusText.failed}</span>
            <button type="button" onClick={() => retrySave(activeChat.id)}>{statusText.retrySave}</button>
            <button type="button" onClick={() => void copyChat()}>{statusText.copy}</button>
            {copyStatus && <span role="status">{statusText[copyStatus]}</span>}
          </div>
        )}

        {errorMessage && (
          <div className="error-message" role="alert">
            <span>{errorMessage}</span>
            <div className="error-actions">
              {canRetry && (
                <button
                  type="button"
                  className="error-retry"
                  onClick={() => void retryLastRequest()}
                  disabled={loading || retryLocked}
                >
                  {t.retry}
                </button>
              )}
              <button type="button" onClick={() => setError(null)} aria-label={t.closeError}>×</button>
            </div>
          </div>
        )}

        {guestLimitBlocked && (
          <section className="guest-limit-card" aria-live="polite">
            <div className="guest-limit-copy">
              <h2>{t.guestLimitTitle}</h2>
              <p>
                {t.guestLimitText.replace(
                  '{limit}',
                  guestLimit === null ? '—' : String(guestLimit),
                )}
              </p>
            </div>
            <div className="guest-limit-actions">
              <Link className="button-primary" to="/register">{t.guestCreateAccount}</Link>
              <Link className="button-secondary" to="/login">{t.guestSignIn}</Link>
            </div>
          </section>
        )}

        <form
          className={`composer${guestLimitBlocked ? ' is-locked' : ''}`}
          onSubmit={sendMessage}
          aria-busy={loading}
        >
          <textarea
            ref={textareaRef}
            id="chat-message"
            name="message"
            aria-label={t.placeholder}
            value={input}
            onChange={(event) => setInput(event.target.value)}
            onKeyDown={(event) => {
              if (
                event.key !== 'Enter' ||
                event.shiftKey ||
                event.nativeEvent.isComposing ||
                !isFinePointer
              ) {
                return
              }

              event.preventDefault()
              if (loading || guestLimitBlocked) return
              event.currentTarget.form?.requestSubmit()
            }}
            placeholder={t.placeholder}
            rows={1}
            maxLength={MAX_MESSAGE_CHARS}
            readOnly={loading || guestLimitBlocked}
          />

          {showRemaining && (
            <p className="composer-remaining" aria-live="polite">
              {t.guestRemaining.replace('{count}', String(remaining))}
            </p>
          )}

          <div className="composer-footer">
            {isFinePointer && <span className="composer-hint">{t.shiftEnter}</span>}
            {loading ? (
              <button
                className="send-button stop-button"
                type="button"
                onClick={stopAnswer}
                aria-label={t.stop}
                title={t.stop}
              >
                <Square size={14} fill="currentColor" strokeWidth={0} aria-hidden="true" />
              </button>
            ) : (
              <button
                className="send-button"
                type="submit"
                disabled={!input.trim() || guestLimitBlocked}
                aria-label={t.send}
              >
                <ArrowUp size={20} strokeWidth={2} aria-hidden="true" />
              </button>
            )}
          </div>
        </form>

        <p className="disclaimer data-notice">
          {activeChat.messages.length === 0 && <>
            {notice.model} {serviceFeatures ? serviceFeatures.knowledge_enabled ? notice.wiki : notice.wikiOff : notice.unknown}
            {' '}{isAnonymous ? rememberGuestChats() ? notice.tab : notice.guest : notice.cloud}{' '}
          </>}
          {saveState && saveState !== 'failed' && (!loading || saveState === 'saving') && <span role="status" className="save-status">
            {saveState === 'saving' ? statusText.saving : savedLabel} ·{' '}
          </span>}
          <Link to="/privacy">{notice.title}</Link> · {t.disclaimer}
        </p>
      </div>
    </>
  )
}
