import type { Conversation, ModelOption, UserSettings } from '../types/chat'

export const mockModels: ModelOption[] = [
  {
    id: 'deepseek-chat',
    name: 'DeepSeek Chat',
    provider: 'OpenAI-compatible',
    contextWindow: '64K',
    latency: '均衡',
  },
  {
    id: 'qwen-plus',
    name: 'Qwen Plus',
    provider: 'OpenAI-compatible',
    contextWindow: '128K',
    latency: '稳定',
  },
  {
    id: 'claude-code-backend',
    name: 'Claude Code Backend',
    provider: 'Local orchestration',
    contextWindow: '任务级',
    latency: '后端开发',
  },
]

export const initialSettings: UserSettings = {
  defaultModelId: 'deepseek-chat',
  systemPrompt: '你是一个谨慎、清晰、能解释取舍的本地 AI 助手。回答时优先给出可执行步骤。',
}

export const mockConversations: Conversation[] = [
  {
    id: 'conv-frontend-plan',
    title: '前端页面原型',
    summary: '确认 ChatGPT 式布局、模型选择和设置面板',
    updatedAt: '刚刚',
    modelId: 'deepseek-chat',
    status: 'streaming',
    messages: [
      {
        id: 'msg-1',
        role: 'user',
        author: '你',
        content: '先给我一个 AI 对话小工具的前端页面，后面再接后端。',
        time: '02:12',
        modelId: 'deepseek-chat',
      },
      {
        id: 'msg-2',
        role: 'assistant',
        author: 'AI 助手',
        content:
          '第一版页面会保持前后端分离：左侧管理会话，中间负责对话，右侧放模型、系统提示词和导出动作。当前内容使用 mock 数据，后续会接 FastAPI。',
        time: '02:13',
        modelId: 'deepseek-chat',
        streaming: true,
      },
    ],
  },
  {
    id: 'conv-backend-contract',
    title: '后端接口契约',
    summary: '健康检查、模型列表、会话读写、SSE 流式消息',
    updatedAt: '8 分钟前',
    modelId: 'qwen-plus',
    status: 'idle',
    messages: [
      {
        id: 'msg-3',
        role: 'assistant',
        author: 'AI 助手',
        content: '后端 API 会隐藏 API Key，只向前端暴露模型别名和会话数据。',
        time: '02:04',
        modelId: 'qwen-plus',
      },
    ],
  },
  {
    id: 'conv-verification-loop',
    title: '子 agent 验证流程',
    summary: '每个功能完成后进行规格验证和质量验证',
    updatedAt: '20 分钟前',
    modelId: 'deepseek-chat',
    status: 'idle',
    messages: [
      {
        id: 'msg-4',
        role: 'assistant',
        author: 'AI 助手',
        content: '每个阶段都会先本地实测，再把明确范围交给子 agent 独立审查。',
        time: '01:52',
        modelId: 'deepseek-chat',
      },
    ],
  },
]
