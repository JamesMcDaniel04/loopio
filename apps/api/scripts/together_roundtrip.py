"""Credential-gated Together fine-tuning round-trip spike.

This creates a paid fine-tuning job. It intentionally lives outside the app.
"""

import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from loopforge.providers import TogetherProvider  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("jsonl", type=Path)
    parser.add_argument("--model", default="Qwen/Qwen3.5-4B")
    parser.add_argument("--poll-seconds", type=int, default=60)
    args = parser.parse_args()
    api_key = os.getenv("TOGETHER_API_KEY")
    if not api_key:
        print("TOGETHER_API_KEY is not configured; real-provider gate remains pending.")
        return 2
    provider = TogetherProvider(api_key)
    provider.validate_credential()
    file_id = provider.upload_training_file(args.jsonl.read_text())
    print(f"Uploaded training file: {file_id}")
    job_id = provider.create_job(file_id, args.model)
    print(f"Created fine-tune job: {job_id}")
    while True:
        state = provider.retrieve_job(job_id)
        print(f"Status: {state.raw_status}")
        if state.status == "failed":
            raise RuntimeError(state.error or "Fine-tune failed")
        if state.status == "complete":
            assert state.candidate_model_id
            output = provider.inference(state.candidate_model_id, "Reply with the word ready.")
            print(f"Candidate model: {state.candidate_model_id}")
            print(f"Inference: {output}")
            return 0
        time.sleep(args.poll_seconds)


if __name__ == "__main__":
    raise SystemExit(main())
