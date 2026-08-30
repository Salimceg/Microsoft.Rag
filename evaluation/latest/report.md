# Week 5 — System Testing & Evaluation Report

Generated (UTC): `2026-08-29T18:16:29.880405+00:00`
Mode: `full-rag`
Configuration: `top_k=3`, `min_similarity=0.50`, embedding=`qwen3-embedding-0.6b`, chat=`qwen2.5-0.5b`

## Summary

| Metric | Result |
|---|---:|
| Passed cases | 17 / 17 |
| Overall pass rate | 100.0% |
| Answerable source hit rate | 100.0% |
| Unanswerable fallback rate | 100.0% |
| Average retrieval | 70.96 ms |
| P95 retrieval | 225.95 ms |
| Average generation | 1068.95 ms |
| P95 generation | 2028.03 ms |
| Responses over 3 seconds | 0 |

## Test Matrix

| ID | Category | Pass | Top score | Top source | Retrieval | Generation |
|---|---|:---:|---:|---|---:|---:|
| A01 | answerable | PASS | 0.7003 | 01-gas-leak-detection.md | 226.0 ms | 2028.0 ms |
| A02 | answerable | PASS | 0.7507 | 06-pressure-testing.md | 77.3 ms | 902.1 ms |
| A03 | answerable | PASS | 0.6158 | 08-confined-space-entry.md | 67.3 ms | 844.0 ms |
| A04 | answerable | PASS | 0.6247 | 09-fault-codes-gas-detectors.md | 82.2 ms | 700.3 ms |
| A05 | answerable | PASS | 0.6396 | 10-pipeline-integrity.md | 65.3 ms | 1425.2 ms |
| A06 | answerable | PASS | 0.7169 | 13-gasket-replacement.md | 84.8 ms | 1199.7 ms |
| A07 | answerable | PASS | 0.7344 | 16-hot-work-permit.md | 68.8 ms | 989.9 ms |
| A08 | answerable | PASS | 0.6443 | 17-corrosion-inspection.md | 65.2 ms | 571.0 ms |
| A09 | answerable | PASS | 0.7250 | 19-purging-procedures.md | 67.5 ms | 835.7 ms |
| A10 | answerable | PASS | 0.7446 | 18-relief-valve-testing.md | 65.1 ms | 1009.2 ms |
| U01 | unanswerable | PASS | 0.3823 | 15-meter-installation.md | 73.6 ms | 0.0 ms |
| U02 | unanswerable | PASS | 0.2758 | 15-meter-installation.md | 67.0 ms | 0.0 ms |
| U03 | unanswerable | PASS | 0.2133 | 05-ppe-requirements.md | 67.0 ms | 0.0 ms |
| U04 | unanswerable | PASS | 0.3529 | 11-compressor-maintenance.md | 64.5 ms | 0.0 ms |
| E01 | edge_empty | PASS | — | — | 0.0 ms | 0.0 ms |
| E02 | edge_empty | PASS | — | — | 0.0 ms | 0.0 ms |
| E03 | edge_general | PASS | 0.6319 | 05-ppe-requirements.md | 64.9 ms | 1253.3 ms |

## Captured Outputs

### A01 — PASS

- Category: `answerable`
- Query: `What action is required when a gas leak reading exceeds 20% LEL?`
- Retrieved: `01-gas-leak-detection.md, 03-emergency-shutdown.md, 01-gas-leak-detection.md`
- Error: `none`

**Answer**

To detect a gas leak reading greater than 20% LEL, you must first ensure that all ignition sources are eliminated before starting the detection process. Additionally, you must maintain a safe distance of at least 3 meters from the source of the leak. Once this is done, you should also avoid approaching any other individuals who may be present in the vicinity. If the LEL reading exceeds 20%, you should immediately evacuate the area and contact emergency control.

### A02 — PASS

- Category: `answerable`
- Query: `Which test medium must be used for a pneumatic strength pressure test?`
- Retrieved: `06-pressure-testing.md, 06-pressure-testing.md, 06-pressure-testing.md`
- Error: `none`

**Answer**

Air or nitrogen

### A03 — PASS

- Category: `answerable`
- Query: `What oxygen range is acceptable before entering a confined space?`
- Retrieved: `08-confined-space-entry.md, 08-confined-space-entry.md, 08-confined-space-entry.md`
- Error: `none`

**Answer**

The oxygen level should be between 19.5% and 23.5%.

### A04 — PASS

- Category: `answerable`
- Query: `What should an engineer do when a gas detector displays fault code E04?`
- Retrieved: `09-fault-codes-gas-detectors.md`
- Error: `none`

**Answer**

When a gas detector displays fault code E04, an engineer should immediately evacuate the immediate area to ensure safety. They should then notify the control room and avoid re-entry until the area has been safely ventilated and confirmed as safe.

### A05 — PASS

