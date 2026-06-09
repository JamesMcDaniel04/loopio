import io

from loopforge.schemas import EvalCreate
from loopforge.security import decrypt_secret, encrypt_secret
from loopforge.services import recommendation


def rows(count: int = 15) -> list[dict]:
    return [
        {
            "input": f"Question {index}",
            "output": f"Bad answer {index}",
            "feedback": "Incorrect",
            "model": "baseline-model",
        }
        for index in range(count)
    ]


def test_security_round_trip() -> None:
    encrypted = encrypt_secret("secret-value")
    assert encrypted != "secret-value"
    assert decrypt_secret(encrypted) == "secret-value"


def test_import_preview(client) -> None:
    response = client.post(
        "/imports/preview",
        files={"file": ("traces.csv", io.BytesIO(b"input,output,feedback\nQ,A,bad\n"), "text/csv")},
    )
    assert response.status_code == 200
    assert response.json()["count"] == 1
    assert response.json()["columns"] == ["input", "output", "feedback"]


def test_full_mock_workflow(client) -> None:
    response = client.post("/imports", json={"rows": rows()})
    assert response.json() == {"imported": 15}

    corrections = client.get("/corrections").json()
    assert len(corrections) == 15
    for correction in corrections:
        response = client.patch(
            f"/corrections/{correction['id']}",
            json={
                "action": "approve",
                "corrected_output": f"Correct {correction['input']}",
                "tags": [],
            },
        )
        assert response.status_code == 200

    dataset = client.post("/datasets").json()
    assert dataset["example_count"] == 15
    assert dataset["eval_count"] == 3
    assert dataset["training_count"] == 12

    blocked = client.get(f"/datasets/{dataset['id']}/export")
    assert blocked.status_code == 400
    exported = client.get(f"/datasets/{dataset['id']}/export?pii_acknowledged=true")
    assert exported.status_code == 200
    assert exported.text.count("\n") == 11

    job = client.post(
        "/jobs",
        json={
            "dataset_id": dataset["id"],
            "provider": "mock",
            "base_model": "mock-baseline",
            "pii_acknowledged": True,
        },
    ).json()
    complete = client.get(f"/jobs/{job['id']}").json()
    assert complete["status"] == "complete"
    assert complete["simulated"] is True

    eval_run = client.post(
        f"/jobs/{job['id']}/evals",
        json={"baseline_model": "mock-baseline", "pii_acknowledged": True},
    ).json()
    assert eval_run["eval_count"] == 3
    assert eval_run["recommendation"] == "needs_more_data"
    assert eval_run["simulated"] is True
    report = client.get(f"/jobs/{job['id']}/report").json()
    assert len(report["eval"]["results"]) == 3


def test_recommendation_rules() -> None:
    config = EvalCreate(baseline_model="base", pii_acknowledged=True)
    assert recommendation(10, 9, 0, config)[0] == "needs_more_data"
    assert recommendation(20, 15, 1, config)[0] == "passed_gate"
    assert recommendation(20, 5, 5, config)[0] == "failed_gate"
    assert recommendation(20, 15, 3, config)[0] == "manual_review"


def test_demo_seed_builds_complete_report(client) -> None:
    seeded = client.post("/demo/seed")
    assert seeded.status_code == 200
    payload = seeded.json()
    assert payload["traces"] == 40
    report = client.get(f"/jobs/{payload['job_id']}/report").json()
    assert report["job"]["status"] == "complete"
    assert report["dataset"]["training_count"] == 32
    assert report["dataset"]["eval_count"] == 8
    assert report["eval"]["eval_count"] == 8

    duplicate = client.post("/demo/seed")
    assert duplicate.status_code == 400


def test_credentials_are_validated_before_storage(client, monkeypatch) -> None:
    def reject_key(provider: str, api_key: str) -> None:
        raise ValueError(f"{provider} rejected the credential")

    monkeypatch.setattr("loopforge.main.validate_provider_credential", reject_key)
    response = client.put(
        "/credentials/together",
        json={"provider": "together", "api_key": "invalid-key"},
    )
    assert response.status_code == 400
    assert client.get("/credentials").json() == []
