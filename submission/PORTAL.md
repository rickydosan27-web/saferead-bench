# Innodata portal fields

## Challenges

Track 2 · Visual Task Factory

## Prototype brief

SafeRead Bench evaluates camera assistants that read home health displays for blind and low-vision users. It generates synthetic glucose meters, blood pressure monitors and pharmacy labels, then varies the same scene across phone, glasses and robot camera profiles. Deterministic code generates questions and reference answers from visible field geometry and device state. On matched crops and glare cases, the expected reply changes from a reading to an abstention and a specific camera adjustment. The report compares Claude Sonnet 5.5, Claude Haiku 5.5, an image template baseline and a text-only control. It shows exact-answer accuracy, unsafe guesses, excessive abstention and example failures. The offline judge path regenerates tasks and tests reference integrity without API keys. All images and drug names are fictional. Human agreement and performance on real captures remain to be measured.

## Technology stack

Python 3.13, Pillow, unittest, Tesseract, HTML and CSS, Docker, Anthropic Claude Sonnet 5.5 and Haiku 5.5 via the official Claude CLI, and an optional Anthropic Messages adapter. The local baselines use image templates and field heuristics or question text only. Claude assisted planning and Codex assisted implementation. Microsoft PowerPoint, python-pptx, Windows SAPI and FFmpeg produced submission materials.

## Links and upload

- Public GitHub link goes here after the entrant authorizes publication. The proposed repository name is saferead-bench.
- Demo video link goes here after the entrant uploads the supplied Walkthrough MP4 and enables viewer access.
- Upload the supplied Innodata PDF as the solution deck. The editable PPTX uses the organizer template.
