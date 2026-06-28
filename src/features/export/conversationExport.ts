import type { Conversation, ModelOption } from '../../types/chat'

type ConversationExportOptions = {
  conversation: Conversation
  model: ModelOption
  systemPrompt: string
}

export function buildConversationMarkdown({ conversation, model, systemPrompt }: ConversationExportOptions) {
  const lines = [
    '# ' + conversation.title,
    '',
    '- 模型：' + model.name,
    '- 更新时间：' + conversation.updatedAt,
    '',
    '## 系统提示词',
    '',
    systemPrompt.trim() || '未设置',
    '',
    '## 消息记录',
    '',
  ]

  conversation.messages.forEach((message) => {
    lines.push('### ' + message.author + '（' + message.time + '）')
    lines.push('')
    lines.push(message.content.trim())
    lines.push('')
  })

  return lines.join('\n').replace(/\n{3,}/g, '\n\n').trim() + '\n'
}

export function createConversationExportFileName(conversationTitle: string) {
  const safeTitle = conversationTitle
    .trim()
    .replace(/[\\/:*?"<>|]/g, '-')
    .replace(/\s+/g, '-')
    .replace(/-+/g, '-')
    .replace(/^-|-$/g, '')

  return (safeTitle || 'conversation') + '.md'
}

export function downloadTextFile(fileName: string, content: string) {
  const blob = new Blob([content], { type: 'text/markdown;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')

  link.href = url
  link.download = fileName
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}
