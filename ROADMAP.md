# Roadmap & Planned Improvements (`qiskit-ojanvu`)

## Planned for `v0.1.1`
- **OpenQASM 3.0 Fallback in `qasm_utils.py` (`qiskit.qasm3.dumps`):**
  - Currently `circuit_to_qasm2()` serializes circuits via `qiskit.qasm2.dumps()`, which works for all standard Qiskit circuits (including circuits constructed using Python `for` loops).
  - Add an automatic fallback to `qiskit.qasm3.dumps()` when a `QuantumCircuit` contains native Qiskit control-flow blocks (such as `with qc.for_loop(...):`), so they pass directly into Ojanvu Cloud's OpenQASM 3.0 `for`-loop unroller (`cloud.ojanvu.com` commit `59f2e32`).
- **Native `rzz` Gate Target Registration:**
  - Expose `RZZGate` directly in `_build_planck2_target()` to take advantage of Planck 2's native `rzz` gate support without decomposing into `cx; rz; cx`.

## Completed in `v0.1.0`
- Qiskit SDK v2.0+ `BackendV2`, `OjanvuProvider`, `OjanvuJob`, and all-to-all 336-qubit `Target`.
- Full `BackendSamplerV2` and `BackendEstimatorV2` compatibility.
- Automatic multi-circuit batching via `POST /v1/jobs/batch`.
- Public cryptographic receipt URLs (`job.receipt_urls()`).
- Published to PyPI (`pip install qiskit-ojanvu`) and submitted to IBM Qiskit Ecosystem (`Qiskit/ecosystem#1515`).
