from loopforge.providers import MockProvider


def test_mock_provider_is_deterministic() -> None:
    provider = MockProvider()
    file_id = provider.upload_training_file('{"messages":[]}')
    job_id = provider.create_job(file_id, "base")
    state = provider.retrieve_job(job_id)
    assert state.status == "complete"
    assert state.candidate_model_id
    assert provider.inference(state.candidate_model_id, "hello") == "Improved response: hello"
