"""Qiskit JobV1 implementation for Ojanvu Quantum Cloud jobs."""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Tuple

from qiskit.providers import JobStatus, JobV1
from qiskit.result import Result
from qiskit.result.models import ExperimentResult, ExperimentResultData

from .client import VERIFY_BASE_URL, OjanvuAPIClient
from .exceptions import OjanvuJobError, OjanvuTimeoutError
from .qasm_utils import format_counts_for_qiskit


_STATUS_MAP: Dict[str, JobStatus] = {
    "PENDING": JobStatus.INITIALIZING,
    "QUEUED": JobStatus.QUEUED,
    "RUNNING": JobStatus.RUNNING,
    "COMPLETED": JobStatus.DONE,
    "FAILED": JobStatus.ERROR,
    "CANCELLED": JobStatus.CANCELLED,
}


class OjanvuJob(JobV1):
    """
    Represents one or more OpenQASM circuit executions submitted to Ojanvu Planck 2 Cloud.

    Supports single-circuit submissions (POST /v1/jobs) as well as multi-circuit
    batched runs (POST /v1/jobs/batch), returning a standard Qiskit Result compatible
    with Result.get_counts(), BackendSamplerV2, and BackendEstimatorV2.
    """

    def __init__(
        self,
        backend: Any,
        job_ids: List[str],
        client: OjanvuAPIClient,
        circuit_metadata: List[Dict[str, Any]],
        shots: int,
        memory: bool = False,
        batch_id: Optional[str] = None,
    ) -> None:
        primary_id = batch_id or (job_ids[0] if job_ids else "oj_job_unknown")
        super().__init__(backend=backend, job_id=primary_id)
        self._client = client
        self._job_ids = list(job_ids)
        self._circuit_metadata = list(circuit_metadata)
        self._shots = int(shots)
        self._memory = bool(memory)
        self._batch_id = batch_id
        self._cached_result: Optional[Result] = None
        self._raw_responses: List[Dict[str, Any]] = []

    @property
    def cloud_job_ids(self) -> List[str]:
        """List of individual Ojanvu Cloud job IDs (oj_job_*) in this submission."""
        return list(self._job_ids)

    @property
    def verify_urls(self) -> List[str]:
        """Public cryptographic receipt verification URLs for every job in this run."""
        return [f"{VERIFY_BASE_URL}{jid}" for jid in self._job_ids]

    def submit(self) -> None:
        """Jobs are submitted eagerly by OjanvuBackend.run()."""
        return None

    def status(self) -> JobStatus:
        """Query aggregate job status from Ojanvu Quantum Cloud."""
        if self._cached_result is not None:
            return JobStatus.DONE
        statuses: List[JobStatus] = []
        for jid in self._job_ids:
            data = self._client.get_job(jid)
            raw_s = str(data.get("status") or "QUEUED").upper()
            statuses.append(_STATUS_MAP.get(raw_s, JobStatus.RUNNING))

        if any(s == JobStatus.ERROR for s in statuses):
            return JobStatus.ERROR
        if any(s == JobStatus.CANCELLED for s in statuses):
            return JobStatus.CANCELLED
        if all(s == JobStatus.DONE for s in statuses):
            return JobStatus.DONE
        if any(s == JobStatus.RUNNING for s in statuses):
            return JobStatus.RUNNING
        return JobStatus.QUEUED

    def cancel(self) -> None:
        """Request cancellation of queued jobs on Ojanvu Quantum Cloud."""
        for jid in self._job_ids:
            self._client.cancel_job(jid)

    def result(
        self,
        timeout: Optional[float] = 300.0,
        wait: float = 1.0,
    ) -> Result:
        """
        Block until all hardware jobs complete and return a Qiskit Result.

        Args:
            timeout: Maximum seconds to wait before raising OjanvuTimeoutError.
            wait: Polling interval in seconds.
        """
        if self._cached_result is not None:
            return self._cached_result

        deadline = (time.monotonic() + float(timeout)) if timeout is not None else None
        poll_interval = max(0.25, float(wait))
        completed: Dict[str, Dict[str, Any]] = {}

        while len(completed) < len(self._job_ids):
            for jid in self._job_ids:
                if jid in completed:
                    continue
                data = self._client.get_job(jid)
                st = str(data.get("status") or "").upper()
                if st == "COMPLETED":
                    completed[jid] = data
                elif st in ("FAILED", "CANCELLED"):
                    err_msg = data.get("error") or f"Job {jid} ended with status {st}"
                    raise OjanvuJobError(f"Ojanvu Cloud job {jid} failed: {err_msg}")

            if len(completed) < len(self._job_ids):
                if deadline is not None and time.monotonic() >= deadline:
                    raise OjanvuTimeoutError(
                        f"Timed out after {timeout}s waiting for Ojanvu Cloud job(s): {self._job_ids}"
                    )
                time.sleep(poll_interval)

        self._raw_responses = [completed[jid] for jid in self._job_ids]
        exp_results: List[ExperimentResult] = []

        for jid, data, meta in zip(self._job_ids, self._raw_responses, self._circuit_metadata):
            num_clbits = int(meta["num_clbits"])
            creg_sizes = list(meta["creg_sizes"])
            creg_specs: List[Tuple[str, int]] = list(meta["creg_specs"])

            raw_counts = data.get("counts") or {}
            qiskit_counts = format_counts_for_qiskit(raw_counts, num_clbits, creg_sizes)

            # Qiskit ExperimentResultData accepts hex keys for counts & memory (required by BackendSamplerV2)
            hex_counts: Dict[str, int] = {}
            memory_shots: Optional[List[str]] = [] if self._memory else None
            for bstr, cnt in qiskit_counts.items():
                compact = bstr.replace(" ", "")
                hex_key = hex(int(compact, 2)) if compact else "0x0"
                hex_counts[hex_key] = hex_counts.get(hex_key, 0) + cnt
                if memory_shots is not None:
                    memory_shots.extend([hex_key] * cnt)

            exp_data = ExperimentResultData(
                counts=hex_counts,
                memory=memory_shots,
            )
            header = {
                "name": meta["name"],
                "n_qubits": int(meta["num_qubits"]),
                "memory_slots": num_clbits,
                "creg_sizes": [[cname, int(csz)] for cname, csz in creg_specs],
                "clbit_labels": [
                    [cname, bit_i]
                    for cname, csz in creg_specs
                    for bit_i in range(int(csz))
                ],
                "metadata": {
                    "ojanvu_job_id": jid,
                    "execution_mode": data.get("execution_mode"),
                    "execution_time_s": data.get("execution_time"),
                    "verify_url": f"{VERIFY_BASE_URL}{jid}",
                },
            }
            exp_results.append(
                ExperimentResult(
                    shots=int(data.get("shots") or self._shots),
                    success=True,
                    data=exp_data,
                    status="DONE",
                    header=header,
                    time_taken=float(data.get("execution_time") or 0.0),
                )
            )

        res = Result(
            backend_name=self._backend.name,
            backend_version=self._backend.backend_version,
            qobj_id=self.job_id(),
            job_id=self.job_id(),
            success=True,
            results=exp_results,
            status="COMPLETED",
        )
        self._cached_result = res
        return res
