import { act, renderHook, waitFor } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'
import { downloadTextFile } from '../features/export/conversationExport'
import type { ApiClient } from '../services/apiClient'
import type { Conversation, ModelOption, ModelRuntimeConfig } from '../types/chat'
import { useChatWorkspace } from './useChatWorkspace'

vi.mock('../features/export/conversationExport', async () => {
  const actual = await vi.importActual<typeof import('../features/export/conversationExport')>(
    '../features/export/conversationExport',
  )

  return {
    ...actual,
    downloadTextFile: vi.fn(),
  }
})

beforeEach(() => {
  vi.clearAllMocks()
})

const backendModel: ModelOption = {
  id: 'qwen-plus',
  name: 'Qwen Plus',
  provider: 'OpenAI-compatible',
  contextWindow: '128K',
  latency: '稳定',
}

const backendConversation: Conversation = {
  id: 'conv-backend',
  title: '后端恢复会话',
  summary: '刷新后恢复历史',
  updatedAt: '08:00',
  modelId: 'qwen-plus',
  status: 'idle',
  messages: [],
}

const backendRuntimeConfig: ModelRuntimeConfig = {
  baseUrl: 'http://127.0.0.1:11434/v1',
  apiKey: 'sk-local',
  modelId: 'qwen3-local',
}

function createFakeClient(overrides: Partial<ApiClient> = {}): ApiClient {
  return {
    createConversation: vi.fn(async () => backendConversation),
    exportConversation: vi.fn(async () => '# 后端导出'),
    getConversation: vi.fn(async () => backendConversation),
    getModelRuntimeConfig: vi.fn(async () => backendRuntimeConfig),
    listConversations: vi.fn(async () => [backendConversation]),
    listModels: vi.fn(async () => [backendModel]),
    saveModelRuntimeConfig: vi.fn(async (config) => config),
    streamMessage: vi.fn(async () => undefined),
    updateConversation: vi.fn(async () => backendConversation),
    ...overrides,
  }
}

function createBackendError(status: number) {
  return Object.assign(new Error(`Backend request failed with ${status}`), { status })
}

test('provides a safe active conversation when the conversation list is empty', () => {
  const { result } = renderHook(() => useChatWorkspace({ initialConversations: [] }))

  expect(result.current.conversations).toEqual([])
  expect(result.current.activeConversation.id).toBe('empty-conversation')
  expect(result.current.activeConversation.status).toBe('idle')
  expect(result.current.activeConversation.messages).toEqual([])
})

test('loads models and conversations from the backend client', async () => {
  const client = createFakeClient()
  const { result } = renderHook(() => useChatWorkspace({ api: client, initialConversations: [] }))

  await waitFor(() => {
    expect(result.current.activeModelId).toBe('qwen-plus')
  })

  expect(result.current.models).toEqual([backendModel])
  expect(result.current.activeModelId).toBe('qwen-plus')
  expect(client.listModels).toHaveBeenCalled()
  expect(client.listConversations).toHaveBeenCalled()
})

test('loads and saves the editable local model runtime config', async () => {
  const client = createFakeClient()
  const { result } = renderHook(() => useChatWorkspace({ api: client, initialConversations: [] }))

  await waitFor(() => {
    expect(result.current.modelRuntimeConfig.baseUrl).toBe('http://127.0.0.1:11434/v1')
  })

  act(() => {
    result.current.setModelRuntimeConfigField('modelId', 'deepseek-chat')
    result.current.setModelRuntimeConfigField('apiKey', 'sk-updated')
  })

  await act(async () => {
    await result.current.handleSaveModelRuntimeConfig()
  })

  expect(client.saveModelRuntimeConfig).toHaveBeenCalledWith({
    baseUrl: 'http://127.0.0.1:11434/v1',
    apiKey: 'sk-updated',
    modelId: 'deepseek-chat',
  })
  expect(result.current.workspaceError).toBeNull()
})

test('loads model runtime config even when conversation storage is unavailable', async () => {
  const client = createFakeClient({
    listConversations: vi.fn(async () => {
      throw createBackendError(503)
    }),
  })
  const { result } = renderHook(() => useChatWorkspace({ api: client, initialConversations: [] }))

  await waitFor(() => {
    expect(result.current.modelRuntimeConfig.modelId).toBe('qwen3-local')
  })

  expect(client.getModelRuntimeConfig).toHaveBeenCalled()
  expect(result.current.workspaceError).toContain('后端请求失败')
})

test('creates a conversation through the backend client', async () => {
  const client = createFakeClient({
    listConversations: vi.fn(async () => []),
  })
  const { result } = renderHook(() => useChatWorkspace({ api: client, initialConversations: [] }))

  await act(async () => {
    await result.current.handleNewConversation()
  })

  expect(client.createConversation).toHaveBeenCalledWith({
    modelId: 'deepseek-chat',
    systemPrompt: expect.any(String),
    title: '新的对话',
  })
  expect(result.current.activeConversation.id).toBe('conv-backend')
})

