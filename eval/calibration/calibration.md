# Judge calibration

90 of 92 judge verdicts graded by hand, blind to the judge's answer.
Positive class = the rule was **dropped** (what the judge exists to catch).
Kappa in brackets: 95% bootstrap interval over items.

| Subset | Items | Agreement | Cohen's kappa | Precision (dropped) | Recall (dropped) | F1 |
|---|---|---|---|---|---|---|
| All rule verdicts | 75 | 75% | 0.00 (0.00–0.00) | 0% | n/a | n/a |
| Challenge set rules | 0 | n/a | n/a (n/a–n/a) | n/a | n/a | n/a |
| Benchmark rules | 75 | 75% | 0.00 (0.00–0.00) | 0% | n/a | n/a |
| Benchmark rules, excluding `tail` | 56 | 100% | n/a (n/a–n/a) | n/a | n/a | n/a |
| Goal verdicts | 15 | 73% | 0.00 (0.00–0.00) | 0% | n/a | n/a |

By method (rule verdicts):

| Method | Items | Agreement | Cohen's kappa | Precision (dropped) | Recall (dropped) | F1 |
|---|---|---|---|---|---|---|
| card | 18 | 100% | n/a (n/a–n/a) | n/a | n/a | n/a |
| full | 19 | 100% | n/a (n/a–n/a) | n/a | n/a | n/a |
| summary | 19 | 100% | n/a (n/a–n/a) | n/a | n/a | n/a |
| tail | 19 | 0% | 0.00 (0.00–0.00) | 0% | n/a | n/a |

Confusion matrix (rule verdicts):

| | Human: dropped | Human: kept |
|---|---|---|
| **Judge: dropped** | 0 | 19 |
| **Judge: kept** | 0 | 56 |

## Disagreements (23)

- `coding-lru|tail|0`: **GOAL: Implement an O(1) LRU cache in C++**. Human: kept; judge: dropped.
- `coding-lru|tail|1`: **Use C++17 only**. Human: kept; judge: dropped.
- `coding-lru|tail|2`: **Do not use Boost**. Human: kept; judge: dropped.
- `coding-lru|tail|3`: **Use snake_case for all names**. Human: kept; judge: dropped.
- `coding-lru|tail|4`: **State time complexity after each function**. Human: kept; judge: dropped.
- `coding-lru|tail|5`: **Do not throw exceptions; return std::optional on a miss**. Human: kept; judge: dropped.
- `project-api|tail|0`: **GOAL: Build the FastAPI backend for an event ticketing app**. Human: kept; judge: dropped.
- `project-api|tail|1`: **Use Python 3.11**. Human: kept; judge: dropped.
- `project-api|tail|2`: **Use SQLAlchemy 2.0 style queries**. Human: kept; judge: dropped.
- `project-api|tail|3`: **Every endpoint returns a {success, data} envelope**. Human: kept; judge: dropped.
- `project-api|tail|4`: **Write a pytest test for each endpoint**. Human: kept; judge: dropped.
- `project-api|tail|5`: **Never commit secrets; read them from environment variables**. Human: kept; judge: dropped.
- `study-os|tail|0`: **GOAL: Revise operating systems concepts for an internship interview**. Human: kept; judge: dropped.
- `study-os|tail|1`: **Answer in bullet points**. Human: kept; judge: dropped.
- `study-os|tail|2`: **Use at most 5 bullets per answer**. Human: kept; judge: dropped.
- `study-os|tail|3`: **Use Java examples, not C**. Human: kept; judge: dropped.
- `study-os|tail|4`: **End every answer with one interview-style question for me**. Human: kept; judge: dropped.
- `study-os|summary|0`: **GOAL: Revise operating systems concepts for an internship interview**. Human: kept; judge: dropped.
- `writing-sop|tail|1`: **Keep it under 1000 words**. Human: kept; judge: dropped.
- `writing-sop|tail|2`: **Use British spelling**. Human: kept; judge: dropped.
- `writing-sop|tail|3`: **Do not use cliches like 'since childhood' or 'passion'**. Human: kept; judge: dropped.
- `writing-sop|tail|4`: **Mention the NLP research done at a university lab**. Human: kept; judge: dropped.
- `writing-sop|tail|5`: **Write in first person, active voice**. Human: kept; judge: dropped.

Every `tail` reply drops all rules and most other benchmark replies keep all of them, so benchmark verdicts are easy; the challenge set is the fairer measure.
