import { useEffect, useMemo, useRef, useState } from 'react'
import {
  buildConversationMarkdown,
  createConversationExportFileName,
  downloadTextFile,
} from '../features/export/conversationExport'
import { initialSettings, mockConversations, mockModels } from '../features/mockChat'
import { ApiClientError, apiClient as defaultApiClient, type ApiClient } from '../services/apiClient'
import type { ChatMessage, Conversation, ModelOption, ModelRuntimeConfig } from '../types/chat'

const emptyConversation: Conversation = {
  id: 'empty-conversation',
  title: '新的对话',
  summary: '还没有消息',
  updatedAt: '刚刚',
  modelId: initialSettings.defaultModelId,
  status: 'idle',
  messages: [],
}
const backendRequestErrorMessage = '后端请求失败，请检查服务或数据库配置。'
const modelConfigErrorMessage = '模型配置保存失败，请确认后端服务已启动。'

const emptyModelRuntimeConfig: ModelRuntimeConfig = {
  baseUrl: '',
  apiKey: '',
  modelId: '',
}

type UseChatWorkspaceOptions = {
  api?: ApiClient
  initialActiveConversationId?: string
  initialConversations?: Conversation[]
  initialModels?: ModelOption[]
}

function createLocalConversation(modelId: string, summary: string): Conversation {
  const id = 'conv-' + Date.now()

  return {
    id,
    title: summary || '新的对话',
    summary: summary || '准备开始一次新的提问',
    updatedAt: '刚刚',
    modelId,
    status: 'idle',
    messages: [],
  }
}

function createTitleFromMessage(content: string) {
  return content.length > 18 ? content.slice(0, 18) + '...' : content || '新的对话'
}

function createNowLabel() {
  return new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
}

function isAbortError(error: unknown) {
  return error instanceof DOMException && error.name === 'AbortError'
}

function isNetworkFallbackError(error: unknown) {
  if (error instanceof ApiClientError) {
    return false
  }

  if (error && typeof error === 'object' && 'status' in error && typeof error.status === 'number') {
    return false
  }

  return error instanceof TypeError
}