test('does not create a local conversation when backend creation returns an HTTP error', async () => {
  const client = createFakeClient({
    createConversation: vi.fn(async () => {
      throw createBackendError(503)
    }),
  })
  const { result } = renderHook(() =>
    useChatWorkspace({
      api: client,
      initialActiveConversationId: 'conv-backend',
      initialConversations: [backendConversation],
      initialModels: [backendModel],
    }),
  )

  await act(async () => {
    await result.current.handleNewConversation()
  })

  expect(result.current.conversations).toEqual([backendConversation])
  expect(result.current.activeConversation.id).toBe('conv-backend')
  expect(result.current.workspaceError).toContain('后端请求失败')
})

test('does not stream from an empty conversation when backend creation returns an HTTP error', async () => {
  const client = createFakeClient({
    createConversation: vi.fn(async () => {
      throw createBackendError(503)
    }),
    listConversations: vi.fn(async () => []),
    streamMessage: vi.fn(async () => undefined),
  })
  const { result } = renderHook(() =>
    useChatWorkspace({
      api: client,
      initialConversations: [],
      initialModels: [backendModel],
    }),
  )

  await waitFor(() => {
    expect(client.listConversations).toHaveBeenCalled()
  })

  act(() => {
    result.current.setDraft('空会话发送不应绕过创建错误')
  })
  await act(async () => {
    await result.current.handleSendMessage()
  })

  expect(result.current.activeConversation.id).toBe('empty-conversation')
  expect(result.current.conversations).toEqual([])
  expect(client.streamMessage).not.toHaveBeenCalled()
  expect(result.current.workspaceError).toContain('后端请求失败')
})

test('streams a message through the backend and refreshes persisted history', async () => {
  const refreshedConversation: Conversation = {
    ...backendConversation,
    summary: '给我一个计划',
    messages: [
      {
        id: 'msg-user',
        role: 'user',
        author: '你',
        content: '给我一个计划',
        time: '08:01',
        modelId: 'qwen-plus',
      },
      {
        id: 'msg-assistant',
        role: 'assistant',
        author: 'AI 助手',
        content: '计划已经生成',
        time: '08:01',
        modelId: 'qwen-plus',
      },
    ],
  }
  const client = createFakeClient({
    getConversation: vi.fn(async () => refreshedConversation),
    streamMessage: vi.fn(async (_conversationId, _input, onChunk) => {
      onChunk('计划')
      onChunk('已经生成')
    }),
  })
  const { result } = renderHook(() => useChatWorkspace({ api: client, initialConversations: [] }))

  await waitFor(() => {
    expect(result.current.activeConversation.id).toBe('conv-backend')
  })

  act(() => {
    result.current.setDraft('给我一个计划')
  })
  await act(async () => {
    await result.current.handleSendMessage()
  })

  expect(client.streamMessage).toHaveBeenCalledWith(
    'conv-backend',
    expect.objectContaining({ content: '给我一个计划', modelId: 'qwen-plus' }),
    expect.any(Function),
  )
  expect(client.getConversation).toHaveBeenCalledWith('conv-backend')
  expect(result.current.isStreaming).toBe(false)
  expect(result.current.activeConversation.messages).toEqual(refreshedConversation.messages)
})

test('does not hide backend HTTP failures behind the local fallback reply', async () => {
  const client = createFakeClient({
    listConversations: vi.fn(async () => {
      throw createBackendError(503)
    }),
    listModels: vi.fn(async () => {
      throw createBackendError(503)
    }),
    streamMessage: vi.fn(async () => {
      throw createBackendError(503)
    }),
  })
  const { result } = renderHook(() =>
    useChatWorkspace({
      api: client,
      initialActiveConversationId: 'conv-backend',
      initialConversations: [backendConversation],
      initialModels: [backendModel],
    }),
  )

  await waitFor(() => {
    expect(client.listConversations).toHaveBeenCalled()
  })

  act(() => {
    result.current.setDraft('后端错误不能伪装成本地回复')
  })
  await act(async () => {
    await result.current.handleSendMessage()
  })

  expect(result.current.activeConversation.status).toBe('error')
  expect(result.current.activeConversation.messages.at(-1)?.content).toContain('请求后端失败')
  expect(result.current.activeConversation.messages.at(-1)?.content).not.toContain('本地兜底回复')
})

test('does not export local markdown when backend export returns an HTTP error', async () => {
  const client = createFakeClient({
    exportConversation: vi.fn(async () => {
      throw createBackendError(503)
    }),
  })
  const { result } = renderHook(() =>
    useChatWorkspace({
      api: client,
      initialActiveConversationId: 'conv-backend',
      initialConversations: [backendConversation],
      initialModels: [backendModel],
    }),
  )

  await waitFor(() => {
    expect(result.current.activeConversation.id).toBe('conv-backend')
  })
  await act(async () => {
    await result.current.handleExportConversation()
  })

  expect(downloadTextFile).not.toHaveBeenCalled()
  expect(result.current.workspaceError).toContain('后端请求失败')
})
