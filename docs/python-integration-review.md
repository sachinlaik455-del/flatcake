# Python integration review (2026-12-31)

Reviewed main at `d4fbb8e3`. Scope: Python SDK, runtime adapter construction, integration documentation and available Windows CI evidence. This is not a fresh benchmark, security audit or full review of the Rust storage engine.

## Score: 74/100

The weights and scores below are a reviewer rubric, not an automated quality score.

| Area | Score | Evidence |
| --- | ---: | --- |
| Correctness | 22/30 | Windows core CI passes; SDK request lifecycle and three adapter constructors fail on main. |
| Test evidence | 23/30 | Recorded Windows build, test, selftest and demo passed. Python integration regressions were not covered by that build. |
| Architecture and maintainability | 17/20 | Explicit module boundaries and stated storage invariants; SDK connection handling diverges from the existing connector. |
| Documentation | 7/10 | Architecture and limitations are documented; the SDK usage example omits required arguments. |
| Integration usability | 5/10 | Documented Windows target; real inference-framework integrations remain unverified and three adapter entry points raise errors. |

## Findings and next actions

1. **SDK connection lifecycle and usage example.** The service handles one request per connection (`src/platform/service.rs:82-114`), while the SDK on main reuses its connection (`python/flatcake_sdk.py:70-108`). The usage example also omits required registration fields. [PR 1](https://github.com/sachinlaik455-del/flatcake/pull/1) proposes a correction. Its four new Python regression tests failed on main and passed three times on the PR head, including a synthetic localhost service. The PR is open; Windows CI is awaiting maintainer approval.

2. **Runtime adapter constructors.** `CacheCompat` requires `model_arch` (`python/flatcake_connector.py:159-162`), but the SGLang, llama.cpp and Transformers helpers omit it (lines 268-272, 291-296 and 314-318). Reproduce without a service or inference framework:

   ```sh
   PYTHONPATH=python python -c "from flatcake_connector import FlatCakeClient, SGLangConnector; SGLangConnector(FlatCakeClient()).compat('example-model', num_layers=12)"
   ```

   Expected: a compatibility descriptor. Actual: `TypeError` for the missing required argument. The same failure was reproduced for the other two helpers. vLLM constructed a descriptor successfully. Pass verified model architecture metadata from each caller and add regression tests; do not relax the 17-field compatibility contract. This remains unresolved.

## Verification boundaries

The [Windows CI run on the reviewed main commit](https://github.com/sachinlaik455-del/flatcake/actions/runs/44612347242) passed the warning-as-error build, all Rust suites, selftest and demo. The local macOS Rust build cannot compile the Windows-specific file I/O. No production service, real inference runtime, GPU or benchmark was exercised for this review. Follow-up fixes should use the existing Windows checks and focused Python tests.
