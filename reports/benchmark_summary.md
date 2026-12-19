# DocRecon AI - Benchmark Report

Evaluation of document extraction, selective routing and invoice reconciliation.

## Extraction performance

| Metric | Development | Test |
| --- | --- | --- |
| Documents | 12 | 20 |
| Field accuracy | 85.00% | 91.00% |
| Item precision | 100.00% | 100.00% |
| Item recall | 86.67% | 87.50% |
| Item F1 | 92.86% | 93.33% |
| Extraction errors | 2 | 4 |

## Held-out test latency

| Metric | Seconds |
| --- | --- |
| Mean | 6.623 |
| Median | 6.857 |
| P95 | 10.312 |
| Maximum | 11.05 |

## Selective routing

| Metric | Value |
| --- | --- |
| OCR confidence threshold | 85.0 |
| Routed documents | 4 |
| Selected pages | 6 |
| Total pages | 38 |
| Page routing rate | 15.79% |

## Reconciliation agreement

| Metric | Value |
| --- | --- |
| Status agreement | 90.00% |
| PO selection agreement | 90.00% |
| Exact discrepancy code agreement | 80.00% |
| Discrepancy code precision | 52.38% |
| Discrepancy code recall | 88.00% |
| Discrepancy code F1 | 65.67% |

## Independent scenario validation

| Metric | Value |
| --- | --- |
| Decision accuracy | 90.00% |
| Precision | 88.89% |
| Recall | 100.00% |
| Specificity | 50.00% |
| F1 score | 94.12% |
| True positives | 8 |
| True negatives | 1 |
| False positives | 1 |
| False negatives | 0 |

## Scenario breakdown

| Invoice | Scenario | Expected | Predicted | Exact codes |
| --- | --- | --- | --- | --- |
| inv-0031 | match | matched | matched | Yes |
| inv-0032 | quantity | needs_review | needs_review | Yes |
| inv-0033 | price | needs_review | needs_review | Yes |
| inv-0034 | missing | needs_review | needs_review | Yes |
| inv-0035 | extra | needs_review | needs_review | Yes |
| inv-0036 | tax | needs_review | needs_review | No |
| inv-0037 | grand_total | needs_review | needs_review | Yes |
| inv-0038 | unmatched | unmatched | unmatched | Yes |
| inv-0039 | duplicate | needs_review | needs_review | Yes |
| inv-0040 | match | matched | needs_review | No |

## Hosted vision comparison

| Metric | OCR only | Selective |
| --- | --- | --- |
| Field accuracy | 91.00% | 91.00% |
| Item F1 | 93.33% | 93.33% |
| API call attempts | 0 | 6 |
| Extraction errors | 4 | 4 |
| Cost estimate complete | True | False |

## Limitations

- The benchmark uses synthetic documents and a small held-out test dataset.
- Reconciliation code agreement is measured against the reconciliation engine operating on ground-truth documents.
- A correct review decision does not guarantee that the actual discrepancy was identified.
- Zero false negatives on this dataset does not guarantee zero false negatives in production.
- Hosted vision usage reporting was incomplete. Actual API cost cannot be established from this experiment.
