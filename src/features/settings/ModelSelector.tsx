import { Cpu } from 'lucide-react'
import type { ModelOption } from '../../types/chat'

type ModelSelectorProps = {
  models: ModelOption[]
  selectedModelId: string
  onSelectModel: (modelId: string) => void
}

export function ModelSelector({ models, selectedModelId, onSelectModel }: ModelSelectorProps) {
  return (
    <label className="model-select">
      <Cpu size={17} aria-hidden="true" />
      <span className="sr-only">模型选择</span>
      <select aria-label="模型选择" value={selectedModelId} onChange={(event) => onSelectModel(event.target.value)}>
        {models.map((model) => (
          <option key={model.id} value={model.id}>
            {model.name}
          </option>
        ))}
      </select>
    </label>
  )
}
