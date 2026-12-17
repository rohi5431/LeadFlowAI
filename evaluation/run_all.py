"""CLI entrypoint running V1, V2, and full comparison report generation."""

import argparse
import json

from evaluation.compare_results import compare_prompt_runs
from evaluation.metrics import compute_all_metrics_and_artifacts
from evaluation.runner import run_prompt_evaluation


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run end-to-end V1 and V2 evaluation and generate comparison reports."
    )
    parser.add_argument(
        "--mode",
        choices=("mock", "live"),
        default="mock",
        help="Execution mode: 'mock' (simulated) or 'live' (Gemini API).",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume failed cases from prior results.",
    )
    args = parser.parse_args()

    v1_out = run_prompt_evaluation(
        mode=args.mode, prompt_version="v1", resume=args.resume
    )
    compute_all_metrics_and_artifacts(v1_out, prompt_version="v1")

    v2_out = run_prompt_evaluation(
        mode=args.mode, prompt_version="v2", resume=args.resume
    )
    compute_all_metrics_and_artifacts(v2_out, prompt_version="v2")

    summary = compare_prompt_runs()
    print(
        json.dumps(
            {
                "evaluation_mode": summary["evaluation_mode"],
                "v1_run_id": summary["v1_run_id"],
                "v2_run_id": summary["v2_run_id"],
                "recommended_prompt": summary["recommended_prompt"],
                "metrics_table": summary["metrics_table"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
