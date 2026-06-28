import { afterEach, expect, test, vi } from 'vitest'
import { createBackendApiClient } from './apiClient'

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

function jsonResponse(body: unknown, init: ResponseInit = {}) {
  return new Response(JSON.stringify(body), {
    headers: { 'content-type': 'application/json', ...(init.headers ?? {}) },
    status: init.status ?? 200,
  })
}

test('loads conversations from the backend contract and maps message display fields', async () => {
  const fetchMock = vi.fn().mockResolvedValue(
    jsonResponse([
      {
        id: 'conv-1',
        title: '后端会话',
        summary: '已恢复历史',
        updatedAt: '2026-06-28T08:00:00Z',
        modelId: 'qwen-plus',
        status: 'idle',
        messages: [
          {
            id: 'msg-1',
            role: 'user',
            content: '你好',
            modelId: 'qwen-plus',
            position: 1,
            createdAt: '2026-06-28T08:01:00Z',
          },
          {
            id: 'msg-2',
            role: 'assistant',
            content: '你好，有什么可以帮你？',
            modelId: 'qwen-plus',
            position: 2,
            createdAt: '2026-06-28T08:01:02Z',
          },
        ],
      },
    ]),
  )
  vi.stubGlobal('fetch', fetchMock)

  const client = createBackendApiClient('http://backend.test')
  const conversations = await client.listConversations()

  expect(fetchMock).toHaveBeenCalledWith('http://backend.test/api/conversations', expect.any(Object))
  expect(conversations[0]?.messages[0]).toMatchObject({
    author: '你',
    content: '你好',
    modelId: 'qwen-plus',
    role: 'user',
  })
  expect(conversations[0]?.messages[1]).toMatchObject({
    author: 'AI 助手',
    content: '你好，有什么可以帮你？',
    role: 'assistant',
  })
})

test('streams SSE message chunks and resolves after the done event', async () => {
  const stream = new ReadableStream({
    start(controller) {
      controller.enqueue(new TextEncoder().encode('event: message\ndata: 第一段\n\n'))
      controller.enqueue(new TextEncoder().encode('event: message\ndata: 第二段\n\n'))
      controller.enqueue(new TextEncoder().encode('event: done\ndata: [DONE]\n\n'))
      controller.close()
    },
  })
  const fetchMock = vi.fn().mockResolvedValue(
    new Response(stream, {
      headers: { 'content-type': 'text/event-stream' },
      status: 200,
    }),
  )
  vi.stubGlobal('fetch', fetchMock)

  const chunks: string[] = []
  const client = createBackendApiClient('http://backend.test')
  await client.streamMessage('conv-1', { content: '给我计划', modelId: 'deepseek-chat' }, (chunk) => {
    chunks.push(chunk)
  })

  expect(fetchMock).toHaveBeenCalledWith(
    'http://backend.test/api/conversations/conv-1/messages/stream',
    expect.objectContaining({
      body: JSON.stringify({ content: '给我计划', modelId: 'deepseek-chat' }),
      method: 'POST',
    }),
  )
  expect(chunks).toEqual(['第一段', '第二段'])
})

test('maps numeric backend model context windows into display labels', async () => {
  const fetchMock = vi.fn().mockResolvedValue(
    jsonResponse([
      {
        id: 'deepseek-chat',
        name: 'DeepSeek Chat',
        provider: 'DeepSeek',
        contextWindow: 128000,
        latency: 'medium',
      },
    ]),
  )
  vi.stubGlobal('fetch', fetchMock)

  const client = createBackendApiClient('http://backend.test')

  await expect(client.listModels()).resolves.toEqual([
    {
      id: 'deepseek-chat',
      name: 'DeepSeek Chat',
      provider: 'DeepSeek',
      contextWindow: '128K',
      latency: 'medium',
    },
  ])
})

test('loads and saves the local model runtime config through the backend contract', async () => {
  const runtimeConfig = {
    baseUrl: 'http://127.0.0.1:11434/v1',
    apiKey: 'sk-local-test',
    modelId: 'qwen3-local',
  }
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(jsonResponse(runtimeConfig))
    .mockResolvedValueOnce(jsonResponse(runtimeConfig))
  vi.stubGlobal('fetch', fetchMock)

  const client = createBackendApiClient('http://backend.test')

  await expect(client.getModelRuntimeConfig()).resolves.toEqual(runtimeConfig)
  await expect(client.saveModelRuntimeConfig(runtimeConfig)).resolves.toEqual(runtimeConfig)

  expect(fetchMock).toHaveBeenNthCalledWith(
    1,
    'http://backend.test/api/runtime-config/model',
    expect.objectContaining({
      headers: { accept: 'application/json' },
    }),
  )
  expect(fetchMock).toHaveBeenNthCalledWith(
    2,
    'http://backend.test/api/runtime-config/model',
    expect.objectContaining({
      body: JSON.stringify(runtimeConfig),
      headers: { 'content-type': 'application/json' },
      method: 'PUT',
    }),
  )
})
