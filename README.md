# SafeRead Bench

An Innodata Track 2 visual task factory for photo-based assistance with glucose meters, blood pressure displays, and fictional pharmacy labels. Each scene is rendered under phone, glasses and robot camera profiles. The evaluator scores transcription, visual reasoning, abstention and recapture guidance against generated references.

## Open the evidence

- [Sample report](example/report.html) with 54 matched images, live Claude replies and two local controls.
- [Validation](example/validation.json) and [raw grading rows](example/evaluation.json).
- [Full evaluation findings](docs/RESULTS.md) and [full evidence ZIP](submission/SafeRead%20Bench%20-%20Full%20evidence.zip).
- [Blind holdout review](example/review.html) with a blank CSV and a separate key.
- [Technical explanation](docs/TECHNICAL.md) and [submission package](submission/).

## Run locally

Python 3.13 is the reference runtime. Install the single required dependency and run from the repo root.

    python -m pip install -r requirements.txt
    python -m unittest discover -s tests -v
    python -m saferead generate --seed 42 --n 72 --out out/tasks
    python -m saferead validate out/tasks --ocr --out out/validation.json
    python -m saferead evaluate out/tasks --models image-baseline text-only --out out/evaluation.json
    python -m saferead report out/tasks --validation out/validation.json --evaluation out/evaluation.json --out out/report.html

Use a fresh output directory for each generation. 72 images cover one full factorial block (3 families × 3 cameras × 8 conditions). Use 432 images for six complete blocks. Open the report in a browser. OCR is optional outside Docker. It uses system Tesseract or an installed tesserocr with TESSDATA_PREFIX set to the English model directory.

### Run with Docker

The build downloads packages. The judge command then runs with networking disabled and generates fresh evidence within the image.

    docker build -t saferead-bench .
    docker run --network=none --name saferead-judge saferead-bench
    docker cp saferead-judge:/results ./judge-results
    docker rm saferead-judge

### Replay the actual model responses without credentials

    python -m saferead evaluate example/tasks --models image-baseline text-only claude-sonnet-5-5 claude-haiku-5-5 --cli-cache example/claude-cache --out out/replayed.json

The committed replies are from the official Claude CLI. Each isolated CLI request received one synthetic image and its questions. Replaying supplies no network calls. A separate single-question Anthropic Messages adapter accepts an environment API key only when you explicitly opt into requests.

    python -m saferead evaluate out/tasks --models claude-sonnet-5-5 claude-haiku-5-5 --live --max-calls 342 --budget-usd 3 --out out/live.json

The request cap and conservative dollar reserve are checked before sending any live API request. The live CLI collector is available through python -m saferead.collect_cli --help for entrants who have an authenticated Claude CLI.

## Submission boundary

All devices, drug names and values are fabricated. Comparisons in questions are arithmetic. Human agreement and performance on real camera captures are open measurements. The benchmark is for evaluating assistive reading behavior. It gives no diagnosis or treatment recommendations.
