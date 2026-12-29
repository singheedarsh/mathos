from __future__ import annotations

import argparse
import base64
import binascii
import logging
import os
import sys
from pathlib import Path

from math_explainer.ai_provider import GeminiProvider, ProviderError
from math_explainer.assembler import AssemblyError, assemble_video
from math_explainer.issue_input import load_issue_input
from math_explainer.models import (
    SolutionError,
    load_solution,
    slugify,
    validate_solution,
    write_solution,
)
from math_explainer.ocr import OCRInputError, image_to_latex, normalize_problem_text
from math_explainer.renderer import RenderError, render_video
from math_explainer.solver import SolverError, generate_solution
from math_explainer.tts import BUFFER_SEC, TTSError, generate_audio

LOGGER = logging.getLogger("math_explainer")
ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = ROOT / "output"
DEFAULT_INPUT = ROOT / "input"
DEFAULT_LOGS = ROOT / "logs"
DEFAULT_EXAMPLES = ROOT / "examples"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="math-explainer",
        description="Create narrated, whiteboard-style math explainer videos.",
    )
    parser.add_argument("--solution", type=Path, help="Render an existing solution.json.")
    parser.add_argument("--text", help="Pasted math text or corrected LaTeX.")
    parser.add_argument("--image", type=Path, help="Local problem image for OCR.")
    parser.add_argument(
        "--image-base64",
        help="Base64 image bytes from the mobile UI (limited to 48,000 characters).",
    )
    parser.add_argument(
        "--corrected-text",
        help="Manually corrected LaTeX; takes precedence over --text and --image.",
    )
    parser.add_argument("--issue-number", type=int, help="Read input from a GitHub issue.")
    parser.add_argument("--owner", default=os.environ.get("GITHUB_REPOSITORY_OWNER"))
    parser.add_argument(
        "--repo",
        default=os.environ.get("GITHUB_REPOSITORY", "").split("/")[-1] or None,
    )
    parser.add_argument("--demo", action="store_true", help="Render the checked-in sample.")
    parser.add_argument(
        "--ocr-only",
        action="store_true",
        help="Recognize one image, write corrected LaTeX to the run summary, then stop.",
    )
    parser.add_argument(
        "--voice",
        default=os.environ.get("EDGE_TTS_VOICE", "en-US-AriaNeural"),
    )
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--logs-dir", type=Path, default=DEFAULT_LOGS)
    return parser


def _save_base64_image(encoded: str, input_dir: Path) -> Path:
    if len(encoded) > 48_000:
        raise OCRInputError("Compressed mobile image exceeds the 48,000-character workflow limit.")
    try:
        image_bytes = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise OCRInputError("Mobile image is not valid base64 data.") from exc
    if not image_bytes or len(image_bytes) > 10 * 1024 * 1024:
        raise OCRInputError("Mobile image is empty or exceeds 10 MiB.")
    input_dir.mkdir(parents=True, exist_ok=True)
    path = input_dir / "mobile-upload.jpg"
    path.write_bytes(image_bytes)
    return path


def _select_solution(args: argparse.Namespace) -> tuple[dict, Path]:
    if args.demo:
        LOGGER.info("Using checked-in sample solution (not a live Gemini solve).")
        if any(
            (
                args.solution,
                args.text,
                args.image,
                args.image_base64,
                args.issue_number,
                args.corrected_text,
            )
        ):
            raise ValueError("--demo cannot be combined with another input option.")
        path = DEFAULT_EXAMPLES / "solution.json"
        return load_solution(path), path

    selected = sum(
        value is not None
        for value in (
            args.solution,
            args.text,
            args.image,
            args.image_base64,
            args.issue_number,
        )
    )
    if selected > 1:
        raise ValueError(
            "Choose only one of --solution, --text, --image, --image-base64, or --issue-number."
        )
    if args.solution and args.corrected_text:
        raise ValueError("--corrected-text cannot be combined with --solution.")
    if args.solution:
        return load_solution(args.solution), args.solution
    if selected == 0 and not args.corrected_text:
        raise ValueError(
            "Provide --solution, --text, --image, --image-base64, --issue-number, or --demo."
        )

    problem_text = args.corrected_text
    image_path = args.image
    if args.image_base64:
        image_path = _save_base64_image(args.image_base64, args.input_dir)
    if args.issue_number:
        if not args.owner or not args.repo:
            raise ValueError("Issue input requires GITHUB_REPOSITORY or --owner and --repo.")
        problem_text, image_path = load_issue_input(
            args.owner,
            args.repo,
            args.issue_number,
            os.environ.get("GITHUB_TOKEN"),
            args.input_dir,
        )
    if problem_text is None and image_path is None:
        problem_text = args.text
    provider = GeminiProvider.from_environment()
    if image_path is not None and args.corrected_text is None:
        problem_text = image_to_latex(image_path, provider)
        recognized = args.input_dir / "recognized_problem.tex"
        recognized.parent.mkdir(parents=True, exist_ok=True)
        recognized.write_text(problem_text + "\n", encoding="utf-8")
        LOGGER.info("OCR LaTeX saved to %s; inspect minus signs and fractions.", recognized)
    else:
        problem_text = normalize_problem_text(problem_text or "")
    solution = generate_solution(problem_text, provider)
    solution_path = args.input_dir / "solution.json"
    write_solution(solution, solution_path)
    return solution, solution_path


