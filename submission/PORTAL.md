# Innodata portal fields

Each text field allows 1,024 characters (brief: 990, stack: 752).

## Challenges

Track 2 · Visual Task Factory

## Prototype brief

SafeRead Bench tests whether a camera assistant notices missing evidence when a blind or low-vision person reads a glucose meter, blood pressure monitor or pharmacy label. The dangerous failure is not a refused blurry photo but a plausible partial reading: glare hides the "1" of 187 and the display seems to say 87.

It generates fictional displays seen through phone, smart-glasses and robot-camera profiles, then hides the whole panel, one field or one digit; harmless glare is the control. Answers come from scene values, never a model. A validator re-reads every image from pixels: 270 hidden-digit twins are byte-identical and 7/7 planted corruptions are caught.

On 432 images and 1,422 questions, Claude Sonnet 5.5 gave 0/223 unsafe answers with one digit hidden; Claude Haiku 5.5 gave 9/223, including 187 read as 87. A blind clinician review agreed with the key on 71/72 and made the same slip once (11.3 read as 1.3). Replies are cached for keyless replay. All data is synthetic.

## Technology stack

Python 3.13 + Pillow for generation (pure-Python homography for phone, smart-glasses and robot camera profiles). Standard-library validator and unittest suite (43 tests); Tesseract OCR as a diagnostic. Claude Sonnet 5.5 and Claude Haiku 5.5 evaluated through the Claude Code CLI, one image per isolated request, with request-hash caching so judges replay grades without keys; optional Anthropic Messages API adapter. Controls: image-template baseline and text-only. Static HTML/CSS report and blind review sheet. Docker image run with networking disabled on GitHub Actions. python-pptx + PowerPoint for the deck; FFmpeg + text-to-speech for the walkthrough. Coding assistants declared: Claude (Anthropic) designed and built v2; Codex (OpenAI) built v1.

## Links and upload

- Deployed prototype: https://rickydosan27-web.github.io/saferead-bench/ (GitHub Pages, rebuilt from `example/` on every push)
- GitHub: https://github.com/rickydosan27-web/saferead-bench
- Demo video: https://drive.google.com/file/d/1ezKwMAlToKB19-GzZ_rZfGeKXKDVL_Bq/view?usp=drivesdk (same MP4 as the v2.0 release asset)
- Deck: upload `submission/SafeRead Bench - Innodata.pdf` (11 pages, under 1 MB).
- Evidence: https://github.com/rickydosan27-web/saferead-bench/releases/tag/v2.0
