# Submission tools

- `make_deck.py <evaluation.json> <validation.json>`: fills the organizer template into `submission/SafeRead Bench - Innodata.pptx`.
- `export_deck.ps1`: exports that deck to PDF through PowerPoint (Windows).
- `make_video.py prep <evaluation.json> <validation.json>` then `assemble <ffmpeg>`: builds walkthrough frames, then the MP4 from `out/walkthrough/voice-NN.wav` clips.
- `narrate.ps1`: Windows SAPI fallback narration for `out/walkthrough/narration.json`.
- `package_evidence.py [run_dir]`: packages a full run (tasks, cache, evaluation, report) into the evidence ZIP and refreshes the result summary.
- `score_review.py <review-key.csv> <labels.csv>`: scores a filled blind-review sheet against the key.
