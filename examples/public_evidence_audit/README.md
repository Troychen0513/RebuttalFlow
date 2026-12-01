# Public case: Noise2Same

This case audits a deliberately mixed **illustrative draft**, not a historical
author reply. The short excerpts are from [public NeurIPS 2020 Reviews 1 and 3](https://proceedings.neurips.cc/paper_files/paper/2020/file/ea6b2efbdd4255a9f1b3bbc6399b58f4-Review.html).
The numbers are the two named methods' PSNR entries from [published Table 3 (PDF page 8)](https://proceedings.neurips.cc/paper_files/paper/2020/file/ea6b2efbdd4255a9f1b3bbc6399b58f4-Paper.pdf#page=8),
within the same self-supervised category. `Planaria-1` through `Planaria-3`
refer to the three slash-separated entries in their published order. The exercise
does not rerun the experiments, evaluate baseline fairness, or resolve the reviews.

For the v0.3 preflight, use a fresh directory and the local excerpts:

```sh
work=$(mktemp -d)
rebuttal --project-dir "$work" init "$PWD/examples/public_evidence_audit/reviews.md"
rebuttal --project-dir "$work" check --json
```

The first check reports `missing_draft`. Use `save_draft` to add a reply,
then check again. The historical [evidence report](report.md) and inputs below
remain available: a green formatting/coverage check does not establish claim support.

| Claim | Expected verdict | Why |
| --- | --- | --- |
| C1: Higher ImageNet PSNR | `supported` | 22.26 vs. 8.62 dB under the reported comparison. |
| C2: Higher PSNR under every imported Table 3 condition | `contradicted` | BSD68 reverses the order: 27.95 vs. 28.20 dB. |
| C3: Higher PSNR on SIDD | `insufficient` | SIDD is requested in Review 3 but is absent from the imported table. |

A narrower reply would report the ImageNet gain and the BSD68 reversal together,
and say that the imported results do not answer the SIDD question. The audit
does not infer whether the authors performed other experiments.
