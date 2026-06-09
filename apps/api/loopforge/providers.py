import hashlib
import json
from abc import ABC, abstractmethod
from typing import Any

import httpx

from .schemas import ProviderState


class TrainingProvider(ABC):
    @abstractmethod
    def validate_credential(self) -> bool: ...

    @abstractmethod
    def upload_training_file(self, jsonl: str) -> str: ...

    @abstractmethod
    def create_job(self, file_id: str, base_model: str) -> str: ...

    @abstractmethod
    def retrieve_job(self, job_id: str) -> ProviderState: ...

    @abstractmethod
    def inference(self, model: str, prompt: str) -> str: ...

    @abstractmethod
    def cancel(self, job_id: str) -> None: ...


class MockProvider(TrainingProvider):
    def __init__(self, api_key: str = "") -> None:
        self.api_key = api_key

    def validate_credential(self) -> bool:
        return True

    def upload_training_file(self, jsonl: str) -> str:
        return f"mock-file-{hashlib.sha256(jsonl.encode()).hexdigest()[:12]}"

    def create_job(self, file_id: str, base_model: str) -> str:
        return f"mock-job-{hashlib.sha256(f'{file_id}{base_model}'.encode()).hexdigest()[:12]}"

    def retrieve_job(self, job_id: str) -> ProviderState:
        return ProviderState(
            status="complete",
            raw_status="simulated_completed",
            candidate_model_id=f"loopforge/mock-candidate:{job_id[-8:]}",
        )

    def inference(self, model: str, prompt: str) -> str:
        if "candidate" in model:
            return f"Improved response: {prompt.strip()}"
        return f"Baseline response: {prompt.strip()}"

    def cancel(self, job_id: str) -> None:
        return None


class TogetherProvider(TrainingProvider):
    base_url = "https://api.together.xyz/v1"

    def __init__(self, api_key: str) -> None:
        self.client = httpx.Client(
            base_url=self.base_url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=60,
        )

    def _json(self, response: httpx.Response) -> dict[str, Any]:
        response.raise_for_status()
        return response.json()

    def validate_credential(self) -> bool:
        response = self.client.get("/models")
        response.raise_for_status()
        return True

    def upload_training_file(self, jsonl: str) -> str:
        response = self.client.post(
            "/files/upload",
            data={"purpose": "fine-tune"},
            files={"file": ("loopforge-training.jsonl", jsonl.encode(), "application/jsonl")},
        )
        return self._json(response)["id"]

    def create_job(self, file_id: str, base_model: str) -> str:
        payload = {"training_file": file_id, "model": base_model, "n_epochs": 1}
        return self._json(self.client.post("/fine-tunes", json=payload))["id"]

    def retrieve_job(self, job_id: str) -> ProviderState:
        data = self._json(self.client.get(f"/fine-tunes/{job_id}"))
        raw = str(data.get("status", "unknown")).lower()
        if raw in {"completed", "complete", "succeeded"}:
            status = "complete"
        elif raw in {"failed", "cancelled", "canceled", "error"}:
            status = "failed"
        elif raw in {"running", "training", "uploading"}:
            status = "training"
        else:
            status = "queued"
        return ProviderState(
            status=status,
            raw_status=raw,
            candidate_model_id=data.get("model_output_name") or data.get("fine_tuned_model"),
            error=data.get("error"),
        )

    def inference(self, model: str, prompt: str) -> str:
        data = self._json(
            self.client.post(
                "/chat/completions",
                json={"model": model, "messages": [{"role": "user", "content": prompt}]},
            )
        )
        return data["choices"][0]["message"]["content"]

    def cancel(self, job_id: str) -> None:
        self.client.post(f"/fine-tunes/{job_id}/cancel").raise_for_status()


def get_provider(provider: str, api_key: str = "") -> TrainingProvider:
    if provider == "mock":
        return MockProvider(api_key)
    if provider == "together":
        return TogetherProvider(api_key)
    raise ValueError(f"Unsupported training provider: {provider}")


def examples_to_jsonl(examples: list[list[dict[str, str]]]) -> str:
    return "\n".join(
        json.dumps({"messages": messages}, separators=(",", ":")) for messages in examples
    )
