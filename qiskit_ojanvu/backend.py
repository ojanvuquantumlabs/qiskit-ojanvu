"""Qiskit BackendV2 implementation for Ojanvu Planck 2 optical QPUs."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Union

from qiskit import QuantumCircuit
from qiskit.circuit import Measure, Parameter
from qiskit.circuit.library import (
    CCXGate,
    CHGate,
    CPhaseGate,
    CRXGate,
    CRYGate,
    CRZGate,
    CSwapGate,
    CXGate,
    CYGate,
    CZGate,
    ECRGate,
    HGate,
    IGate,
    iSwapGate,
    PhaseGate,
    RXGate,
    RXXGate,
    RYGate,
    RYYGate,
    RZGate,
    RZXGate,
    RZZGate,
    SdgGate,
    SGate,
    SwapGate,
    SXdgGate,
    SXGate,
    TdgGate,
    TGate,
    UGate,
    XGate,
    YGate,
    ZGate,
)
from qiskit.providers import BackendV2, Options
from qiskit.transpiler import Target

from .client import OjanvuAPIClient
from .job import OjanvuJob
from .qasm_utils import circuit_to_qasm2
from .version import __version__

_MAX_BATCH_SIZE = 100


def _build_planck2_target(num_qubits: int) -> Target:
    """
    Construct a Qiskit Target describing Ojanvu Planck 2's all-to-all optical register
    and supported native 1Q/2Q gate set. Using properties=None denotes ideal all-to-all
    connectivity for Qiskit's transpiler without creating O(N^2) edge dicts.
    """
    target = Target(
        description=f"Ojanvu Planck 2 Room-Temperature Optical QPU ({num_qubits} qubits, all-to-all)",
        num_qubits=int(num_qubits),
    )
    theta = Parameter("theta")
    phi = Parameter("phi")
    lam = Parameter("lam")

    # 1-qubit gates (all qubits)
    for gate in (
        IGate(),
        XGate(),
        YGate(),
        ZGate(),
        HGate(),
        SGate(),
        SdgGate(),
        TGate(),
        TdgGate(),
        SXGate(),
        SXdgGate(),
        RXGate(theta),
        RYGate(theta),
        RZGate(theta),
        PhaseGate(lam),
        UGate(theta, phi, lam),
        Measure(),
    ):
        target.add_instruction(gate, properties=None)

    # 2-qubit and 3-qubit entangling gates (all-to-all optical connectivity)
    for gate2 in (
        CXGate(),
        CYGate(),
        CZGate(),
        CHGate(),
        SwapGate(),
        iSwapGate(),
        ECRGate(),
        RZZGate(theta),
        RXXGate(theta),
        RYYGate(theta),
        RZXGate(theta),
        CPhaseGate(lam),
        CRXGate(theta),
        CRYGate(theta),
        CRZGate(lam),
        CCXGate(),
        CSwapGate(),
    ):
        target.add_instruction(gate2, properties=None)

    return target


class OjanvuBackend(BackendV2):
    """
    Qiskit BackendV2 representing an Ojanvu Planck 2 room-temperature optical QPU.

    Fully compatible with:
      - qiskit.transpile(qc, backend)
      - backend.run(qc, shots=1024) and backend.run([qc1, qc2, ...], shots=1024)
      - qiskit.primitives.BackendSamplerV2(backend=backend)
      - qiskit.primitives.BackendEstimatorV2(backend=backend)
    """

    def __init__(
        self,
        provider: Any,
        client: OjanvuAPIClient,
        device_info: Dict[str, Any],
    ) -> None:
        dev_name = str(device_info.get("name") or device_info.get("id") or "planck2")
        dev_model = str(device_info.get("device_model") or "Planck 2")
        num_qubits = int(device_info.get("max_qubits") or device_info.get("qubits") or 2571)

        super().__init__(
            provider=provider,
            name=dev_name,
            description=f"Ojanvu {dev_model} room-temperature optical QPU ({num_qubits}Q)",
            backend_version=__version__,
        )
        self._client = client
        self._device_info = dict(device_info)
        self._device_id = str(device_info.get("id") or dev_name)
        self._target = _build_planck2_target(num_qubits)

    @property
    def target(self) -> Target:
        return self._target

    @property
    def max_circuits(self) -> int:
        return _MAX_BATCH_SIZE

    @property
    def device_id(self) -> str:
        """Ojanvu Cloud hardware node ID (e.g. qpu_254f9eac3455)."""
        return self._device_id

    @property
    def device_info(self) -> Dict[str, Any]:
        """Raw public capability metadata returned by GET /v1/devices."""
        return dict(self._device_info)

    @classmethod
    def _default_options(cls) -> Options:
        return Options(shots=1024, memory=False, allow_fallback=True)

    def analyze(
        self,
        circuit: QuantumCircuit,
        shots: Optional[int] = None,
        include_ideal: bool = False,
    ) -> Dict[str, Any]:
        """
        Zero-credit, sub-50 ms Pre-Flight Hardware Analysis for a Qiskit QuantumCircuit
        on Ojanvu Planck 2 (POST /v1/analyze). Returns feasibility, execution regime,
        cut/gamma overhead, white-box compiler trace, and optional ideal probabilities.
        """
        qasm_str, _, _ = circuit_to_qasm2(circuit)
        return self._client.analyze(
            circuit_qasm=qasm_str,
            shots=int(shots if shots is not None else self.options.shots),
            include_ideal=bool(include_ideal),
        )

    def run(
        self,
        run_input: Union[QuantumCircuit, Sequence[QuantumCircuit]],
        **options: Any,
    ) -> OjanvuJob:
        """
        Execute one or more Qiskit QuantumCircuits on Ojanvu Planck 2 Cloud.

        Args:
            run_input: Single QuantumCircuit or sequence of QuantumCircuits.
            shots: Number of measurement shots per circuit (default 1024).
            memory: If True, populate per-shot memory list in Result (used by BackendSamplerV2).

        Returns:
            OjanvuJob instance.
        """
        circuits: List[QuantumCircuit] = (
            [run_input] if isinstance(run_input, QuantumCircuit) else list(run_input)
        )
        if not circuits:
            raise ValueError("run_input must contain at least one QuantumCircuit.")

        shots = int(options.get("shots", self.options.shots))
        memory = bool(options.get("memory", self.options.memory))
        allow_fallback = bool(options.get("allow_fallback", self.options.allow_fallback))

        serialized: List[Dict[str, Any]] = []
        circuit_metadata: List[Dict[str, Any]] = []

        for idx, qc in enumerate(circuits):
            if qc.num_qubits > self.num_qubits:
                raise ValueError(
                    f"Circuit {idx} requires {qc.num_qubits} qubits, exceeding "
                    f"{self.name}'s capacity of {self.num_qubits} qubits."
                )
            qasm_str, num_clbits, creg_sizes = circuit_to_qasm2(qc)
            cname = qc.name or f"circuit_{idx}"
            serialized.append({"circuit": qasm_str, "shots": shots, "name": cname})
            circuit_metadata.append(
                {
                    "name": cname,
                    "num_qubits": qc.num_qubits,
                    "num_clbits": num_clbits,
                    "creg_sizes": creg_sizes,
                    "creg_specs": [(cr.name, cr.size) for cr in qc.cregs],
                }
            )

        job_ids: List[str] = []
        batch_id: Optional[str] = None

        if len(serialized) == 1:
            resp = self._client.submit_job(
                circuit_qasm=serialized[0]["circuit"],
                shots=shots,
                name=serialized[0]["name"],
                device_id=self._device_id,
                allow_fallback=allow_fallback,
            )
            job_ids.append(str(resp.get("job_id") or resp.get("id")))
        else:
            # Chunk into batches of <= 100 circuits per POST /v1/jobs/batch call
            for start in range(0, len(serialized), _MAX_BATCH_SIZE):
                chunk = serialized[start : start + _MAX_BATCH_SIZE]
                b_resp = self._client.submit_batch(
                    jobs=chunk,
                    device_id=self._device_id,
                    allow_fallback=allow_fallback,
                )
                if batch_id is None and b_resp.get("batch_id"):
                    batch_id = str(b_resp["batch_id"])
                for item in (b_resp.get("results") or b_resp.get("jobs") or []):
                    jid = item.get("job_id") or item.get("id")
                    if jid:
                        job_ids.append(str(jid))

        return OjanvuJob(
            backend=self,
            job_ids=job_ids,
            client=self._client,
            circuit_metadata=circuit_metadata,
            shots=shots,
            memory=memory,
            batch_id=batch_id,
        )
