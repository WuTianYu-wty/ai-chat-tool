import { Bot, Copy, UserRound } from 'lucide-react'
import type { Conversation, ModelOption } from '../../types/chat'

type ChatViewProps = {
  conversation: Conversation
  copyFailedMessageId: string | null
  copiedMessageId: string | null
  model: ModelOption
  onCopyMessage: (message: Conversation['messages'][number]) => void
}

export function ChatView({
  conversation,
  copyFailedMessageId,
  copiedMessageId,
  model,
  onCopyMessage,
}: ChatViewProps) {
  return (
    <section className="message-stream" aria-label="消息列表">
      <div className="conversation-intro">
        <div>
          <p className="eyebrow">当前会话</p>
          <h2>{conversation.title}</h2>
        </div>
        <div className="model-chip">
          <span>{model.provider}</span>
          <strong>{model.contextWindow}</strong>
        </div>
      </div>

      <ol className="message-list">
        {conversation.messages.map((message) => (
          <li key={message.id} className={'message-row ' + message.role}>
            <div className="avatar" aria-hidden="true">
              {message.role === 'user' ? <UserRound size={18} /> : <Bot size={18} />}
            </div>
            <article className="message-body">
              <header>
                <strong>{message.author}</strong>
                <span>{message.time}</span>
                {message.streaming ? <em>生成中</em> : null}
              </header>
              <p>{message.content}</p>
              {message.role === 'assistant' ? (
                <button
                  type="button"
                  className={
                    copiedMessageId === message.id
                      ? 'icon-button copied'
                      : copyFailedMessageId === message.id
                        ? 'icon-button copy-failed'
                        : 'icon-button'
                  }
                  aria-label={
                    copiedMessageId === message.id
                      ? '已复制'
                      : copyFailedMessageId === message.id
                        ? '复制失败'
                        : '复制回复'
                  }
                  onClick={() => onCopyMessage(message)}
                >
                  {copiedMessageId === message.id ? (
                    '已'
                  ) : copyFailedMessageId === message.id ? (
                    '失'
                  ) : (
                    <Copy size={15} aria-hidden="true" />
                  )}
                </button>
              ) : null}
            </article>
          </li>
        ))}
      </ol>
    </section>
  )
}
