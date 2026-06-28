import { Download, KeyRound, Save, Server, Settings2, ShieldCheck } from 'lucide-react'
import type { Conversation, ModelOption, ModelRuntimeConfig } from '../../types/chat'

type SettingsPanelProps = {
  activeConversation: Conversation
  isSavingModelRuntimeConfig: boolean
  model: ModelOption
  modelRuntimeConfig: ModelRuntimeConfig
  systemPrompt: string
  onExportConversation: () => void
  onModelRuntimeConfigChange: (field: keyof ModelRuntimeConfig, value: string) => void
  onSaveModelRuntimeConfig: () => void
  onSystemPromptChange: (systemPrompt: string) => void
}

export function SettingsPanel({
  activeConversation,
  isSavingModelRuntimeConfig,
  model,
  modelRuntimeConfig,
  systemPrompt,
  onExportConversation,
  onModelRuntimeConfigChange,
  onSaveModelRuntimeConfig,
  onSystemPromptChange,
}: SettingsPanelProps) {
  return (
    <aside className="settings-panel" aria-label="设置面板">
      <div className="panel-heading">
        <Settings2 size={18} aria-hidden="true" />
        <h2>设置</h2>
      </div>

      <section className="settings-section" aria-labelledby="prompt-heading">
        <h3 id="prompt-heading">系统提示词</h3>
        <label className="prompt-editor">
          <span className="sr-only">系统提示词</span>
          <textarea
            aria-label="系统提示词"
            value={systemPrompt}
            onChange={(event) => onSystemPromptChange(event.target.value)}
          />
        </label>
      </section>

      <section className="settings-section" aria-labelledby="runtime-heading">
        <h3 id="runtime-heading">运行状态</h3>
        <dl className="status-list">
          <div>
            <dt>
              <Server size={15} aria-hidden="true" />
              模型
            </dt>
            <dd>{model.name}</dd>
          </div>
          <div>
            <dt>
              <ShieldCheck size={15} aria-hidden="true" />
              密钥
            </dt>
            <dd>前端可配置</dd>
          </div>
          <div>
            <dt>
              <KeyRound size={15} aria-hidden="true" />
              会话
            </dt>
            <dd>{activeConversation.messages.length} 条消息</dd>
          </div>
        </dl>
      </section>

      <section className="settings-section" aria-labelledby="model-config-heading">
        <h3 id="model-config-heading">模型连接</h3>
        <div className="config-grid">
          <label className="config-field">
            <span>接口地址</span>
            <input
              value={modelRuntimeConfig.baseUrl}
              placeholder="http://127.0.0.1:11434/v1"
              spellCheck={false}
              onChange={(event) => onModelRuntimeConfigChange('baseUrl', event.target.value)}
            />
          </label>
          <label className="config-field">
            <span>API Key</span>
            <input
              value={modelRuntimeConfig.apiKey}
              type="password"
              placeholder="sk-..."
              autoComplete="new-password"
              spellCheck={false}
              onChange={(event) => onModelRuntimeConfigChange('apiKey', event.target.value)}
            />
          </label>
          <label className="config-field">
            <span>模型名</span>
            <input
              value={modelRuntimeConfig.modelId}
              placeholder="deepseek-chat"
              spellCheck={false}
              onChange={(event) => onModelRuntimeConfigChange('modelId', event.target.value)}
            />
          </label>
        </div>
        <button
          type="button"
          className="secondary-action config-save"
          disabled={isSavingModelRuntimeConfig}
          onClick={onSaveModelRuntimeConfig}
        >
          <Save size={17} aria-hidden="true" />
          {isSavingModelRuntimeConfig ? '保存中' : '保存模型连接'}
        </button>
      </section>

      <button type="button" className="secondary-action" onClick={onExportConversation}>
        <Download size={17} aria-hidden="true" />
        导出会话
      </button>
    </aside>
  )
}