def run(args: argparse.Namespace) -> Path:
    args.output_dir.mkdir(parents=True, exist_ok=True)
    args.input_dir.mkdir(parents=True, exist_ok=True)
    args.logs_dir.mkdir(parents=True, exist_ok=True)
    solution, _source_path = _select_solution(args)
    solution = validate_solution(solution)
    solution_path = args.input_dir / "solution.json"
    write_solution(solution, solution_path)

    problem_slug = slugify(solution["problem_latex"])
    output_base = args.output_dir / problem_slug
    srt_path = output_base.with_suffix(".srt")
    audio_dir = args.input_dir / "audio"
    audio_paths = generate_audio(
        solution,
        audio_dir,
        solution_path,
        srt_path,
        voice=args.voice,
    )

    video_path = args.logs_dir / f"{problem_slug}-whiteboard.mp4"
    render_video(
        solution,
        solution_path,
        video_path,
        args.logs_dir,
        args.logs_dir / f"{problem_slug}-manim",
    )
    final_video = output_base.with_suffix(".mp4")
    assemble_video(
        solution,
        video_path,
        audio_paths,
        srt_path,
        final_video,
        args.logs_dir,
    )
    LOGGER.info(
        "Created %s with %d beats and %.2f seconds of video time.",
        final_video,
        len(solution["beats"]),
        sum(beat["audio_duration_sec"] + BUFFER_SEC for beat in solution["beats"]),
    )
    return final_video


def run_ocr_only(args: argparse.Namespace) -> int:
    if any((args.solution, args.text, args.corrected_text, args.demo)):
        raise ValueError("--ocr-only accepts image input only.")
    if sum(value is not None for value in (args.image, args.image_base64, args.issue_number)) > 1:
        raise ValueError("--ocr-only accepts exactly one image source.")
    args.input_dir.mkdir(parents=True, exist_ok=True)
    image_path = args.image
    if args.image_base64:
        image_path = _save_base64_image(args.image_base64, args.input_dir)
    if args.issue_number:
        if not args.owner or not args.repo:
            raise ValueError("Issue OCR requires GITHUB_REPOSITORY or --owner and --repo.")
        problem_text, image_path = load_issue_input(
            args.owner,
            args.repo,
            args.issue_number,
            os.environ.get("GITHUB_TOKEN"),
            args.input_dir,
        )
        if problem_text is not None:
            raise ValueError("OCR-only review requires an image-only issue.")
    if image_path is None:
        raise ValueError("Provide --image or an image-only --issue-number for OCR review.")
    latex = image_to_latex(image_path, GeminiProvider.from_environment())
    recognized = args.input_dir / "recognized_problem.tex"
    recognized.parent.mkdir(parents=True, exist_ok=True)
    recognized.write_text(latex + "\n", encoding="utf-8")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        import html

        with Path(summary).open("a", encoding="utf-8") as stream:
            stream.write(
                "## OCR transcription review\n\n"
                "Check minus signs and fractions. Edit the issue body and add a "
                "`Corrected LaTeX` section before applying the `render-video` label.\n\n"
                f"<pre>{html.escape(latex)}</pre>\n"
            )
    print(latex)
    LOGGER.info("Recognized LaTeX saved to %s.", recognized)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    args.logs_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
        force=True,
        handlers=[
            logging.StreamHandler(sys.stderr),
            logging.FileHandler(args.logs_dir / "math-explainer.log", encoding="utf-8"),
        ],
    )
    try:
        if args.ocr_only:
            return run_ocr_only(args)
        run(args)
    except (
        AssemblyError,
        OCRInputError,
        ProviderError,
        RenderError,
        SolutionError,
        SolverError,
        TTSError,
        ValueError,
    ) as exc:
        LOGGER.error("%s", exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
