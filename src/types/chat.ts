export type ChatRole = 'system' | 'user' | 'assistant'

export type ConversationStatus = 'idle' | 'streaming' | 'error'

export type ChatMessage = {
  id: string
  role: ChatRole
  author: string
  content: string
  time: string
  modelId: string
  streaming?: boolean
}

export type Conversation = {
  id: string
  title: string
  summary: string
  updatedAt: string
  modelId: string
  status: ConversationStatus
  messages: ChatMessage[]
}

export type ModelOption = {
  id: string
  name: string
  provider: string
  contextWindow: string
  latency: string
}

export type UserSettings = {
  defaultModelId: string
  systemPrompt: string
}

export type ModelRuntimeConfig = {
  baseUrl: string
  apiKey: string
  modelId: string
}
