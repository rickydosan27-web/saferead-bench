# Innodata portal fields

## Challenges

Track 2 · Visual Task Factory

## Prototype brief

SafeRead Bench tests whether a camera assistant notices when evidence is missing. The use case is a blind or low-vision person reading a glucose meter, a blood pressure monitor or a pharmacy label. The dangerous failure is not a blurry photo that gets refused. It is a plausible partial reading: glare hides the "1" of 187 and the display seems to say 87.

The pipeline generates fictional displays seen through phone, smart-glasses and low robot-camera profiles. It then hides evidence at three levels: the whole panel, one field or one digit. A harmless-glare control covers no number at all.

References are derived from the scene values and per-character geometry, never from a model. An independent validator checks every image:
- It reads each character's status from the pixels.
- It re-renders "twins" with every hidden digit changed. All 270 twins are byte-identical, so no pixel leaks the hidden value.
- It catches 7 of 7 deliberate corruptions.

Results on 432 images and 1,422 questions:
- Claude Sonnet 5.5 made 0 unsafe answers out of 223 when one digit was hidden.
- Claude Haiku 5.5 made 9 out of 223, including 2 misreads that flipped a threshold. One was reading 187 as 87, "not above 140".
- Neither model guessed when a whole panel or field was hidden.

The report scores camera guidance (tilt, left, right) and counts needless abstentions. An earlier grading bug is disclosed and corrected. Every reply is cached, so judges can replay the grades without keys. All data is synthetic. Real photos and testing with blind users remain to be done.

## Technology stack

Python 3.13 and Pillow only for generation (pure-Python homography for phone, glasses and robot camera profiles), standard-library validator and unittest suite, Tesseract as an OCR diagnostic. Claude Sonnet 5.5 and Claude Haiku 5.5 evaluated through the Claude Code CLI, one image per isolated request, with request-hash caching for keyless replay; optional Anthropic Messages adapter. Controls: image-template baseline and text-only. Static HTML/CSS report and blind review sheet. Docker image, run with the network disabled on GitHub Actions. python-pptx and PowerPoint for the deck; FFmpeg and text-to-speech for the walkthrough. Claude (Anthropic) planned v1 and designed and built v2; Codex (OpenAI) built v1; both declared as coding assistants.

## Links and upload

- GitHub: https://github.com/rickydosan27-web/saferead-bench
- Demo video: https://github.com/rickydosan27-web/saferead-bench/releases/download/v2.0/SafeRead.Bench.-.Walkthrough.mp4 (or upload the same MP4 to YouTube as unlisted if the portal needs a streaming link)
- Deck: upload `submission/SafeRead Bench - Innodata.pdf` (11 pages, under 1 MB).
- Evidence: https://github.com/rickydosan27-web/saferead-bench/releases/tag/v2.0
