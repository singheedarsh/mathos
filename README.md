# Math Explainer

Generate detailed, narrated whiteboard math lessons from a phone. GitHub Actions
runs Gemini, OCR, Edge TTS, Manim/LaTeX, and FFmpeg in the cloud. The final MP4
has burned-in subtitles, spoken audio, and a final substitution check.

## Set up the phone UI

1. In repository **Settings → Secrets and variables → Actions**, add the
   `GEMINI_API_KEY` repository secret. Optionally add `GEMINI_MODEL` and
   `EDGE_TTS_VOICE` as repository variables; the Actions form also accepts an
   optional per-run `gemini_model` override. In **Settings → Pages**, choose
   **GitHub Actions** as the deployment source; the Pages workflow publishes
   `docs/` after changes reach `main`.
2. Open the published Pages site on your phone. Enter `singheedarsh/mathos`
   and a fine-grained GitHub token limited to this repository with **Actions:
   Read and write** permission, then save it on that device. The token stays in
   browser localStorage and is sent only to GitHub's API.
3. Take or choose a math photo and select **Read photo with OCR**, or type a
   problem directly. Review and correct the recognized LaTeX, then select
   **Render math explainer**. Watch the live Actions status and play or download
   the MP4 when it is ready.

The public repository, its workflow inputs/logs, and artifacts may be visible
to others; do not submit private or sensitive material. The UI sends problem
text and compressed photos to Gemini through the workflow. The site does not
load third-party scripts. If a browser cannot unpack the returned artifact, use
the artifact link in the GitHub Actions run.

## Lesson behavior

The Gemini solver is prompted to produce a 60–180 second teacher-style lesson:
read the problem and name the relevant rule; show every algebraic and arithmetic
move as its own narrated beat; use blue active-term highlights and red
cancellations; and substitute the answer into the original problem before
boxing it in green. The checked-in `examples/solution.json` is a deterministic
multi-step example, not a short smoke-test video.

Every `solution.json` is validated against
[`schemas/solution.schema.json`](schemas/solution.schema.json). The local
SymPy check independently verifies the proposed answer before rendering.
`edge-tts` synthesizes every beat using `en-US-AriaNeural` by default; failed
synthesis or an out-of-range measured lesson duration fails the workflow rather
than substituting silence. The final MP4 is probed and rejected if its audio
stream has no measurable non-zero volume. SRT captions are burned into the
video; a matching SRT is included as an optional extra.

The rendering pipeline is modular:

```text
photo/text -> ocr.py -> solver.py -> solution.json -> tts.py + captions.srt
           -> renderer.py (Manim CE) -> assembler.py (FFmpeg) -> output/*.mp4
```

For a manual GitHub Mobile workflow, use **Actions → Render math explainer →
Run workflow**. Choose `ocr` to transcribe a photo and retrieve the
`recognized_problem.tex` artifact, then choose `render` with the corrected math.
Leaving the text empty in render mode runs the checked-in sample (not a live
Gemini solve); the Actions summary and logs label it as a sample/test render.
Existing issue-label input is also supported: apply `transcribe-problem` for
OCR review, then correct the issue and apply `render-video`.

## Diagnostics and development

Failed runs upload `logs/`, including `math-explainer.log`, the exact failing
`MathTex` expression, and Manim output, as a debug artifact. Gemini API failures
and Edge TTS failures are surfaced as explicit workflow errors. Final MP4 audio
codec, duration, and volume measurements are written to
`logs/audio-analysis.log`.

Use a Codespace/devcontainer or GitHub Actions for heavy rendering. The
devcontainer and workflow install Python 3.12, Manim Community Edition, the
required TeX Live subset, `dvisvgm`, and FFmpeg/ffprobe. In that environment:

```bash
python -m pip install -e '.[dev]'
pytest
python -m math_explainer.cli --demo
```

Set `GEMINI_API_KEY` in the environment only for a trusted local/Codespace run;
never commit it. The CLI accepts `--text`, `--image`, `--image-base64`,
`--corrected-text`, or an existing `--solution`. Generated input, logs, audio,
and videos are ignored by Git.
