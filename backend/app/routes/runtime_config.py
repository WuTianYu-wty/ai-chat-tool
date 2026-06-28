"""本机运行时配置 API。"""

from fastapi import APIRouter, Request

from app.schemas import RuntimeModelConfig

router = APIRouter()


def _get_runtime_model_config(request: Request) -> RuntimeModelConfig:
    return getattr(request.app.state, "runtime_model_config", RuntimeModelConfig())


@router.get("/api/runtime-config/model", response_model=RuntimeModelConfig)
def runtime_model_config_detail(request: Request):
    return _get_runtime_model_config(request)


@router.put("/api/runtime-config/model", response_model=RuntimeModelConfig)
def runtime_model_config_update(body: RuntimeModelConfig, request: Request):
    request.app.state.runtime_model_config = body
    return body
