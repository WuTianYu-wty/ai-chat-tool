import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import App from './App'
import { mockConversations, mockModels } from './features/mockChat'
import type { ApiClient } from './services/apiClient'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
  vi.useRealTimers()
})

function createPendingStreamClient(): ApiClient {
  return {
    createConversation: vi.fn(async () => mockConversations[0]),
    exportConversation: vi.fn(async () => '# 后端导出'),
    getConversation: vi.fn(async (conversationId) => {
      return (
        mockConversations.find((conversation) => conversation.id === conversationId) ??
        mockConversations[0]
      )
    }),
    getModelRuntimeConfig: vi.fn(async () => ({
      baseUrl: '',
      apiKey: '',
      modelId: '',
    })),
    listConversations: vi.fn(async () => mockConversations),
    listModels: vi.fn(async () => mockModels),
    saveModelRuntimeConfig: vi.fn(async (config) => config),
    streamMessage: vi.fn((_conversationId, input) => {
      return new Promise<void>((_resolve, reject) => {
        input.signal?.addEventListener('abort', () => {
          reject(new DOMException('Aborted', 'AbortError'))
        })
      })
    }),
    updateConversation: vi.fn(async () => mockConversations[0]),
  }
}

test('renders the phase 0 chat prototype shell', () => {
  render(<App />)

  expect(screen.getByRole('heading', { name: 'AI 对话工作台' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: '新建会话' })).toBeInTheDocument()
  expect(screen.getByRole('combobox', { name: '模型选择' })).toBeInTheDocument()
  expect(screen.getByRole('textbox', { name: '系统提示词' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: '导出会话' })).toBeInTheDocument()
  expect(screen.getByPlaceholderText('输入问题...')).toBeInTheDocument()
})

test('edits and saves the local model connection from the settings panel', async () => {
  const client = createPendingStreamClient()

  render(<App api={client} />)

  fireEvent.change(await screen.findByRole('textbox', { name: '接口地址' }), {
    target: { value: 'http://127.0.0.1:11434/v1' },
  })
  fireEvent.change(screen.getByLabelText('API Key'), {
    target: { value: 'sk-local-visible' },
  })
  fireEvent.change(screen.getByRole('textbox', { name: '模型名' }), {
    target: { value: 'qwen3-local' },
  })
  fireEvent.click(screen.getByRole('button', { name: '保存模型连接' }))

  await waitFor(() => {
    expect(client.saveModelRuntimeConfig).toHaveBeenCalledWith({
      baseUrl: 'http://127.0.0.1:11434/v1',
      apiKey: 'sk-local-visible',
      modelId: 'qwen3-local',
    })
  })
})

test('stopping one backend stream does not stop the next stream', async () => {
  render(<App api={createPendingStreamClient()} />)

  const input = screen.getByRole('textbox', { name: '输入消息' })

  fireEvent.change(input, { target: { value: '第一条消息' } })
  fireEvent.click(screen.getByRole('button', { name: '发送消息' }))
  fireEvent.click(await screen.findByRole('button', { name: '停止生成' }))
  await waitFor(() => {
    expect(screen.getByRole('button', { name: '发送消息' })).toBeInTheDocument()
  })

  fireEvent.change(input, { target: { value: '第二条消息' } })
  fireEvent.click(screen.getByRole('button', { name: '发送消息' }))
  expect(await screen.findByRole('button', { name: '停止生成' })).toBeInTheDocument()
})

test('stops the conversation that owns the active stream after switching conversations', async () => {
  render(<App api={createPendingStreamClient()} />)

  const input = screen.getByRole('textbox', { name: '输入消息' })

  fireEvent.change(input, { target: { value: '需要在原会话停止的消息' } })
  fireEvent.click(screen.getByRole('button', { name: '发送消息' }))
  await screen.findByRole('button', { name: '停止生成' })
  fireEvent.click(screen.getByRole('button', { name: /后端接口契约/ }))
  fireEvent.click(screen.getByRole('button', { name: '停止生成' }))
  fireEvent.click(screen.getByRole('button', { name: /前端页面原型/ }))

  expect(screen.queryAllByText('生成中')).toHaveLength(0)
})

