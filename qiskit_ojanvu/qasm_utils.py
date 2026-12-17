"""OpenQASM 2.0 serialization and Qiskit count-formatting utilities."""

from __future__ import annotations

import re
from typing import Dict, List, Tuple

from qiskit import QuantumCircuit, qasm2


def circuit_to_qasm2(circuit: QuantumCircuit) -> Tuple[str, int, List[int]]:
    """
    Convert a Qiskit QuantumCircuit into canonical OpenQASM 2.0 compatible with
    Ojanvu Planck 2 Cloud.

    Returns:
        (qasm_str, num_clbits, creg_sizes)
    """
    if circuit.num_qubits < 1:
        raise ValueError("QuantumCircuit must contain at least 1 qubit.")

    qc = circuit
    # Ensure circuit has measurements; if none present, warn via explicit error
    has_measure = any(inst.operation.name == "measure" for inst in qc.data)
    if not has_measure:
        raise ValueError(
            "QuantumCircuit has no measurements. Add measure() or measure_all() "
            "before executing on OjanvuBackend."
        )

    raw_qasm = qasm2.dumps(qc)
    # Normalize Qiskit's lowercase 'u(' -> 'u3(' for strict OpenQASM 2.0 qelib1.inc compatibility
    normalized = re.sub(r"(?m)^(\s*)u\(", r"\1u3(", raw_qasm)
    creg_sizes = [creg.size for creg in qc.cregs]
    return normalized, qc.num_clbits, creg_sizes


def format_counts_for_qiskit(
    raw_counts: Dict[str, int],
    num_clbits: int,
    creg_sizes: List[int],
) -> Dict[str, int]:
    """
    Normalize Ojanvu MSB bitstrings into Qiskit's canonical classical-register
    count format (MSB-first, space-separated across multiple classical registers).
    """
    if not raw_counts:
        return {}

    formatted: Dict[str, int] = {}
    for bstr, count in raw_counts.items():
        cnt = int(count)
        if cnt <= 0:
            continue
        clean = str(bstr).replace(" ", "").strip()
        if num_clbits > 0:
            if len(clean) > num_clbits:
                # Truncate from MSB side if hardware returned full qreg width > num_clbits
                clean = clean[-num_clbits:]
            elif len(clean) < num_clbits:
                clean = clean.zfill(num_clbits)

        if len(creg_sizes) > 1 and sum(creg_sizes) == len(clean):
            # Qiskit orders classical registers right-to-left (creg[0] is rightmost)
            parts: List[str] = []
            cursor = len(clean)
            for sz in creg_sizes:
                parts.append(clean[cursor - sz : cursor])
                cursor -= sz
            key = " ".join(reversed(parts))
        else:
            key = clean

        formatted[key] = formatted.get(key, 0) + cnt
    return formatted
