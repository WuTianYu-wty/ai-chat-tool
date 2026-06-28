import { useState } from 'react'
import { PanelLeftClose, PanelLeftOpen, PanelRightClose, PanelRightOpen } from 'lucide-react'
import './App.css'
import { ChatView } from './features/chat/ChatView'
import { Composer } from './features/chat/Composer'
import { ConversationSidebar } from './features/conversations/ConversationSidebar'
import { ModelSelector } from './features/settings/ModelSelector'
import { SettingsPanel } from './features/settings/SettingsPanel'
import { useChatWorkspace } from './hooks/useChatWorkspace'
import type { ApiClient } from './services/apiClient'

type AppProps = {
  api?: ApiClient
}

function App({ api }: AppProps = {}) {
  const [isSidebarVisible, setIsSidebarVisible] = useState(true)
  const [isSettingsVisible, setIsSettingsVisible] = useState(true)
  const workspace = useChatWorkspace({ api })
  const shellClassName = [
    'workspace-shell',
    isSidebarVisible ? '' : 'sidebar-hidden',
    isSettingsVisible ? '' : 'settings-hidden',
  ]
    .filter(Boolean)
    .join(' ')

  return (
    <main className={shellClassName}>
      {isSidebarVisible ? (
        <ConversationSidebar
          activeConversationId={workspace.activeConversation.id}
          conversations={workspace.conversations}
          onCreateConversation={workspace.handleNewConversation}
          onSelectConversation={workspace.setActiveConversationId}
        />
      ) : null}

      <section className="chat-panel" aria-label="聊天区域">
        <header className="chat-header">
          <div className="layout-controls" aria-label="布局控制">
            <button
              type="button"
              className="panel-toggle"
              aria-label={isSidebarVisible ? '隐藏会话列表' : '显示会话列表'}
              title={isSidebarVisible ? '隐藏会话列表' : '显示会话列表'}
              onClick={() => setIsSidebarVisible((current) => !current)}
            >
              {isSidebarVisible ? (
                <PanelLeftClose size={18} aria-hidden="true" />
              ) : (
                <PanelLeftOpen size={18} aria-hidden="true" />
              )}
            </button>
            <button
              type="button"
              className="panel-toggle"
              aria-label={isSettingsVisible ? '隐藏设置面板' : '显示设置面板'}
              title={isSettingsVisible ? '隐藏设置面板' : '显示设置面板'}
              onClick={() => setIsSettingsVisible((current) => !current)}
            >
              {isSettingsVisible ? (
                <PanelRightClose size={18} aria-hidden="true" />
              ) : (
                <PanelRightOpen size={18} aria-hidden="true" />
              )}
            </button>
          </div>
          <div className="chat-title">
            <p className="eyebrow">Local AI Console</p>
            <h1>AI 对话工作台</h1>
          </div>
          <ModelSelector
            models={workspace.models}
            selectedModelId={workspace.activeModel.id}
            onSelectModel={workspace.setActiveModelId}
          />
        </header>

        {workspace.workspaceError ? (
          <div className="workspace-error" role="status">
            {workspace.workspaceError}
          </div>
        ) : null}

        <ChatView
          conversation={workspace.activeConversation}
          copyFailedMessageId={workspace.copyFailedMessageId}
          copiedMessageId={workspace.copiedMessageId}
          model={workspace.activeModel}
          onCopyMessage={workspace.handleCopyMessage}
        />

        <Composer
          draft={workspace.draft}
          isStreaming={workspace.isStreaming}
          onDraftChange={workspace.setDraft}
          onSendMessage={workspace.handleSendMessage}
          onStopStreaming={workspace.handleStopStreaming}
        />
      </section>

      {isSettingsVisible ? (
        <SettingsPanel
          activeConversation={workspace.activeConversation}
          isSavingModelRuntimeConfig={workspace.isSavingModelRuntimeConfig}
          model={workspace.activeModel}
          modelRuntimeConfig={workspace.modelRuntimeConfig}
          systemPrompt={workspace.systemPrompt}
          onExportConversation={workspace.handleExportConversation}
          onModelRuntimeConfigChange={workspace.setModelRuntimeConfigField}
          onSaveModelRuntimeConfig={workspace.handleSaveModelRuntimeConfig}
          onSystemPromptChange={workspace.setSystemPrompt}
        />
      ) : null}
    </main>
  )
}

export default App
