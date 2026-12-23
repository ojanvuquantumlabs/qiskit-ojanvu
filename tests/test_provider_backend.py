"""Offline unit tests for qiskit-ojanvu (Qiskit SDK v2.x BackendV2 & V2 Primitives)."""

from __future__ import annotations

import pytest
from qiskit import QuantumCircuit, transpile
from qiskit.primitives import BackendEstimatorV2, BackendSamplerV2
from qiskit.providers import JobStatus
from qiskit.quantum_info import SparsePauliOp

from qiskit_ojanvu import OjanvuBackend, OjanvuProvider
from qiskit_ojanvu.exceptions import OjanvuAuthError, OjanvuError
from qiskit_ojanvu.qasm_utils import circuit_to_qasm2, format_counts_for_qiskit


class _StubClient:
    """In-memory transport stub for offline CI verification of Qiskit V2 contracts."""

    def __init__(self) -> None:
        self.submitted_single = []
        self.submitted_batches = []
        self._jobs = {}

    def list_devices(self):
        return [
            {
                "id": "qpu_254f9eac3455",
                "name": "alpha",
                "device_model": "Planck 2",
                "max_qubits": 336,
                "status": "ONLINE",
            }
        ]

    def submit_job(self, circuit_qasm, shots=1024, name=None, device_id=None, allow_fallback=True):
        jid = f"oj_job_unit_{len(self._jobs) + 1:04d}"
        self.submitted_single.append((circuit_qasm, shots, name, device_id))
        # Deterministic Bell-like counts for testing Result / SamplerV2 / EstimatorV2
        n_bits = 2 if "q[2]" in circuit_qasm else 4
        half = shots // 2
        self._jobs[jid] = {
            "job_id": jid,
            "status": "COMPLETED",
            "shots": shots,
            "execution_mode": "NATIVE_CLIFFORD_MBQC",
            "execution_time": 0.42,
            "counts": {"0" * n_bits: half, "1" * n_bits: shots - half},
        }
        return {"job_id": jid, "status": "QUEUED"}

    def submit_batch(self, jobs, device_id=None, allow_fallback=True, pack=True):
        self.submitted_batches.append((jobs, device_id))
        out = []
        for idx, item in enumerate(jobs):
            jid = f"oj_job_batch_{len(self._jobs) + 1:04d}"
            shots = int(item["shots"])
            self._jobs[jid] = {
                "job_id": jid,
                "status": "COMPLETED",
                "shots": shots,
                "execution_mode": "NATIVE_CLIFFORD_MBQC",
                "execution_time": 0.35,
                "counts": {"00": shots // 2, "11": shots - shots // 2},
            }
            out.append({"job_id": jid, "index": idx, "status": "QUEUED"})
        return {"batch_id": "oj_batch_unit_01", "jobs": out}

    def get_job(self, job_id):
        return self._jobs[job_id]

    def cancel_job(self, job_id):
        self._jobs[job_id]["status"] = "CANCELLED"
        return {"status": "cancelled"}


def _make_backend():
    stub = _StubClient()
    provider = OjanvuProvider(api_key="oj_live_test_key")
    provider._client = stub
    provider._backends_cache = None
    backend = provider.get_backend("planck2")
    return provider, backend, stub


def test_missing_api_key_raises(monkeypatch):
    monkeypatch.delenv("OJANVU_API_KEY", raising=False)
    with pytest.raises(OjanvuAuthError):
        OjanvuProvider()


def test_provider_discovery_and_aliases():
    provider, backend, _ = _make_backend()
    assert isinstance(backend, OjanvuBackend)
    assert backend.name == "alpha"
    assert backend.device_id == "qpu_254f9eac3455"
    assert backend.num_qubits == 336
    assert provider.get_backend("alpha").device_id == "qpu_254f9eac3455"
    assert provider.get_backend("qpu_254f9eac3455").name == "alpha"
    with pytest.raises(OjanvuError):
        provider.get_backend("nonexistent_qpu")


def test_target_and_transpile_all_to_all():
    _, backend, _ = _make_backend()
    qc = QuantumCircuit(6)
    qc.h(0)
    qc.ccx(0, 1, 5)  # Toffoli decomposed by Qiskit transpiler into Planck 2 native gates
    qc.measure_all()
    tqc = transpile(qc, backend, optimization_level=1)
    qasm_str, num_clbits, creg_sizes = circuit_to_qasm2(tqc)
    assert "OPENQASM 2.0;" in qasm_str
    assert num_clbits == 6
    assert creg_sizes == [6]


def test_single_and_batch_run_result():
    _, backend, stub = _make_backend()
    qc = QuantumCircuit(2)
    qc.h(0)
    qc.cx(0, 1)
    qc.measure_all()

    job = backend.run(qc, shots=200)
    assert job.status() == JobStatus.DONE
    res = job.result()
    assert res.get_counts() == {"00": 100, "11": 100}
    assert res.results[0].header["metadata"]["execution_mode"] == "NATIVE_CLIFFORD_MBQC"
    assert len(stub.submitted_single) == 1

    # Batch submission
    bjob = backend.run([qc, qc, qc], shots=100)
    bres = bjob.result()
    assert len(stub.submitted_batches) == 1
    assert len(bjob.cloud_job_ids) == 3
    for i in range(3):
        assert bres.get_counts(i) == {"00": 50, "11": 50}


def test_qiskit_v2_primitives_sampler_and_estimator():
    _, backend, _ = _make_backend()
    qc = QuantumCircuit(2)
    qc.h(0)
    qc.cx(0, 1)

    qc_m = qc.copy()
    qc_m.measure_all()
    sampler = BackendSamplerV2(backend=backend)
    pub_res = sampler.run([transpile(qc_m, backend)], shots=100).result()[0]
    counts = pub_res.data.meas.get_counts()
    assert sum(counts.values()) == 100
    assert counts["00"] == 50 and counts["11"] == 50

    estimator = BackendEstimatorV2(backend=backend)
    obs = SparsePauliOp.from_list([("ZZ", 1.0)])
    est_res = estimator.run([(transpile(qc, backend), obs)]).result()[0]
    assert pytest.approx(float(est_res.data.evs), abs=1e-6) == 1.0


def test_format_counts_multi_register():
    out = format_counts_for_qiskit({"1011": 7, "0001": 3}, num_clbits=4, creg_sizes=[2, 2])
    assert out == {"10 11": 7, "00 01": 3}
