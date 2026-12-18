# qiskit-ojanvu

[![Qiskit Ecosystem](https://qisk.it/e-42aecabf)](https://qisk.it/e)

Official **Qiskit SDK v2.0+ (`BackendV2`)** provider for **Ojanvu Planck 2** room-temperature 336-qubit optical quantum processors via [Ojanvu Quantum Cloud](https://cloud.ojanvu.com).

If you already write quantum circuits in Qiskit, you do not need to learn a new SDK. Change two lines to run your circuits on live Ojanvu Planck 2 hardware with full support for `transpile`, automatic batching, `BackendSamplerV2`, `BackendEstimatorV2`, and public SHA-256 verification receipts.

---

## Specifications & Compatibility

| Attribute | Details |
| :--- | :--- |
| **PyPI Package** | `pip install qiskit-ojanvu` ([pypi.org/project/qiskit-ojanvu](https://pypi.org/project/qiskit-ojanvu/)) |
| **Requirements** | Python `>= 3.9`, Qiskit SDK `>= 2.0.0`, `requests >= 2.28` |
| **Register & Topology** | **336 qubits**, **all-to-all optical connectivity** (zero SWAP routing overhead) |
| **Native 1Q Gates** | `i, x, y, z, h, s, sdg, t, tdg, sx, sxdg, rx, ry, rz, p, u` |
| **Native 2Q Gates** | `cx, cz, rzz, cp, crz` |
| **Bit Ordering** | Standard Qiskit **MSB-first** (`c[n-1]...c[0]`, `c[0]` rightmost) |
| **Batching** | Automatic `POST /v1/jobs/batch` (up to 20 circuits per API call) |
| **Verification Receipts** | Every result includes `ojanvu_job_id`, `execution_mode`, and `https://cloud.ojanvu.com/verify?job=...` |

---

## Step 1: Install & Get an API Key

1. Install from PyPI:
   ```bash
   pip install qiskit-ojanvu
   ```
2. Sign in at [https://cloud.ojanvu.com](https://cloud.ojanvu.com) and copy your API key from the **API & SDK** tab.
3. Export it as an environment variable (never hardcode keys in source control):
   ```bash
   # macOS / Linux
   export OJANVU_API_KEY="oj_live_your_key_here"

   # Windows PowerShell
   $env:OJANVU_API_KEY="oj_live_your_key_here"
   ```

---

## Step 2: 2-Line Migration From Existing Qiskit Code

Replace your simulator or existing cloud provider with `OjanvuProvider`:

```python
# BEFORE:
# from qiskit_ibm_runtime import QiskitRuntimeService
# backend = QiskitRuntimeService().backend("ibm_...")

# AFTER (Ojanvu Planck 2):
from qiskit_ojanvu import OjanvuProvider
backend = OjanvuProvider().get_backend("planck2")

print("Backend:", backend.name, "| Node ID:", backend.device_id)
print("Qubits:", backend.num_qubits, "| Max batch size:", backend.max_circuits)
```

---

## Step 3: Run Your First Circuit & Inspect Receipts

Always add measurements (`qc.measure_all()` or `qc.measure(q, c)`) and run `transpile(qc, backend)` so high-level gates (such as `ccx` Toffoli or `swap`) compile to Planck 2's native gate set:

```python
from qiskit import QuantumCircuit, transpile
from qiskit_ojanvu import OjanvuProvider

provider = OjanvuProvider()  # reads OJANVU_API_KEY automatically
backend = provider.get_backend("planck2")

qc = QuantumCircuit(8, name="planck2_ghz_8q")
qc.h(0)
for i in range(7):
    qc.cx(i, i + 1)
qc.measure_all()

tqc = transpile(qc, backend)
job = backend.run(tqc, shots=1000)

print("Job ID:", job.cloud_job_ids[0])
print("Status:", job.status())

result = job.result(timeout=120)
meta = result.results[0].header["metadata"]

print("Counts:", result.get_counts())
print("Execution mode:", meta["execution_mode"])
print("Hardware time (s):", meta["execution_time_s"])
print("Public receipt:", job.verify_urls[0])
```

---

## Step 4: Qiskit V2 Primitives (`BackendSamplerV2` & `BackendEstimatorV2`)

```python
from qiskit import QuantumCircuit, transpile
from qiskit.primitives import BackendSamplerV2, BackendEstimatorV2
from qiskit.quantum_info import SparsePauliOp
from qiskit_ojanvu import OjanvuProvider

backend = OjanvuProvider().get_backend("planck2")

qc = QuantumCircuit(2)
qc.h(0)
qc.cx(0, 1)

# 1. BackendSamplerV2 (requires measurements)
qc_meas = qc.copy()
qc_meas.measure_all()
sampler = BackendSamplerV2(backend=backend)
pub_result = sampler.run([transpile(qc_meas, backend)], shots=500).result()[0]
print("SamplerV2 counts:", pub_result.data.meas.get_counts())

# 2. BackendEstimatorV2 (do NOT add measurements; Estimator appends basis rotations)
estimator = BackendEstimatorV2(backend=backend)
obs = SparsePauliOp.from_list([("ZZ", 1.0), ("XX", 1.0)])
est_result = estimator.run([(transpile(qc, backend), obs)]).result()[0]
print("EstimatorV2 <ZZ + XX>:", float(est_result.data.evs))
```

---

## Step 5: Automatic Batch Execution

Pass a list of circuits to `backend.run([...])` to dispatch them together via `POST /v1/jobs/batch`:

```python
from qiskit import QuantumCircuit, transpile
from qiskit_ojanvu import OjanvuProvider

backend = OjanvuProvider().get_backend("planck2")

circuits = []
for basis in ("Z", "X"):
    qc = QuantumCircuit(2, name=f"bell_{basis}")
    qc.h(0)
    qc.cx(0, 1)
    if basis == "X":
        qc.h([0, 1])
    qc.measure_all()
    circuits.append(transpile(qc, backend))

batch_job = backend.run(circuits, shots=256)
batch_res = batch_job.result()

for i, jid in enumerate(batch_job.cloud_job_ids):
    print(f"Circuit {i} ({jid}):", batch_res.get_counts(i))
```

---

## Execution Modes on Planck 2

Planck 2 selects the appropriate physical execution path automatically and reports it in `result.results[i].header["metadata"]["execution_mode"]`:

| Execution Mode | Circuit Class | Execution Behavior |
| :--- | :--- | :--- |
| `NATIVE_OPTICAL_1Q` | Single-qubit circuits (1 to 336Q) | Direct room-temperature optical execution across 336 channels. |
| `NATIVE_CLIFFORD_MBQC` | Multi-qubit Clifford / stabilizer circuits (`H, S, Sdg, X, Y, Z, CX, CZ`) up to 336Q | Native 336-qubit all-to-all optical MBQC stabilizer execution. |
| `HYBRID_CIRCUIT_CUTTING` | Entangled non-Clifford circuits (<= 5 fused 2Q cuts) | Parallel-packed Mitarai-Fujii optical gate knitting with bit-flip readout twirling. |
| `HYBRID_CLIFFORD_T` | Deep `CX`/`CZ` circuits with non-Clifford 1Q rotations (`T, Tdg, RX, RY, RZ`) | Howard-Campbell 3-term Clifford+T channel decomposition packed onto Planck 2's native 336Q Clifford engine. |

---

## Troubleshooting & FAQ

- **`ValueError: QuantumCircuit has no measurements`**: Call `qc.measure_all()` before `backend.run(qc)`. For `BackendEstimatorV2`, do not add measurements (Qiskit adds them automatically).
- **`OjanvuAuthError: Missing Ojanvu API key`**: Export `OJANVU_API_KEY="oj_live_..."` or pass `OjanvuProvider(api_key="oj_live_...")`.
- **`OjanvuTimeoutError`**: Increase the polling timeout with `job.result(timeout=300, wait=1.5)`, or cancel a queued job with `job.cancel()`.
- **Looking for 512-variable Dense QUBO, 1M Hybrid BQM, Float64 Linear Solver, or VQE?** Install the main Ojanvu SDK (`pip install ojanvu`) alongside `qiskit-ojanvu`.

---

## License & Governance

- Licensed under [Apache-2.0](LICENSE).
- Adheres to the [Qiskit Code of Conduct](CODE_OF_CONDUCT.md).
- See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).
