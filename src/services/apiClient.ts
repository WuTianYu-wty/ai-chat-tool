import type { ChatMessage, ChatRole, Conversation, ModelOption, ModelRuntimeConfig } from '../types/chat'

type BackendMessage = {
  id: string
  role: ChatRole
  content: string
  modelId: string
  createdAt: string
}

type BackendConversation = {
  id: string
  title: string
  summary: string
  updatedAt: string
  modelId: string
  status: Conversation['status']
  messages?: BackendMessage[]
}

type BackendModelOption = Omit<ModelOption, 'contextWindow'> & {
  contextWindow: number | string
}

type StreamMessageRequest = {
  content: string
  modelId: string
  signal?: AbortSignal
}

export class ApiClientError extends Error {
  status?: number

  constructor(message: string, status?: number) {
    super(message)
    this.name = 'ApiClientError'
    this.status = status
  }
}

export type ApiClient = {
  getModelRuntimeConfig: () => Promise<ModelRuntimeConfig>
  saveModelRuntimeConfig: (config: ModelRuntimeConfig) => Promise<ModelRuntimeConfig>
  listModels: () => Promise<ModelOption[]>
  listConversations: () => Promise<Conversation[]>
  createConversation: (input: {
    modelId: string
    systemPrompt: string
    title?: string
  }) => Promise<Conversation>
  getConversation: (conversationId: string) => Promise<Conversation>
  updateConversation: (
    conversationId: string,
    input: Partial<{ title: string; summary: string; modelId: string; systemPrompt: string }>,
  ) => Promise<Conversation>
  streamMessage: (
    conversationId: string,
    input: StreamMessageRequest,
    onChunk: (chunk: string) => void,
  ) => Promise<void>
  exportConversation: (conversationId: string) => Promise<string>
}

const defaultBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')

function buildUrl(baseUrl: string, path: string) {
  return baseUrl + path
}

function toDisplayTime(value: string) {
  const date = new Date(value)

  if (Number.isNaN(date.getTime())) {
    return value || '刚刚'
  }

  return date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
}

function toMessage(message: BackendMessage): ChatMessage {
  return {
    id: message.id,
    role: message.role,
    author: message.role === 'user' ? '你' : message.role === 'assistant' ? 'AI 助手' : '系统',
    content: message.content,
    time: toDisplayTime(message.createdAt),
    modelId: message.modelId,
  }
}

function toConversation(conversation: BackendConversation): Conversation {
  return {
    id: conversation.id,
    title: conversation.title,
    summary: conversation.summary,
    updatedAt: toDisplayTime(conversation.updatedAt),
    modelId: conversation.modelId,
    status: conversation.status,
    messages: (conversation.messages ?? []).map(toMessage),
  }
}

function toContextWindowLabel(contextWindow: number | string) {
  if (typeof contextWindow === 'number') {
    return contextWindow >= 1000 && contextWindow % 1000 === 0
      ? `${Math.round(contextWindow / 1000)}K`
      : contextWindow.toLocaleString('zh-CN')
  }

  return contextWindow
}

function toModelOption(model: BackendModelOption): ModelOption {
  return {
    ...model,
    contextWindow: toContextWindowLabel(model.contextWindow),
  }
}

async function parseJsonResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    throw new ApiClientError(`Backend request failed with ${response.status}`, response.status)
  }

  return response.json() as Promise<T>
}

function readSseEvent(eventText: string) {
  let eventName = 'message'
  const dataLines: string[] = []

  for (const line of eventText.split(/\r?\n/)) {
    if (line.startsWith('event:')) {
      eventName = line.slice('event:'.length).trim()
    } else if (line.startsWith('data:')) {
      dataLines.push(line.slice('data:'.length).trimStart())
    }
  }

  return { data: dataLines.join('\n'), eventName }
}

