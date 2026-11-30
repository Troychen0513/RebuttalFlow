# Reply evidence audit

Checks only annotated claims against imported numbers. Human review is still required for claim wording, review coverage, source validity and comparability. This report does not validate experiments or authorize submission.

Status: review required

| Claim | Review | Verdict | Checks |
| --- | --- | --- | --- |
| C1: Against Noise2Self-Donut on ImageNet, Noise2Same reports a higher PSNR. | R1 | supported | 1 supported |
| C2: Noise2Same outperforms Noise2Self-Donut on every condition reported in Table 3. | R1 | contradicted | 1 contradicted, 5 supported |
| C3: Noise2Same also outperforms Noise2Self-Donut on SIDD. | R3 | insufficient | 1 insufficient |

## Numerical checks

| Claim | Result | Condition | Comparison | Observed | Verdict |
| --- | --- | --- | --- | --- | --- |
| C1 | table-3 | ImageNet | Noise2Same &gt; Noise2Self-Donut | 22.26 dB vs 8.62 dB | supported |
| C2 | table-3 | BSD68 | Noise2Same &gt; Noise2Self-Donut | 27.95 dB vs 28.20 dB | contradicted |
| C2 | table-3 | HanZi | Noise2Same &gt; Noise2Self-Donut | 14.38 dB vs 13.29 dB | supported |
| C2 | table-3 | ImageNet | Noise2Same &gt; Noise2Self-Donut | 22.26 dB vs 8.62 dB | supported |
| C2 | table-3 | Planaria-1 | Noise2Same &gt; Noise2Self-Donut | 29.48 dB vs 27.63 dB | supported |
| C2 | table-3 | Planaria-2 | Noise2Same &gt; Noise2Self-Donut | 26.93 dB vs 24.72 dB | supported |
| C2 | table-3 | Planaria-3 | Noise2Same &gt; Noise2Self-Donut | 22.41 dB vs 21.73 dB | supported |
| C3 | table-3 | SIDD | Noise2Same &gt; Noise2Self-Donut | missing vs missing | insufficient: Condition not in the imported result. |

## Result sources

| Result | Metric | Scope | Source |
| --- | --- | --- | --- |
| table-3 | PSNR (dB) | Published self-supervised category without extra noise-model information; only the two named methods are transcribed. | Table 3, https://proceedings.neurips.cc/paper_files/paper/2020/file/ea6b2efbdd4255a9f1b3bbc6399b58f4-Paper.pdf#page=8 |

## Review excerpt links

| Review | Original excerpt | Source | Linked claims |
| --- | --- | --- | --- |
| R1 | correctness of the experimental comparison | Review 1 (Weaknesses), https://proceedings.neurips.cc/paper_files/paper/2020/file/ea6b2efbdd4255a9f1b3bbc6399b58f4-Review.html | C1, C2 |
| R3 | real noisy dataset e.g. SIDD, NAM, DND. | Review 3 (Weaknesses), https://proceedings.neurips.cc/paper_files/paper/2020/file/ea6b2efbdd4255a9f1b3bbc6399b58f4-Review.html | C3 |

## Input SHA-256

- reviews: `65dca6b7ebe5d6b6e787dc67be6925a83941f11d7b29410e03a048656fd7ed5e`
- results: `95bbdb55072a78ccf8d0595c2053abd9fac7632a0627d7ad9900616f1ac8af5c`
- draft: `237301e36d4d3e5e2da6bfc4856a488ad99b62d9209be5aa111897ed513d1cb3`
