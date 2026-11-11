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

export function parseServerErrorBody(raw: string): string | undefined {
  const body = raw.trim()
  if (!body) return undefined

  try {
    const parsed: unknown = JSON.parse(body)
    return typeof parsed === 'string' ? nonEmptyString(parsed) : getServerErrorDetail(parsed)
  } catch {
    return nonEmptyString(body)
  }
}
