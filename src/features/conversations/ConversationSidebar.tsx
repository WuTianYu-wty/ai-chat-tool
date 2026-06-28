import { useMemo, useState } from 'react'
import { Clock3, MessageSquareText, Plus, Search } from 'lucide-react'
import type { Conversation } from '../../types/chat'

type ConversationSidebarProps = {
  conversations: Conversation[]
  activeConversationId: string
  onCreateConversation: () => void
  onSelectConversation: (conversationId: string) => void
}

export function ConversationSidebar({
  conversations,
  activeConversationId,
  onCreateConversation,
  onSelectConversation,
}: ConversationSidebarProps) {
  const [searchKeyword, setSearchKeyword] = useState('')
  const filteredConversations = useMemo(() => {
    const keyword = searchKeyword.trim().toLowerCase()

    if (!keyword) {
      return conversations
    }

    return conversations.filter((conversation) => {
      const searchableText = (conversation.title + ' ' + conversation.summary).toLowerCase()
      return searchableText.includes(keyword)
    })
  }, [conversations, searchKeyword])

  return (
    <aside className="conversation-sidebar" aria-label="会话列表">
      <div className="brand-lockup">
        <div className="brand-mark" aria-hidden="true">
          AI
        </div>
        <div>
          <p className="brand-title">对话中枢</p>
          <p className="brand-subtitle">本机原型</p>
        </div>
      </div>

      <button type="button" className="primary-action" onClick={onCreateConversation}>
        <Plus size={17} aria-hidden="true" />
        新建会话
      </button>

      <label className="search-box">
        <Search size={16} aria-hidden="true" />
        <span className="sr-only">搜索会话</span>
        <input
          type="search"
          placeholder="搜索会话"
          value={searchKeyword}
          onChange={(event) => setSearchKeyword(event.target.value)}
        />
      </label>

      <nav className="conversation-list" aria-label="最近会话">
        {filteredConversations.map((conversation) => {
          const isActive = conversation.id === activeConversationId

          return (
            <button
              key={conversation.id}
              type="button"
              className={isActive ? 'conversation-item active' : 'conversation-item'}
              onClick={() => onSelectConversation(conversation.id)}
            >
              <span className="conversation-icon" aria-hidden="true">
                <MessageSquareText size={17} />
              </span>
              <span className="conversation-copy">
                <strong>{conversation.title}</strong>
                <span>{conversation.summary}</span>
                <small>
                  <Clock3 size={13} aria-hidden="true" />
                  {conversation.updatedAt}
                </small>
              </span>
              {conversation.status === 'streaming' ? <span className="live-dot" aria-label="生成中" /> : null}
            </button>
          )
        })}
        {filteredConversations.length === 0 ? <p className="empty-conversations">没有匹配的会话</p> : null}
      </nav>
    </aside>
  )
}