async function readSseStream(response: Response, onChunk: (chunk: string) => void) {
  if (!response.ok) {
    throw new ApiClientError(`Backend stream failed with ${response.status}`, response.status)
  }
  if (!response.body) {
    throw new Error('Backend stream response is empty.')
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let bufferedText = ''

  try {
    while (true) {
      const { done, value } = await reader.read()
      bufferedText += decoder.decode(value ?? new Uint8Array(), { stream: !done })
      const events = bufferedText.split(/\r?\n\r?\n/)
      bufferedText = events.pop() ?? ''

      for (const eventText of events) {
        const { data, eventName } = readSseEvent(eventText)

        if (eventName === 'message' && data) {
          onChunk(data)
        } else if (eventName === 'done') {
          await reader.cancel().catch(() => undefined)
          return
        }
      }

      if (done) {
        if (bufferedText.trim()) {
          const { data, eventName } = readSseEvent(bufferedText)
          if (eventName === 'message' && data) {
            onChunk(data)
          }
        }
        return
      }
    }
  } finally {
    reader.releaseLock()
  }
}

export function createBackendApiClient(baseUrl = defaultBaseUrl): ApiClient {
  return {
    async getModelRuntimeConfig() {
      const response = await fetch(buildUrl(baseUrl, '/api/runtime-config/model'), {
        headers: { accept: 'application/json' },
      })
      return parseJsonResponse<ModelRuntimeConfig>(response)
    },

    async saveModelRuntimeConfig(config) {
      const response = await fetch(buildUrl(baseUrl, '/api/runtime-config/model'), {
        body: JSON.stringify(config),
        headers: { 'content-type': 'application/json' },
        method: 'PUT',
      })
      return parseJsonResponse<ModelRuntimeConfig>(response)
    },

    async listModels() {
      const response = await fetch(buildUrl(baseUrl, '/api/models'), {
        headers: { accept: 'application/json' },
      })
      const models = await parseJsonResponse<BackendModelOption[]>(response)
      return models.map(toModelOption)
    },

    async listConversations() {
      const response = await fetch(buildUrl(baseUrl, '/api/conversations'), {
        headers: { accept: 'application/json' },
      })
      const conversations = await parseJsonResponse<BackendConversation[]>(response)
      return conversations.map(toConversation)
    },

    async createConversation(input) {
      const response = await fetch(buildUrl(baseUrl, '/api/conversations'), {
        body: JSON.stringify({
          modelId: input.modelId,
          systemPrompt: input.systemPrompt,
          title: input.title ?? '新的对话',
        }),
        headers: { 'content-type': 'application/json' },
        method: 'POST',
      })
      return toConversation(await parseJsonResponse<BackendConversation>(response))
    },

    async getConversation(conversationId) {
      const response = await fetch(buildUrl(baseUrl, `/api/conversations/${conversationId}`), {
        headers: { accept: 'application/json' },
      })
      return toConversation(await parseJsonResponse<BackendConversation>(response))
    },

    async updateConversation(conversationId, input) {
      const response = await fetch(buildUrl(baseUrl, `/api/conversations/${conversationId}`), {
        body: JSON.stringify(input),
        headers: { 'content-type': 'application/json' },
        method: 'PATCH',
      })
      return toConversation(await parseJsonResponse<BackendConversation>(response))
    },

    async streamMessage(conversationId, input, onChunk) {
      const response = await fetch(buildUrl(baseUrl, `/api/conversations/${conversationId}/messages/stream`), {
        body: JSON.stringify({ content: input.content, modelId: input.modelId }),
        headers: { 'content-type': 'application/json' },
        method: 'POST',
        signal: input.signal,
      })

      await readSseStream(response, onChunk)
    },

    async exportConversation(conversationId) {
      const response = await fetch(buildUrl(baseUrl, `/api/conversations/${conversationId}/export`), {
        headers: { accept: 'text/markdown, text/plain' },
      })

      if (!response.ok) {
        throw new ApiClientError(`Backend export failed with ${response.status}`, response.status)
      }

      return response.text()
    },
  }
}

export const apiClient = createBackendApiClient()
