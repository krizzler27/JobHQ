"""Local llama-cpp-python runtime adapter, lazy loader, and RAM unloader."""

import gc
import logging
import os
import threading
import time
from typing import Protocol

from backend.llm.downloader import list_downloaded_models, resolve_model_path
from backend.llm.prompts import SlmPromptBuilder, extract_json_object

logger = logging.getLogger("job_tracker.llm")


def get_optimal_cpu_threads() -> int:
    """Calculates a safe CPU thread count that avoids freezing low-end laptops."""
    cores = os.cpu_count() or 4
    return max(1, min(cores // 2, 6))


def is_llama_cpp_installed() -> bool:
    try:
        import llama_cpp  # type: ignore  # noqa: F401

        return True
    except ImportError:
        return False


class LocalLlmProvider(Protocol):
    def parse_email(self, sender: str, subject: str, body: str) -> dict | None:
        ...


class LlamaCppPythonAdapter:
    """Runs quantized GGUF models directly via llama-cpp-python on CPU."""

    _lock = threading.Lock()
    _cached_instance = None
    _cached_path = ""
    _cached_threads = 0

    def __init__(self, model_path: str) -> None:
        self.model_path = resolve_model_path(model_path)
        self.threads = get_optimal_cpu_threads()

    def _get_llm(self):
        if not self.model_path or not os.path.isfile(self.model_path):
            return None
        if (
            LlamaCppPythonAdapter._cached_instance is not None
            and LlamaCppPythonAdapter._cached_path == self.model_path
            and LlamaCppPythonAdapter._cached_threads == self.threads
        ):
            return LlamaCppPythonAdapter._cached_instance

        if LlamaCppPythonAdapter._cached_instance is not None:
            self._release_locked()

        from llama_cpp import Llama  # type: ignore

        logger.info(
            "[llm] Loading GGUF model '%s' (n_ctx=2048, threads=%d)...",
            os.path.basename(self.model_path),
            self.threads,
        )
        load_t0 = time.monotonic()
        llm = Llama(
            model_path=self.model_path,
            n_ctx=2048,
            n_threads=self.threads,
            n_gpu_layers=0,
            verbose=False,
        )
        logger.info(
            "[llm] Loaded GGUF model '%s' in %.2fs.",
            os.path.basename(self.model_path),
            time.monotonic() - load_t0,
        )
        LlamaCppPythonAdapter._cached_instance = llm
        LlamaCppPythonAdapter._cached_path = self.model_path
        LlamaCppPythonAdapter._cached_threads = self.threads
        return llm

    @classmethod
    def _release_locked(cls) -> bool:
        inst = cls._cached_instance
        if inst is None:
            return False
        close_fn = getattr(inst, "close", None)
        if callable(close_fn):
            try:
                close_fn()
            except Exception:
                pass
        cls._cached_instance = None
        cls._cached_path = ""
        cls._cached_threads = 0
        del inst
        gc.collect()
        logger.info("[llm] Unloaded local AI model from RAM.")
        return True

    @classmethod
    def unload(cls) -> bool:
        with cls._lock:
            return cls._release_locked()

    def parse_email(self, sender: str, subject: str, body: str) -> dict | None:
        try:
            with LlamaCppPythonAdapter._lock:
                llm = self._get_llm()
                if llm is None:
                    return None
                messages = SlmPromptBuilder.build_extraction_messages(sender, subject, body)
                out = llm.create_chat_completion(
                    messages=messages,
                    temperature=0.05,
                    max_tokens=160,
                    response_format={"type": "json_object"},
                )
            content = out.get("choices", [{}])[0].get("message", {}).get("content", "")
            return extract_json_object(content)
        except Exception as exc:
            logger.warning("[llm] Parse error for '%s': %s", subject[:60], exc)
            return None

    def extract_resume_profile(
        self,
        resume_text: str,
        progress_cb=None,
        cancel_event=None,
    ) -> dict | None:
        t0 = time.monotonic()
        try:
            logger.info(
                "[llm] Starting local AI resume extraction (model=%s, input_chars=%d)...",
                os.path.basename(self.model_path),
                len(resume_text),
            )
            with LlamaCppPythonAdapter._lock:
                llm = self._get_llm()
                if llm is None:
                    logger.warning("[llm] Resume extraction skipped: model file unavailable.")
                    return None
                if cancel_event is not None and cancel_event.is_set():
                    logger.info("[llm] Resume extraction cancelled before inference.")
                    return None
                messages = SlmPromptBuilder.build_resume_extraction_messages(resume_text)
                logger.info(
                    "[llm] Evaluating prompt and streaming JSON response (max_tokens=512)..."
                )
                if progress_cb:
                    progress_cb(
                        {
                            "phase": "ai_extracting",
                            "percent": 35,
                            "message": "Analyzing your experience with AI...",
                        }
                    )
                chunks: list[str] = []
                token_count = 0
                stream = llm.create_chat_completion(
                    messages=messages,
                    temperature=0.05,
                    max_tokens=512,
                    stream=True,
                    response_format={"type": "json_object"},
                )
                for part in stream:
                    if cancel_event is not None and cancel_event.is_set():
                        logger.info("[llm] Resume extraction cancelled at %d tokens.", token_count)
                        return None
                    delta = part.get("choices", [{}])[0].get("delta", {}).get("content", "")
                    if delta:
                        chunks.append(delta)
                        token_count += 1
                        if token_count == 1 or token_count % 20 == 0:
                            if token_count == 1 or token_count % 30 == 0:
                                logger.info(
                                    "[llm] Generated %d token(s) (%.1fs elapsed)...",
                                    token_count,
                                    time.monotonic() - t0,
                                )
                            if progress_cb:
                                pct = min(96, 40 + int((token_count / 320) * 56))
                                if pct < 60:
                                    step_msg = "Reading roles and experience..."
                                elif pct < 80:
                                    step_msg = "Extracting skills and tech stack..."
                                else:
                                    step_msg = "Finalizing profile summary..."
                                progress_cb(
                                    {
                                        "phase": "ai_extracting",
                                        "percent": pct,
                                        "message": step_msg,
                                    }
                                )
            content = "".join(chunks)
            parsed = extract_json_object(content)
            if not parsed and content.strip():
                logger.warning("[llm] Unparseable AI JSON snippet: %s", content.strip()[:200])
            logger.info(
                "[llm] Local AI resume extraction finished in %.2fs (tokens=%d, parsed=%s).",
                time.monotonic() - t0,
                token_count,
                bool(parsed),
            )
            return parsed
        except Exception as exc:
            logger.warning("[llm] Resume extraction error after %.2fs: %s", time.monotonic() - t0, exc)
            return None


def get_llm_adapter(backend: str, model_path: str) -> LocalLlmProvider | None:
    if backend == "llama_cpp_python":
        return LlamaCppPythonAdapter(model_path=model_path)
    return None


def get_llm_status() -> dict:
    return {
        "llama_cpp_installed": is_llama_cpp_installed(),
        "auto_cpu_threads": get_optimal_cpu_threads(),
        "downloaded_models": list_downloaded_models(),
    }


def test_llm_engine(backend: str, model_path: str) -> dict:
    if backend == "rules":
        return {
            "ok": True,
            "backend": "rules",
            "message": "Built-in reader is active and ready to scan emails right away.",
        }

    if backend == "llama_cpp_python":
        if not is_llama_cpp_installed():
            return {
                "ok": False,
                "backend": "llama_cpp_python",
                "message": (
                    "The local AI runner is not installed yet. Run install.bat (Windows), "
                    "./install.sh (Mac/Linux), or `uv sync` in the project folder."
                ),
            }
        resolved = resolve_model_path(model_path)
        if not resolved or not os.path.isfile(resolved):
            return {
                "ok": False,
                "backend": "llama_cpp_python",
                "message": (
                    "No model file found yet. Pick a model below and click Download, "
                    "or enter the path to an existing .gguf file."
                ),
            }
        return {
            "ok": True,
            "backend": "llama_cpp_python",
            "message": (
                f"Local AI model is ready ({os.path.basename(resolved)}). "
                f"Using {get_optimal_cpu_threads()} CPU threads automatically."
            ),
        }

    return {"ok": False, "backend": backend, "message": "Unknown email reader selected."}
