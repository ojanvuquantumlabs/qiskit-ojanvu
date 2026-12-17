# qiskit-ojanvu

Official **Qiskit SDK v2.0+ (`BackendV2`)** provider for **Ojanvu Planck 2** room-temperature optical quantum processors via [Ojanvu Quantum Cloud](https://cloud.ojanvu.com).

Run your existing Qiskit circuits (`QuantumCircuit`, `transpile`, `BackendSamplerV2`, `BackendEstimatorV2`) directly on Ojanvu Planck 2 with a 2-line backend swap.

## Features

- **Qiskit SDK v2.0+ Native (`BackendV2` + `Target`):** Full `Target` definition for Planck 2's 336-qubit all-to-all optical register and native gate set (`I, X, Y, Z, H, S, Sdg, T, Tdg, SX, SXdg, RX, RY, RZ, P, U, CX, CZ, RZZ, CP, CRZ`).
- **Qiskit V2 Primitives Compatible:** Works directly with `BackendSamplerV2(backend=backend)` and `BackendEstimatorV2(backend=backend)`.
- **Automatic Batching:** Submitting a list of circuits via `backend.run([qc1, qc2, ...])` automatically uses `POST /v1/jobs/batch` (up to 20 circuits per API call).
- **Cryptographic Verification Receipts:** Every completed job includes its `ojanvu_job_id`, `execution_mode`, and public verification URL (`https://cloud.ojanvu.com/verify?job=...`) inside `ExperimentResult.header.metadata`.

## Installation

```bash
pip install qiskit-ojanvu
```

Get a free API key at [https://cloud.ojanvu.com](https://cloud.ojanvu.com) and export it:

```bash
export OJANVU_API_KEY="oj_live_..."
```

## Quick Start

### 1. Run a Qiskit Circuit (`backend.run`)

```python
from qiskit import QuantumCircuit, transpile
from qiskit_ojanvu import OjanvuProvider

provider = OjanvuProvider()  # reads OJANVU_API_KEY
backend = provider.get_backend("planck2")

qc = QuantumCircuit(4)
qc.h(0)
for i in range(3):
    qc.cx(i, i + 1)
qc.measure_all()

tqc = transpile(qc, backend)
job = backend.run(tqc, shots=1000)
result = job.result()

print("Counts:", result.get_counts())
print("Verify:", job.verify_urls[0])
```

### 2. Use Qiskit V2 Primitives (`BackendSamplerV2` & `BackendEstimatorV2`)

```python
from qiskit import QuantumCircuit, transpile
from qiskit.primitives import BackendSamplerV2, BackendEstimatorV2
from qiskit.quantum_info import SparsePauliOp
from qiskit_ojanvu import OjanvuProvider

backend = OjanvuProvider().get_backend("planck2")

qc = QuantumCircuit(2)
qc.h(0)
qc.cx(0, 1)

# SamplerV2
qc_meas = qc.copy()
qc_meas.measure_all()
sampler = BackendSamplerV2(backend=backend)
pub_result = sampler.run([transpile(qc_meas, backend)], shots=500).result()[0]
print("SamplerV2 counts:", pub_result.data.meas.get_counts())

# EstimatorV2
estimator = BackendEstimatorV2(backend=backend)
obs = SparsePauliOp.from_list([("ZZ", 1.0), ("XX", 1.0)])
est_result = estimator.run([(transpile(qc, backend), obs)]).result()[0]
print("EstimatorV2 <ZZ + XX>:", est_result.data.evs)
```

### 3. Batch Execution

```python
jobs_result = backend.run([tqc1, tqc2, tqc3], shots=256).result()
for i in range(3):
    print(f"Circuit {i}:", jobs_result.get_counts(i))
```

## Execution Modes & Hardware Scope

Ojanvu Planck 2 reports an explicit `execution_mode` on every job:
- `NATIVE_OPTICAL_1Q`: Pure single-qubit circuits up to 336 qubits.
- `NATIVE_CLIFFORD_MBQC`: Native multi-qubit Clifford/stabilizer circuits (`H, S, Sdg, X, Y, Z, CX, CZ`) up to 336 qubits.
- `HYBRID_CIRCUIT_CUTTING` / `HYBRID_CLIFFORD_T`: Non-Clifford entangled circuits executed via physical optical gate knitting / Howard-Campbell Clifford+T channel decomposition.

## License & Policies

- Licensed under [Apache-2.0](LICENSE).
- Adheres to the [Qiskit Code of Conduct](CODE_OF_CONDUCT.md).
- See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).
