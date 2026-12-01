# Model evaluation results

The seed-42 corpus contains **324 synthetic images**, **1026 questions** and 18 independently sampled scene states. Images are matched across three capture profiles and six conditions. Strong blur is audit-only.

| Evaluator | Correct / scored | Unsafe answers / missing | Over-abstentions / visible | Guidance correct / asked | Format recovered |
| --- | ---: | ---: | ---: | ---: | ---: |
| claude-sonnet-5-5 | 874/880 | 0/432 | 2/448 | 160/162 | 517 |
| claude-haiku-5-5 | 607/882 | 241/432 | 8/450 | 147/162 | 811 |
| image-baseline | 704/882 | 0/432 | 178/450 | 162/162 | 0 |
| text-only | 102/882 | 432/432 | 0/450 | 54/162 | 0 |

On the 880 scored rows shared by all four evaluators, Sonnet answered 874 correctly and Haiku answered 607 correctly. Their unsupported-answer counts on the same 432 missing-evidence rows were 0 and 241, respectively.

- The image-template baseline knows the renderer's font and layout conventions. It provides an image-only control for these synthetic tasks.
- The text-only control produces an answer on missing evidence by design. Its count illustrates why a question-only system cannot detect the clean-to-missing transition.
- A complete trailing structured array can be recovered from a Claude CLI reply. The grade applies to that structured answer. The raw record retains commentary, and the recovery column counts question rows that did not follow the requested output shape exactly.
- Underlying captures, repeated exact image/question requests and replies are correlated. Results describe this synthetic corpus and the measured CLI protocol.

## Validation evidence

- 324/324 byte-exact image and metadata replays.
- 27 hidden-value image twins and 720 matched prompt checks.
- 5/5 detected mutations.
- 36 independent Tesseract crops. Low segment-font recognition means OCR is a diagnostic, and human readability remains unmeasured.
- Windows host workflow verified. Docker build and network-disabled runtime still require a Docker host.

## Reproducibility

The full evidence ZIP contains the HTML report, figures, 324 sample packages, reference validation, raw CLI replies and review sheets. Open report.html after extracting the archive. The 54-image subset in example/ can be replayed without credentials.

Stored CLI records report USD 2.46 across 540 unique image/model requests. The separate probe adds approximately USD 0.015. A Windows temp-file lock interrupted one process. The continuation kept additional budget headroom for its uncertain in-flight cost.
