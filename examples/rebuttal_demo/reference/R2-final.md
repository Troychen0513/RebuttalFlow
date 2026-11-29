Thank you, Reviewer 2. These are simulated observations, not paper results. We used the same 256 draws per condition within each of three seeds. No manuscript changes were made.

**R2-Q01. Can the paired-input test be solved by reading the words alone?**

Structured and text-only scores were 74.9% and 52.1% with images; on text pairs they were 68.5% and 68.5%. The latter is not a visual grounding test. [E003, C003]

**R2-Q02. How does a composition gain compare with retrieval under matched tuning?**

Under the matched setting, composition scored 78.8% for structured versus 66.4% for ordinary tuning. Retrieval scored 69.4% versus 66.4%. The frozen-adapter and augmented-tuning controls scored 69.4% and 72.0% on composition. We restrict this comparison to that task. [E004, C004]

**R2-Q03. What makes a swapped description a negative example?**

A swap exchanges two object roles while keeping the words fixed. It is a useful negative only when the exchange actually changes the scene's meaning.

**R2-Q04. Would changing the source of training examples alter your conclusion?**

Switching sources moved structured accuracy from 80.7% to 68.5%, versus 70.4% to 62.1% for matched tuning. This tests a source shift, not deduplication. [E005, C005]

**R2-Q05. Does the comparison survive a change of encoder family?**

Structured versus matched tuning scored 78.0% versus 64.3% on the small encoder, but 71.5% versus 72.8% on the alternate family. We would not claim encoder independence. [E006, C006]

**R2-Q06. Please explain whether a reported mean weights seeds or individual examples.**

We first compute each condition's score within a seed, then average the three seed scores equally. A mean across different tasks is not our endpoint.

**R2-Q07. Can positive and negative pairs switch order inside a difficult subset?**

For structured scoring the mean cosine gap was 0.044 on all pairs and -0.012 on hard pairs. A positive aggregate does not establish separation on the hard subset. [E007, C007]

**R2-Q08. Could you illustrate an order error in words?**

In a toy scene with a disk above a box, a prediction of box above disk finds both objects but reverses the relation. This example is illustrative, not a sampled error.

**R2-Q09. What would have to be held fixed to make the tuning comparison fair?**

A real training comparison must match the split, update count, negative pool and seeds. Here only the synthetic draws are paired; we did not train either model.

**R2-Q10. Can this test tell a missed object from a bad association?**

Not by the binary score alone. We would separately annotate object presence and assignment before attributing failures to either mechanism.

**R2-Q11. Is the tuned system also better than the untuned one at classification?**

Using the same transfer run rather than a new sample, the structured classification score was 71.5% versus 79.9% for the untuned arm. [E004, C004]