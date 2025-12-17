#!/usr/bin/env python3
"""Helper functions for running computeC locally."""

from __future__ import annotations

import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

MOD = 999999937
DEFAULT_BINARY = Path(__file__).parent.parent / "zadania" / "computeC"


@dataclass
class LocalChunk:
    worker_id: int
    start: int
    end: int
    sigma: int

    @property
    def size(self) -> int:
        return self.end - self.start + 1


@dataclass
class LocalResult:
    worker_id: int
    start: int
    end: int
    value: int
    elapsed: float
    success: bool
    error: str = ""


def build_local_chunks(
    start: int,
    chunk_size: int,
    workers: int,
    sigma: int,
    total_limit: int,
) -> List[LocalChunk]:
    """Buduje listę chunków lokalnych (kolejne zakresy)."""
    if workers <= 0 or chunk_size <= 0:
        return []

    chunks: List[LocalChunk] = []
    current = start

    for worker_id in range(workers):
        end = min(current + chunk_size - 1, total_limit)
        if end < current:
            break
        chunks.append(LocalChunk(worker_id=worker_id, start=current, end=end, sigma=sigma))
        current = end + 1
        if current > total_limit:
            break

    return chunks


def run_local_chunk(chunk: LocalChunk, binary: Path) -> LocalResult:
    """Uruchamia pojedynczy chunk poprzez lokalne wywołanie computeC."""
    cmd = [str(binary), str(chunk.start), str(chunk.end), str(chunk.sigma)]
    start_time = time.time()

    try:
        completed = subprocess.run(
            cmd,
            check=True,
            capture_output=True,
            text=True,
        )
        elapsed = time.time() - start_time
        value = int(completed.stdout.strip())
        return LocalResult(
            worker_id=chunk.worker_id,
            start=chunk.start,
            end=chunk.end,
            value=value,
            elapsed=elapsed,
            success=True,
        )
    except subprocess.CalledProcessError as exc:
        return LocalResult(
            worker_id=chunk.worker_id,
            start=chunk.start,
            end=chunk.end,
            value=0,
            elapsed=time.time() - start_time,
            success=False,
            error=exc.stderr.strip(),
        )


def run_local_chunks(
    chunks: List[LocalChunk],
    binary: Optional[Path] = None,
    max_workers: Optional[int] = None,
) -> List[LocalResult]:
    """Równolegle uruchamia wszystkie lokalne chunki."""
    if not chunks:
        return []

    compute_binary = binary or DEFAULT_BINARY
    results: List[LocalResult] = []
    with ThreadPoolExecutor(max_workers=max_workers or len(chunks)) as executor:
        future_map = {
            executor.submit(run_local_chunk, chunk, compute_binary): chunk
            for chunk in chunks
        }

        for future in as_completed(future_map):
            results.append(future.result())

    return results


def aggregate_local_results(results: List[LocalResult]) -> int:
    total = 0
    for result in results:
        if result.success:
            total = (total + result.value) % MOD
    return total
