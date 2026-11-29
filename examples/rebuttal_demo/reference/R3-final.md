Thank you, Reviewer 3. These are simulated observations, not paper results. We used the same 256 draws per condition within each of three seeds. No manuscript changes were made.

**R3-Q01. Does the pairing step grow with the number of objects?**

Enumerating every ordered pair of distinct objects takes n(n-1) comparisons. Our toy scores do not measure how an implementation scales with n.

**R3-Q02. Could frequent combinations conceal a failure on unseen combinations?**

Structured accuracy fell from 83.9% for common pairs to 67.4% for rare pairs. Frequency slices are more informative than a pooled mean. On unseen pairs, structured and matched tuning scored 53.4% and 57.0%, respectively. The common-pair result is not evidence of unseen-pair generalization. [E008, C008]

**R3-Q03. How would you avoid treating a synonym as a contradictory caption?**

We would screen replacements for equivalence and exclude ambiguous cases before scoring. This is a proposed safeguard, not a result from annotated captions.

**R3-Q04. Which negative-generation rule is least brittle with noisy captions?**

Swaps scored 79.9% clean versus 72.8% for semantic replacements; under caption noise the scores were 58.1% and 62.6%. The clean-data ranking did not persist. [E009, C009]

**R3-Q05. What do the extra operations cost per training update?**

The cost model gives 58.5 versus 48.0 ms per training step. These are formula outputs, not measured hardware timings or throughput. [E010, C010]

**R3-Q06. Please narrow the claims for relations that the caption only implies.**

We would restrict the claim to explicitly named relations. An implied relation may have several valid readings.

**R3-Q07. How should the account change when one of the objects is occluded?**

We would mark an occluded endpoint as uncertain rather than score an invisible relation as a confirmed error.

**R3-Q08. Do broad relation labels cover fine distinctions such as touching versus nearly touching?**

No. Broad labels do not resolve contact at that granularity; we would state that limit rather than suggest the distinction was tested.