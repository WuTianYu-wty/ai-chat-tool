import { Send, Square } from 'lucide-react'
import type { FormEvent } from 'react'

type ComposerProps = {
  draft: string
  isStreaming: boolean
  onDraftChange: (draft: string) => void
  onSendMessage: () => void
  onStopStreaming: () => void
}

export function Composer({ draft, isStreaming, onDraftChange, onSendMessage, onStopStreaming }: ComposerProps) {
  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    onSendMessage()
  }

  return (
    <form className="composer" onSubmit={handleSubmit}>
      <textarea
        aria-label="输入消息"
        placeholder="输入问题..."
        value={draft}
        rows={2}
        onChange={(event) => onDraftChange(event.target.value)}
      />
      <div className="composer-actions">
        {isStreaming ? (
          <button type="button" className="icon-command danger" aria-label="停止生成" onClick={onStopStreaming}>
            <Square size={16} aria-hidden="true" />
          </button>
        ) : (
          <button type="submit" className="icon-command" aria-label="发送消息" disabled={!draft.trim()}>
            <Send size={17} aria-hidden="true" />
          </button>
        )}
      </div>
    </form>
  )
}