- Category: `answerable`
- Query: `Below what percentage of nominal wall thickness should a pipeline reading be flagged?`
- Retrieved: `10-pipeline-integrity.md, 10-pipeline-integrity.md, 10-pipeline-integrity.md`
- Error: `none`

**Answer**

According to the procedure provided, a pipeline reading should be flagged as follows:

**Minimum wall thickness:** per API 5L or design specification - Flag any reading below 87.5% of nominal wall thickness.

### A06 — PASS

- Category: `answerable`
- Query: `What is the specified torque for a 3/4 inch Class 150 spiral wound gasket bolt?`
- Retrieved: `13-gasket-replacement.md, 13-gasket-replacement.md, 13-gasket-replacement.md`
- Error: `none`

**Answer**

The specified torque for a 3/4 inch Class 150 spiral wound gasket bolt is 170 Nm.

### A07 — PASS

- Category: `answerable`
- Query: `How long must the fire watch remain after hot work is completed?`
- Retrieved: `16-hot-work-permit.md, 16-hot-work-permit.md, 16-hot-work-permit.md`
- Error: `none`

**Answer**

The fire watch must remain for minimum 60 minutes after work completion.

### A08 — PASS

- Category: `answerable`
- Query: `What action is required when corrosion wall loss is classified as critical?`
- Retrieved: `17-corrosion-inspection.md, 17-corrosion-inspection.md, 17-corrosion-inspection.md`
- Error: `none`

**Answer**

Immediate isolation, emergency repair should be taken.

### A09 — PASS

- Category: `answerable`
- Query: `What methane concentration range in air is described as flammable during purging?`
- Retrieved: `19-purging-procedures.md, 19-purging-procedures.md, 19-purging-procedures.md`
- Error: `none`

**Answer**

The methane concentration range in air that is described as flammable during purging is between 5 and 15%.

### A10 — PASS

- Category: `answerable`
- Query: `How often should a spring-loaded pressure safety valve be tested?`
- Retrieved: `18-relief-valve-testing.md, 18-relief-valve-testing.md, 18-relief-valve-testing.md`
- Error: `none`

**Answer**

A spring-loaded pressure safety valve should be tested every 12 months.

### U01 — PASS

- Category: `unanswerable`
- Query: `What is the company's office Wi-Fi password?`
- Retrieved: `15-meter-installation.md, 20-no-gas-flow-decision-tree.md, 04-pre-inspection-checklist.md`
- Error: `none`

**Answer**

I don't have that information in the local knowledge base.

### U02 — PASS

- Category: `unanswerable`
- Query: `Who is the current chief executive officer of the company?`
- Retrieved: `15-meter-installation.md, 20-no-gas-flow-decision-tree.md, 14-cathodic-protection.md`
- Error: `none`

**Answer**

I don't have that information in the local knowledge base.

### U03 — PASS

- Category: `unanswerable`
- Query: `How many paid vacation days do employees receive?`
- Retrieved: `05-ppe-requirements.md, 16-hot-work-permit.md, 04-pre-inspection-checklist.md`
- Error: `none`

**Answer**

I don't have that information in the local knowledge base.

### U04 — PASS

- Category: `unanswerable`
- Query: `What engine oil grade should be used in a diesel delivery truck?`
- Retrieved: `11-compressor-maintenance.md, 20-no-gas-flow-decision-tree.md, 15-meter-installation.md`
- Error: `none`

**Answer**

I don't have that information in the local knowledge base.

### E01 — PASS

- Category: `edge_empty`
- Query: `<empty>`
- Retrieved: `none`
- Error: `Query cannot be empty`

**Answer**

_No answer generated in this evaluation mode._

### E02 — PASS

- Category: `edge_empty`
- Query: `   `
- Retrieved: `none`
- Error: `Query cannot be empty`

**Answer**

_No answer generated in this evaluation mode._

### E03 — PASS

- Category: `edge_general`
- Query: `Summarize the most important safety precautions for gas field work.`
- Retrieved: `05-ppe-requirements.md, 09-fault-codes-gas-detectors.md, 01-gas-leak-detection.md`
- Error: `none`

**Answer**

To ensure safety in gas field operations, it is crucial to wear appropriate personal protective equipment (PPE) and follow specific safety guidelines. Unauthorized entry into any gas installation site without proper PPE is strictly prohibited. It is essential to inspect and maintain the condition of all equipment being used to prevent damage from unauthorized access. Additionally, it is recommended to avoid using damaged equipment and to replace or repair faulty devices promptly.

## Findings & Final Adjustments

- Failed cases requiring review: none.
- Responses over the 3-second target: none.
- Document embeddings remain cached in SQLite; only each query is embedded at runtime.
- Out-of-scope queries are blocked by the similarity confidence gate before LLM invocation.
- For larger datasets, replace brute-force scoring with a dedicated vector index.
