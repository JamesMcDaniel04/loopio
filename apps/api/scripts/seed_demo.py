"""Seed an empty workspace with a complete mock candidate report."""

from loopforge.database import SessionLocal
from loopforge.services import seed_demo_workspace

if __name__ == "__main__":
    with SessionLocal() as session:
        result = seed_demo_workspace(session)
        print(
            f"Seeded {result['traces']} traces, dataset v{result['dataset_version']}, "
            f"candidate job {result['job_id']}, and eval {result['eval_id']}."
        )
