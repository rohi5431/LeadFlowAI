"""CLI entrypoint to run single-prompt Phase 5 evaluation."""

import argparse
import json

from evaluation.metrics import compute_all_metrics_and_artifacts
from evaluation.runner import run_prompt_evaluation


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run LeadFlow AI end-to-end evaluation for a qualification prompt version."
    )
    parser.add_argument(
        "--mode",
        choices=("mock", "live"),
        default="mock",
        help="Execution mode: 'mock' (simulated offline) or 'live' (Gemini API).",
    )
    parser.add_argument(
        "--prompt-version",
        default="v1",
        help="Prompt version directory under prompts/qualification/ (e.g. v1, v2).",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume a prior run by skipping previously successful non-duplicate cases.",
    )
    args = parser.parse_args()

    output = run_prompt_evaluation(
        mode=args.mode,
        prompt_version=args.prompt_version,
        resume=args.resume,
    )
    metrics = compute_all_metrics_and_artifacts(
        output, prompt_version=args.prompt_version
    )
    print(
        json.dumps(
            {
                "run_id": output.manifest["run_id"],
                "evaluation_mode": output.manifest["evaluation_mode"],
                "prompt_version": args.prompt_version,
                "total_cases": output.manifest["total_cases"],
                "successful_cases": output.manifest["successful_cases"],
                "failed_cases": output.manifest["failed_cases"],
                "overall_accuracy": metrics["classification"]["overall_accuracy"],
                "hot_recall": metrics["classification"]["hot_recall"],
                "routing_correctness": metrics["routing"]["routing_correctness"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
