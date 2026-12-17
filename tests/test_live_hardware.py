"""Live hardware integration tests against Ojanvu Planck 2 Cloud (requires OJANVU_API_KEY)."""

from __future__ import annotations

import os
import pytest
from qiskit import QuantumCircuit, transpile
from qiskit.primitives import BackendEstimatorV2, BackendSamplerV2
from qiskit.quantum_info import SparsePauliOp

from qiskit_ojanvu import OjanvuProvider

pytestmark = pytest.mark.skipif(
    not os.environ.get("OJANVU_API_KEY"),
    reason="OJANVU_API_KEY not set; skipping live Planck 2 hardware tests.",
)


def test_live_bell_and_8q_ghz():
    backend = OjanvuProvider().get_backend("planck2")
    assert backend.num_qubits == 336

    qc = QuantumCircuit(8, name="qiskit_ojanvu_8q_ghz")
    qc.h(0)
    for i in range(7):
        qc.cx(i, i + 1)
    qc.measure_all()

    job = backend.run(transpile(qc, backend), shots=100)
    res = job.result(timeout=60)
    counts = res.get_counts()
    assert sum(counts.values()) == 100
    ghz_prob = (counts.get("00000000", 0) + counts.get("11111111", 0)) / 100.0
    assert ghz_prob >= 0.90, f"Unexpected 8Q GHZ fidelity: {counts}"
    print(f"\n  [LIVE 8Q GHZ] {job.cloud_job_ids[0]} | fidelity={ghz_prob:.2%} | {job.verify_urls[0]}")


def test_live_batch_and_sampler_v2_and_estimator_v2():
    backend = OjanvuProvider().get_backend("planck2")

    qc = QuantumCircuit(2, name="qiskit_ojanvu_bell")
    qc.h(0)
    qc.cx(0, 1)

    qc_m = qc.copy()
    qc_m.measure_all()
    tqc_m = transpile(qc_m, backend)

    # 1. Batch run (2 circuits via POST /v1/jobs/batch)
    bjob = backend.run([tqc_m, tqc_m], shots=64)
    bres = bjob.result(timeout=60)
    assert len(bjob.cloud_job_ids) == 2
    for i in range(2):
        c = bres.get_counts(i)
        assert sum(c.values()) == 64
        assert (c.get("00", 0) + c.get("11", 0)) / 64.0 >= 0.90
    print(f"\n  [LIVE BATCH] {bjob.cloud_job_ids}")

    # 2. BackendSamplerV2
    sampler = BackendSamplerV2(backend=backend)
    s_pub = sampler.run([tqc_m], shots=64).result()[0]
    s_counts = s_pub.data.meas.get_counts()
    assert sum(s_counts.values()) == 64
    assert (s_counts.get("00", 0) + s_counts.get("11", 0)) / 64.0 >= 0.90
    print(f"  [LIVE SamplerV2] counts={s_counts}")

    # 3. BackendEstimatorV2 (<ZZ> on Bell state == +1.0)
    estimator = BackendEstimatorV2(backend=backend)
    obs = SparsePauliOp.from_list([("ZZ", 1.0)])
    e_pub = estimator.run([(transpile(qc, backend), obs)]).result()[0]
    ev = float(e_pub.data.evs)
    assert ev >= 0.90, f"Unexpected Bell <ZZ> expectation: {ev}"
    print(f"  [LIVE EstimatorV2] <ZZ> = {ev:.4f}")
