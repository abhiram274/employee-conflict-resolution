# ResolvAI 20-Case Prompt & Eligibility Regression Report

- **Generated (UTC):** 2026-12-20 08:07:33 UTC
- **Benchmark Policy Cases:** 20
- **Top-1 Retrieval Accuracy:** 80.0% (16/20)
- **Top-3 Retrieval Accuracy:** 100.0% (20/20)
- **Eligibility Verdict Accuracy (20 policy cases):** 90.0% (18/20)
- **Server-Side Citation Grounding Rate:** 100.0% (20/20)
- **Expected Clause Cited Accuracy:** 80.0% (16/20)
- **Out-of-Policy Control Rejection Accuracy:** 5/5

## Per-Case Results

| # | Expected Clause | Top-3 Retrieved | Top-1 | Top-3 | Verdict | Cited Clauses | Grounded |
| ---: | :---: | :--- | :---: | :---: | :---: | :--- | :---: |
| 1 | `1.1` | `1.3, 1.4, 1.1` | MISS | PASS | `ineligible` | `1.3` | YES |
| 2 | `1.2` | `2.1, 1.2, 8.3` | MISS | PASS | `eligible` | `2.1` | YES |
| 3 | `1.3` | `1.3, 5.1, 7.2` | PASS | PASS | `eligible` | `1.3` | YES |
| 4 | `1.4` | `8.1, 1.4, 6.1` | MISS | PASS | `ineligible` | `8.1` | YES |
| 5 | `2.1` | `2.1, 1.2, 7.1` | PASS | PASS | `eligible` | `2.1` | YES |
| 6 | `2.2` | `2.2, 7.1, 2.1` | PASS | PASS | `eligible` | `2.2` | YES |
| 7 | `3.1` | `3.1, 3.2, 7.1` | PASS | PASS | `eligible` | `3.1` | YES |
| 8 | `3.2` | `3.2, 4.2, 7.1` | PASS | PASS | `eligible` | `3.2` | YES |
| 9 | `3.3` | `3.3, 3.2, 6.2` | PASS | PASS | `eligible` | `3.3` | YES |
| 10 | `4.1` | `4.1, 1.4, 7.2` | PASS | PASS | `eligible` | `4.1` | YES |
| 11 | `4.2` | `4.2, 3.2, 1.4` | PASS | PASS | `eligible` | `4.2` | YES |
| 12 | `5.1` | `5.2, 7.2, 5.1` | MISS | PASS | `eligible` | `5.2` | YES |
| 13 | `5.2` | `5.2, 8.2, 4.1` | PASS | PASS | `eligible` | `5.2` | YES |
| 14 | `6.1` | `6.1, 7.1, 6.2` | PASS | PASS | `eligible` | `6.1` | YES |
| 15 | `6.2` | `6.2, 7.1, 1.4` | PASS | PASS | `eligible` | `6.2` | YES |
| 16 | `7.1` | `7.1, 2.2, 1.2` | PASS | PASS | `eligible` | `7.1` | YES |
| 17 | `7.2` | `7.2, 7.1, 1.2` | PASS | PASS | `eligible` | `7.2` | YES |
| 18 | `8.1` | `8.1, 8.2, 2.2` | PASS | PASS | `eligible` | `8.1` | YES |
| 19 | `8.2` | `8.2, 8.1, 5.2` | PASS | PASS | `eligible` | `8.2` | YES |
| 20 | `8.3` | `8.3, 5.2, 8.2` | PASS | PASS | `eligible` | `8.3` | YES |
