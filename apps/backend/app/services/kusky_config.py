"""Persistent runtime AI configuration for Kusky (Gemini API key & model)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.config import get_settings

ALLOWED_GEMINI_MODELS = (
    "gemini-2.5-flash",
    "gemini-2.5-pro",
    "gemini-2.0-flash",
)


def _config_path() -> Path:
    settings = get_settings()
    base = Path(settings.import_storage_dir)
    base.mkdir(parents=True, exist_ok=True)
    return base / "kusky_ai_config.json"


def _read_runtime_file() -> dict[str, Any]:
    path = _config_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_runtime_file(data: dict[str, Any]) -> None:
    path = _config_path()
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _mask_key(key: str) -> str:
    clean = key.strip()
    if not clean:
        return ""
    if len(clean) <= 8:
        return "*" * len(clean)
    return f"{clean[:4]}...{clean[-4:]}"


def get_effective_gemini_config() -> tuple[str, str]:
    """Return (api_key, model_name) prioritizing runtime UI config over .env."""
    settings = get_settings()
    runtime = _read_runtime_file()
    runtime_key = str(runtime.get("gemini_api_key") or "").strip()
    runtime_model = str(runtime.get("gemini_model") or "").strip()

    api_key = runtime_key or settings.gemini_api_key.strip()
    model = runtime_model or settings.gemini_model.strip() or "gemini-2.5-flash"
    return api_key, model


def get_assistant_config_status(rag_chunks_indexed: int = 0) -> dict[str, Any]:
    settings = get_settings()
    runtime = _read_runtime_file()
    runtime_key = str(runtime.get("gemini_api_key") or "").strip()
    env_key = settings.gemini_api_key.strip()
    effective_key, effective_model = get_effective_gemini_config()
    openrouter_configured = bool(settings.openrouter_api_key.strip())

    if openrouter_configured:
        active_engine = "openrouter-rag"
        key_source = "env"
    else:
        active_engine = "local-rag"
        key_source = "none"

    return {
        "gemini_configured": bool(effective_key),
        "gemini_key_masked": _mask_key(effective_key),
        "gemini_key_source": key_source,
        "gemini_model": effective_model,
        "allowed_models": list(ALLOWED_GEMINI_MODELS),
        "openrouter_configured": openrouter_configured,
        "openrouter_model": settings.openrouter_model,
        "active_engine": active_engine,
        "rag_chunks_indexed": rag_chunks_indexed,
        "env_gemini_present": bool(env_key),
    }


def test_openrouter_connection() -> dict[str, Any]:
    settings = get_settings()
    model = settings.openrouter_model.strip()
    if not settings.openrouter_api_key.strip():
        return {"ok": False, "model": model, "detail": "Falta OPENROUTER_API_KEY en el entorno del servidor."}
    request = Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=json.dumps({"model": model, "messages": [{"role": "user", "content": "Responde OK."}], "max_tokens": 64}).encode(),
        headers={"Authorization": f"Bearer {settings.openrouter_api_key.strip()}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=30) as response:
            result = json.load(response)
        if not result.get("choices"):
            return {"ok": False, "model": model, "detail": "OpenRouter no devolvió una respuesta del modelo."}
        actual_model = str(result.get("model") or model)
        return {"ok": True, "model": actual_model, "detail": f"Conexión exitosa con OpenRouter. Modelo utilizado: {actual_model}."}
    except HTTPError as error:
        return {"ok": False, "model": model, "detail": f"OpenRouter devolvió HTTP {error.code}. Revisa la clave, el modelo y el saldo."}
    except (URLError, TimeoutError, ValueError, OSError):
        return {"ok": False, "model": model, "detail": "No se pudo conectar con OpenRouter. Revisa la conexión del servidor."}


def save_assistant_config(
    *,
    gemini_api_key: str | None = None,
    gemini_model: str | None = None,
    clear_key: bool = False,
    rag_chunks_indexed: int = 0,
) -> dict[str, Any]:
    current = _read_runtime_file()
    if clear_key:
        current.pop("gemini_api_key", None)
    elif gemini_api_key is not None and gemini_api_key.strip():
        current["gemini_api_key"] = gemini_api_key.strip()

    if gemini_model is not None and gemini_model.strip():
        chosen = gemini_model.strip()
        if chosen in ALLOWED_GEMINI_MODELS:
            current["gemini_model"] = chosen

    _write_runtime_file(current)
    return get_assistant_config_status(rag_chunks_indexed=rag_chunks_indexed)


def test_gemini_connection() -> dict[str, Any]:
    api_key, model = get_effective_gemini_config()
    if not api_key:
        return {
            "ok": False,
            "model": model,
            "detail": "No hay ninguna API key de Gemini configurada (ni en Configuración ni en GEMINI_API_KEY).",
        }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload = {
        "contents": [{"role": "user", "parts": [{"text": "Responde únicamente con la palabra OK."}]}],
        "generationConfig": {"temperature": 0.0, "maxOutputTokens": 16},
    }
    req = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(req, timeout=15) as resp:
            raw = json.load(resp)
        parts = raw.get("candidates", [{}])[0].get("content", {}).get("parts", [])
        reply = "".join(str(p.get("text", "")) for p in parts).strip()
        return {
            "ok": True,
            "model": model,
            "detail": f"Conexión exitosa con Gemini ({model}). Respuesta de prueba: {reply or 'OK'}.",
        }
    except HTTPError as err:
        body = ""
        try:
            body = err.read().decode("utf-8", errors="ignore")[:220]
        except Exception:
            pass
        return {
            "ok": False,
            "model": model,
            "detail": f"Gemini devolvió HTTP {err.code}. Verifica que la API key sea válida y tenga cuota. {body}",
        }
    except (URLError, TimeoutError, Exception) as err:
        return {
            "ok": False,
            "model": model,
            "detail": f"No se pudo conectar con Gemini ({model}): {err}",
        }
