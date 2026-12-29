# Math Explainer

Render narrated, whiteboard-style math explainers from GitHub Mobile. Heavy
rendering (Manim, TeX, TTS, and FFmpeg) runs in GitHub Actions or the included
Codespace/devcontainer; no local math-video toolchain is required on a phone.

> **Public repository warning:** issue bodies, uploaded issue images, workflow
> logs, and Actions artifacts may be visible to anyone. Do not submit private
> homework, personal data, or other sensitive material. API keys belong only
> in GitHub Actions Secrets.

## Use it from a phone

1. Put this repository on GitHub and enable Actions. Create the issue labels
   `transcribe-problem` and `render-video` once in the repository's Issues →
   Labels page. Add `MATH_EXPLAINER_API_URL`
   as a repository Actions Variable and `MATH_EXPLAINER_API_KEY` as an Actions
   Secret for text solving, OCR, and narrated renders. Optionally add
   `MATH_EXPLAINER_MODEL` as a Variable.
2. In GitHub Mobile, open **Actions → Render math explainer → Run workflow**.
   Paste a math problem in `problem_text`, or leave it blank to render the
   checked-in 10-second sample (silent audio). Download the MP4 and SRT from
   that run's artifacts.
3. For an image, open a GitHub Issue and attach one image. Add the
   `transcribe-problem` label first. Open that workflow run and inspect the
   **OCR transcription review** section and the `recognized_problem.tex`
   artifact for sign/fraction accuracy.
4. Edit the same issue and add a section such as:

   ```text
   ## Corrected LaTeX
   2x + 3 = 11
   ```

   Correct the OCR text there (or replace it with manually pasted math), then
   add the `render-video` label. The corrected issue text takes precedence over
   the original image, so no rerun of OCR is needed. The workflow solves,
   verifies, narrates, renders, and uploads the final MP4/SRT.

Issue label creation may require repository triage/write permission. Issue
renders are intentionally label-triggered rather than triggered by every issue
edit. If an issue already has `render-video`, remove the label and add it again
to request a new render.

## Provider contract

The app uses one replaceable HTTP JSON adapter; it is not tied to a vendor SDK.
Configure `MATH_EXPLAINER_API_URL` as an HTTPS endpoint accepting:

```json
{
  "task": "solve",
  "model": "optional-model-name",
  "input": {
    "problem_latex": "2x + 3 = 11",
    "requirements": ["..."]
  }
}
```

For `image_to_latex`, the input contains `mime_type`, base64 image bytes, and
transcription instructions. Return an object directly or inside `result`.
Transcription responses contain `latex`. Solver responses use the fields in
[`schemas/solution.schema.json`](schemas/solution.schema.json), with
`audio_duration_sec: null` before TTS. The CLI independently verifies final
substitution with SymPy; unverified or malformed solutions stop before rendering.

The solver prompt requests concise educational steps and derivations, not
private internal reasoning. Image inputs are limited to 10 MiB and PNG/JPEG/GIF/
WebP. Issue-image redirects are validated against GitHub attachment hosts, and
the GitHub token is not sent to attachment hosts.

## Pipeline and contract

```text
issue/text/image -> ocr.py -> solver.py -> solution.json
    -> tts.py (audio durations + SRT)
    -> renderer.py / Manim Community Edition
    -> assembler.py / FFmpeg
    -> output/<problem-slug>.mp4 + .srt
```

`solution.json` is checked against the strict schema at each stage. The
`examples/solution.json` file has one deterministic beat with a 9.6-second
timed segment; the renderer overlaps its animations with the narration window
and holds the answer for the required 0.4-second buffer, producing a 10-second
sample. Rendered input is restricted to a safe set of LaTeX math commands.

The renderer uses a white background, near-black ink, blue active terms, a
green verified-answer box, and red cancellation styling. It reserves a title
band and lower subtitle margin, arranges equations vertically with 0.35 spacing,
scales to the available canvas, and clears after four displayed lines.
Subtitles are embedded as MP4 soft captions and also emitted as a standalone
SRT file.

`edge-tts` audio is measured with `ffprobe`, with Mutagen as a duration-measure
fallback. If TTS networking fails, each affected beat is explicitly logged and
uses deterministic silent timing instead. The MP4 has the same 0.4-second
per-beat padding as the Manim timeline.

## Failure diagnostics

If `MathTex` fails, `logs/mathtex-errors.log` records the beat ID, exact escaped
LaTeX expression, and exception. Manim stdout/stderr are preserved in
`logs/render.log`, and the workflow fails rather than producing a success-shaped
fallback. A failure-only artifact includes logs and the secret-free solution
JSON/OCR transcription when available. API keys and GitHub tokens are removed
from the Manim subprocess environment.

Successful runs upload only `output/*.mp4` and `output/*.srt`, with seven-day
retention. The Actions run summary links the downloadable artifact. The
workflow uses read-only repository/issue permissions, bounded runner time, and
never runs on pull-request events.

## Development

Open the repository in a Codespace or devcontainer to get Python 3.12, Manim CE,
a TeX Live subset, `dvisvgm`, and FFmpeg/ffprobe. Alternatively install the same
system packages listed in `.github/workflows/render_video.yml` before:

```bash
python -m pip install -e '.[dev]'
pytest
python -m math_explainer.cli --demo --no-tts
```

Text and image inputs need the configured provider variables:

```bash
export MATH_EXPLAINER_API_URL='https://your-provider.example/api'
export MATH_EXPLAINER_API_KEY='...'
python -m math_explainer.cli --text 'Solve 2x + 3 = 11'
python -m math_explainer.cli --image input/problem.png
```

The CLI also accepts `--corrected-text` to bypass OCR and use hand-corrected
LaTeX directly. Generated files are ignored by Git; do not commit issue images
or generated videos.