test('toggles both side panels from the chat header', () => {
  render(<App />)

  expect(screen.getByRole('complementary', { name: '会话列表' })).toBeInTheDocument()
  expect(screen.getByRole('complementary', { name: '设置面板' })).toBeInTheDocument()

  fireEvent.click(screen.getByRole('button', { name: '隐藏会话列表' }))
  expect(screen.queryByRole('complementary', { name: '会话列表' })).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: '显示会话列表' })).toBeInTheDocument()

  fireEvent.click(screen.getByRole('button', { name: '隐藏设置面板' }))
  expect(screen.queryByRole('complementary', { name: '设置面板' })).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: '显示设置面板' })).toBeInTheDocument()

  fireEvent.click(screen.getByRole('button', { name: '显示会话列表' }))
  fireEvent.click(screen.getByRole('button', { name: '显示设置面板' }))

  expect(screen.getByRole('complementary', { name: '会话列表' })).toBeInTheDocument()
  expect(screen.getByRole('complementary', { name: '设置面板' })).toBeInTheDocument()
})

test('filters conversations by search keyword', () => {
  render(<App />)

  fireEvent.change(screen.getByRole('searchbox', { name: '搜索会话' }), { target: { value: '后端' } })

  expect(screen.getByRole('button', { name: /后端接口契约/ })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /前端页面原型/ })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /子 agent 验证流程/ })).not.toBeInTheDocument()
})

test('copies an assistant reply to the clipboard', async () => {
  const writeText = vi.fn().mockResolvedValue(undefined)
  Object.defineProperty(navigator, 'clipboard', {
    configurable: true,
    value: { writeText },
  })

  render(<App />)

  fireEvent.click(screen.getByRole('button', { name: '复制回复' }))

  expect(writeText).toHaveBeenCalledWith(
    '第一版页面会保持前后端分离：左侧管理会话，中间负责对话，右侧放模型、系统提示词和导出动作。当前内容使用 mock 数据，后续会接 FastAPI。',
  )
  expect(await screen.findByRole('button', { name: '已复制' })).toBeInTheDocument()
})

test('shows a copy failure state when clipboard write fails', async () => {
  const writeText = vi.fn().mockRejectedValue(new Error('clipboard denied'))
  Object.defineProperty(navigator, 'clipboard', {
    configurable: true,
    value: { writeText },
  })

  render(<App />)

  fireEvent.click(screen.getByRole('button', { name: '复制回复' }))

  expect(writeText).toHaveBeenCalled()
  expect(await screen.findByRole('button', { name: '复制失败' })).toBeInTheDocument()
})

test('exports the active conversation as markdown', async () => {
  const exportedBlobs: Blob[] = []
  const createObjectUrl = vi.fn((blob: Blob) => {
    exportedBlobs.push(blob)
    return 'blob:conversation-export'
  })
  const revokeObjectUrl = vi.fn()
  const anchorClick = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined)

  Object.defineProperty(URL, 'createObjectURL', {
    configurable: true,
    value: createObjectUrl,
  })
  Object.defineProperty(URL, 'revokeObjectURL', {
    configurable: true,
    value: revokeObjectUrl,
  })

  render(<App />)

  fireEvent.click(screen.getByRole('button', { name: '导出会话' }))

  expect(anchorClick).toHaveBeenCalled()
  expect(createObjectUrl).toHaveBeenCalledTimes(1)
  expect(revokeObjectUrl).toHaveBeenCalledWith('blob:conversation-export')
  const exportedBlob = exportedBlobs[0]
  if (!exportedBlob) {
    throw new Error('Expected export to create a markdown blob.')
  }

  const exportedText = await exportedBlob.text()
  expect(exportedText).toContain('# 前端页面原型')
  expect(exportedText).toContain('## 系统提示词')
  expect(exportedText).toContain('先给我一个 AI 对话小工具的前端页面')
  expect(exportedText).toContain('第一版页面会保持前后端分离')
})
