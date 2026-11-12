import type { SSEEvent } from './types'

export function parseSSEBlock(block: string): SSEEvent | null {
  let event = 'message'
  const dataLines: string[] = []

  for (const line of block.split('\n')) {
    if (line.startsWith(':')) continue

    if (line.startsWith('event:')) {
      event = line.slice(6).trim()
    } else if (line.startsWith('data:')) {
      dataLines.push(line.slice(5).trimStart())
    }
  }

  if (!dataLines.length) return null

  const rawData = dataLines.join('\n')
  try {
    return { event, data: JSON.parse(rawData) as unknown }
  } catch {
    return { event, data: rawData }
  }
}

function nonEmptyString(value: unknown): string | undefined {
  return typeof value === 'string' && value.trim() ? value.trim() : undefined
}

export function getServerErrorDetail(data: unknown): string | undefined {
  if (!data || typeof data !== 'object') return undefined

  const record = data as Record<string, unknown>
  return nonEmptyString(record.detail) ?? nonEmptyString(record.message)
}

export function getServerErrorCode(data: unknown): string | undefined {
  if (!data || typeof data !== 'object') return undefined

  return nonEmptyString((data as Record<string, unknown>).code)
}

function nonNegativeNumber(value: unknown): number | undefined {
  return typeof value === 'number' && Number.isFinite(value) && value >= 0
    ? value
    : undefined
}

export function getServerRemaining(data: unknown): number | undefined {
  if (!data || typeof data !== 'object') return undefined

  return nonNegativeNumber((data as Record<string, unknown>).remaining)
}

export function getServerLimit(data: unknown): number | undefined {
  if (!data || typeof data !== 'object') return undefined

  return nonNegativeNumber((data as Record<string, unknown>).limit)
}

export function getServerRetryAfter(data: unknown): number | undefined {
  if (!data || typeof data !== 'object') return undefined

  const record = data as Record<string, unknown>
  return nonNegativeNumber(record.retry_after) ?? nonNegativeNumber(record.retryAfter)
}

export type ServerErrorInfo = {
  code?: string
  detail?: string
  limit?: number
  retryAfter?: number
}

export function getServerErrorInfo(data: unknown): ServerErrorInfo {
  const retryAfter = getServerRetryAfter(data)

  return {
    code: getServerErrorCode(data),
    detail: getServerErrorDetail(data),
    limit: getServerLimit(data),
    ...(retryAfter !== undefined ? { retryAfter } : {}),
  }
}

export function parseServerErrorResponse(raw: string): ServerErrorInfo {
  const body = raw.replace(/\r\n/g, '\n').trim()
  if (!body) return {}

  if (body.startsWith('event:') || body.startsWith('data:') || body.includes('\ndata:')) {
    for (const block of body.split(/\n\n+/)) {
      const parsedEvent = parseSSEBlock(block)
      if (parsedEvent) return getServerErrorInfo(parsedEvent.data)
    }
  }

  try {
    const parsed: unknown = JSON.parse(body)
    return typeof parsed === 'string'
      ? { detail: nonEmptyString(parsed) }
      : getServerErrorInfo(parsed)
  } catch {
    return { detail: nonEmptyString(body) }
  }
}

export function parseServerErrorBody(raw: string): string | undefined {
  return parseServerErrorResponse(raw).detail
}