export function useChatWorkspace(options: UseChatWorkspaceOptions = {}) {
  const client = options.api ?? defaultApiClient
  const hasExplicitApiClient = Boolean(options.api)
  const initialConversations = options.initialConversations ?? mockConversations
  const initialModels = options.initialModels ?? mockModels
  const abortControllerRef = useRef<AbortController | null>(null)
  const activeStreamIdRef = useRef<string | null>(null)
  const activeStreamingConversationIdRef = useRef<string | null>(null)
  const hasUserMutatedRef = useRef(false)
  const [models, setModels] = useState<ModelOption[]>(() => initialModels)
  const [conversations, setConversations] = useState<Conversation[]>(() => initialConversations)
  const [activeConversationId, setActiveConversationId] = useState(
    () => options.initialActiveConversationId ?? initialConversations[0]?.id ?? emptyConversation.id,
  )
  const [activeModelId, setActiveModelId] = useState(initialSettings.defaultModelId)
  const [systemPrompt, setSystemPrompt] = useState(initialSettings.systemPrompt)
  const [modelRuntimeConfig, setModelRuntimeConfig] = useState<ModelRuntimeConfig>(() => emptyModelRuntimeConfig)
  const [isSavingModelRuntimeConfig, setIsSavingModelRuntimeConfig] = useState(false)
  const [draft, setDraft] = useState('')
  const [isStreaming, setIsStreaming] = useState(false)
  const [isBackendReady, setIsBackendReady] = useState(false)
  const [workspaceError, setWorkspaceError] = useState<string | null>(null)
  const [copiedMessageId, setCopiedMessageId] = useState<string | null>(null)
  const [copyFailedMessageId, setCopyFailedMessageId] = useState<string | null>(null)

  const activeConversation = useMemo(
    () =>
      conversations.find((conversation) => conversation.id === activeConversationId) ??
      conversations[0] ??
      emptyConversation,
    [activeConversationId, conversations],
  )
  const activeModel = models.find((model) => model.id === activeModelId) ?? models[0] ?? mockModels[0]

  useEffect(() => {
    let isMounted = true

    async function loadBackendState() {
      const [modelsResult, conversationsResult, runtimeConfigResult] = await Promise.allSettled([
        client.listModels(),
        client.listConversations(),
        client.getModelRuntimeConfig(),
      ])

      if (!isMounted) {
        return
      }

      let backendError: string | null = null

      if (modelsResult.status === 'fulfilled') {
        const loadedModels = modelsResult.value
        if (loadedModels.length > 0) {
          setModels(loadedModels)
          setActiveModelId((current) =>
            loadedModels.some((model) => model.id === current) ? current : loadedModels[0]?.id ?? current,
          )
        }
      } else if (!isNetworkFallbackError(modelsResult.reason)) {
        backendError = backendRequestErrorMessage
      }

      if (runtimeConfigResult.status === 'fulfilled') {
        setModelRuntimeConfig(runtimeConfigResult.value)
      } else if (!isNetworkFallbackError(runtimeConfigResult.reason)) {
        backendError = backendRequestErrorMessage
      }

      if (conversationsResult.status === 'fulfilled') {
        const loadedConversations = conversationsResult.value
        if (!hasUserMutatedRef.current) {
          setConversations(loadedConversations)
          setActiveConversationId((current) =>
            loadedConversations.some((conversation) => conversation.id === current)
              ? current
              : loadedConversations[0]?.id ?? emptyConversation.id,
          )
        }
        setIsBackendReady(true)
      } else {
        setIsBackendReady(false)
        if (!isNetworkFallbackError(conversationsResult.reason)) {
          backendError = backendRequestErrorMessage
        }
      }

      if (backendError) {
        setWorkspaceError(backendError)
      } else if (conversationsResult.status === 'fulfilled' && !hasUserMutatedRef.current) {
        setWorkspaceError(null)
      }
    }

    loadBackendState()

    return () => {
      isMounted = false
      abortControllerRef.current?.abort()
    }
  }, [client])

  function replaceConversation(nextConversation: Conversation) {
    setConversations((current) => {
      const exists = current.some((conversation) => conversation.id === nextConversation.id)
      const others = current.filter((conversation) => conversation.id !== nextConversation.id)
      return exists ? [nextConversation, ...others] : [nextConversation, ...current]
    })
    setActiveConversationId(nextConversation.id)
  }

  async function handleNewConversation() {
    hasUserMutatedRef.current = true

    try {
      const conversation = await client.createConversation({
        modelId: activeModelId,
        systemPrompt,
        title: '新的对话',
      })
      setIsBackendReady(true)
      setWorkspaceError(null)
      replaceConversation(conversation)
    } catch (error) {
      if (!isNetworkFallbackError(error)) {
        setWorkspaceError(backendRequestErrorMessage)
        return
      }

      const conversation = createLocalConversation(activeModelId, '')
      replaceConversation(conversation)
    }
  }

  async function ensureConversationForSend(content: string) {
    if (activeConversation.id !== emptyConversation.id) {
      return activeConversation.id
    }

    try {
      const conversation = await client.createConversation({
        modelId: activeModelId,
        systemPrompt,
        title: createTitleFromMessage(content),
      })
      setIsBackendReady(true)
      setWorkspaceError(null)
      replaceConversation(conversation)
      return conversation.id
    } catch (error) {
      if (!isNetworkFallbackError(error)) {
        setWorkspaceError(backendRequestErrorMessage)
        return null
      }

      const conversation = createLocalConversation(activeModelId, createTitleFromMessage(content))
      replaceConversation(conversation)
      return conversation.id
    }
  }

  function appendOptimisticExchange(
    conversationId: string,
    userMessage: ChatMessage,
    assistantMessage: ChatMessage,
    summary: string,
  ) {
    setConversations((current) =>
      current.map((conversation) =>
        conversation.id === conversationId
          ? {
              ...conversation,
              summary,
              updatedAt: '刚刚',
              modelId: activeModelId,
              status: 'streaming',
              messages: [
                ...conversation.messages.map((message) =>
                  message.streaming ? { ...message, streaming: false } : message,
                ),
                userMessage,
                assistantMessage,
              ],
            }
          : conversation,
      ),
    )
  }

  function appendAssistantChunk(conversationId: string, messageId: string, chunk: string) {
    setConversations((current) =>
      current.map((conversation) =>
        conversation.id === conversationId
          ? {
              ...conversation,
              messages: conversation.messages.map((message) =>
                message.id === messageId ? { ...message, content: message.content + chunk } : message,
              ),
            }
          : conversation,
      ),
    )
  }

  function finishStreamingConversation(conversationId: string, messageId: string, status: Conversation['status']) {
    setConversations((current) =>
      current.map((conversation) =>
        conversation.id === conversationId
          ? {
              ...conversation,
              status,
              messages: conversation.messages.map((message) =>
                message.id === messageId || message.streaming ? { ...message, streaming: false } : message,
              ),
            }
          : conversation,
      ),
    )
  }

  function clearActiveStream(streamId: string) {
    if (activeStreamIdRef.current !== streamId) {
      return
    }

    abortControllerRef.current = null
    activeStreamIdRef.current = null
    activeStreamingConversationIdRef.current = null
    setIsStreaming(false)
  }

  async function handleSendMessage() {
    const trimmedDraft = draft.trim()

    if (!trimmedDraft || isStreaming) {
      return
    }

    hasUserMutatedRef.current = true
    const streamConversationId = await ensureConversationForSend(trimmedDraft)
    if (!streamConversationId) {
      return
    }

    const now = createNowLabel()
    const userMessage: ChatMessage = {
      id: 'msg-user-' + Date.now(),
      role: 'user',
      author: '你',
      content: trimmedDraft,
      time: now,
      modelId: activeModelId,
    }
    const assistantMessage: ChatMessage = {
      id: 'msg-assistant-' + Date.now(),
      role: 'assistant',
      author: 'AI 助手',
      content: '',
      time: now,
      modelId: activeModelId,
      streaming: true,
    }
    const streamId = assistantMessage.id
    const controller = new AbortController()

    abortControllerRef.current?.abort()
    abortControllerRef.current = controller
    activeStreamIdRef.current = streamId
    activeStreamingConversationIdRef.current = streamConversationId
    setDraft('')
    setIsStreaming(true)
    appendOptimisticExchange(streamConversationId, userMessage, assistantMessage, trimmedDraft)

    try {
      await client.streamMessage(
        streamConversationId,
        { content: trimmedDraft, modelId: activeModelId, signal: controller.signal },
        (chunk) => {
          if (activeStreamIdRef.current === streamId) {
            appendAssistantChunk(streamConversationId, assistantMessage.id, chunk)
          }
        },
      )

      if (activeStreamIdRef.current === streamId) {
        const refreshedConversation = await client.getConversation(streamConversationId)
        replaceConversation(refreshedConversation)
        setIsBackendReady(true)
        setWorkspaceError(null)
      }
    } catch (error) {
      if (activeStreamIdRef.current !== streamId) {
        return
      }

      if (isAbortError(error)) {
        finishStreamingConversation(streamConversationId, assistantMessage.id, 'idle')
      } else if (!isBackendReady && isNetworkFallbackError(error)) {
        appendAssistantChunk(
          streamConversationId,
          assistantMessage.id,
          '这是前端本地兜底回复。后端服务启动后，这里会显示真实接口的流式内容。',
        )
        finishStreamingConversation(streamConversationId, assistantMessage.id, 'idle')
      } else {
        setWorkspaceError(backendRequestErrorMessage)
        appendAssistantChunk(streamConversationId, assistantMessage.id, '请求后端失败，请稍后重试。')
        finishStreamingConversation(streamConversationId, assistantMessage.id, 'error')
      }
    } finally {
      clearActiveStream(streamId)
    }
  }

  function handleStopStreaming() {
    const streamConversationId = activeStreamingConversationIdRef.current ?? activeConversationId
    const streamId = activeStreamIdRef.current

    abortControllerRef.current?.abort()
    abortControllerRef.current = null
    activeStreamIdRef.current = null
    activeStreamingConversationIdRef.current = null
    setIsStreaming(false)

    if (streamId) {
      finishStreamingConversation(streamConversationId, streamId, 'idle')
    }
  }

  async function handleCopyMessage(message: ChatMessage) {
    try {
      if (!navigator.clipboard?.writeText) {
        throw new Error('Clipboard is unavailable.')
      }

      await navigator.clipboard.writeText(message.content)
      setCopiedMessageId(message.id)
      setCopyFailedMessageId(null)
    } catch {
      setCopiedMessageId(null)
      setCopyFailedMessageId(message.id)
    }
  }

  async function handleExportConversation() {
    let markdown = ''

    if ((isBackendReady || hasExplicitApiClient) && activeConversation.id !== emptyConversation.id) {
      try {
        markdown = await client.exportConversation(activeConversation.id)
        setWorkspaceError(null)
      } catch (error) {
        if (!isNetworkFallbackError(error)) {
          setWorkspaceError(backendRequestErrorMessage)
          return
        }

        markdown = ''
      }
    }

    if (!markdown) {
      markdown = buildConversationMarkdown({
        conversation: activeConversation,
        model: activeModel,
        systemPrompt,
      })
    }

    downloadTextFile(createConversationExportFileName(activeConversation.title), markdown)
  }

  function setModelRuntimeConfigField(field: keyof ModelRuntimeConfig, value: string) {
    setModelRuntimeConfig((current) => ({
      ...current,
      [field]: value,
    }))
  }

  async function handleSaveModelRuntimeConfig() {
    setIsSavingModelRuntimeConfig(true)
    try {
      const savedConfig = await client.saveModelRuntimeConfig({
        baseUrl: modelRuntimeConfig.baseUrl.trim(),
        apiKey: modelRuntimeConfig.apiKey.trim(),
        modelId: modelRuntimeConfig.modelId.trim(),
      })
      setModelRuntimeConfig(savedConfig)
      setWorkspaceError(null)
    } catch {
      setWorkspaceError(modelConfigErrorMessage)
    } finally {
      setIsSavingModelRuntimeConfig(false)
    }
  }

  return {
    activeConversation,
    activeConversationId,
    activeModel,
    activeModelId,
    copyFailedMessageId,
    copiedMessageId,
    conversations,
    draft,
    isSavingModelRuntimeConfig,
    isStreaming,
    modelRuntimeConfig,
    models,
    systemPrompt,
    workspaceError,
    setActiveConversationId,
    setActiveModelId,
    setDraft,
    setModelRuntimeConfigField,
    setSystemPrompt,
    handleCopyMessage,
    handleExportConversation,
    handleNewConversation,
    handleSaveModelRuntimeConfig,
    handleSendMessage,
    handleStopStreaming,
  }
}
