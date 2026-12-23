import json
from pathlib import Path

from fastapi import APIRouter, HTTPException

router = APIRouter(tags=["evaluation"])

EVALUATION_RESULTS_PATH = (
    Path(__file__).resolve().parents[3]
    / "evaluation"
    / "scenario_evaluation_results.json"
)


@router.get("/evaluation/summary")
def evaluation_summary():
    """Return the saved offline evaluation results for the Analytics page."""
    if not EVALUATION_RESULTS_PATH.exists():
        return {
            "available": False,
            "source": "evaluation/scenario_evaluation_results.json",
            "note": (
                "No saved evaluation results were found. Run "
                "evaluation/evaluate_scenarios.py to generate them."
            ),
        }

    try:
        data = json.loads(EVALUATION_RESULTS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not read saved evaluation results: {error}",
        )

    return {
        "available": True,
        "source": "evaluation/scenario_evaluation_results.json",
        **data,
    }
