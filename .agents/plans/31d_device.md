# Plan 31d. Keep GPU pair scoring faithful to the device baseline

1. Objective. Resolve observed order drift recorded at 78fa0744.
2. Non-goals. Do not shrink the candidate pool, disable GPU loading,
   change logits, infer confidence thresholds or alter model identity.
3. Quality. All 40 inputs must use full pairs on affected accelerators.
4. Arena. Latency and the independent provider reviewer reject score
   thresholds and speculative retries. A failed GPU initialization still
   runs on the host. Track the outcome of actual loading separately from
   model identity. Validate full and prefix scores on identical inputs.
5. Trade-off. Spend the extra GPU work to protect correct ordering. Check
   the other accelerator separately and disable splitting on any drift.
6. TDD. Distinguish successful Linux offload from initialization failure,
   CPU-only runtimes and Metal. Verify tokens and candidate count.
7. Cleanup. Record device comparisons, rerun full gates and release.
