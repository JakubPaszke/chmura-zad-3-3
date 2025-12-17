#!/usr/bin/env python3
"""
CLI dla lokalnych workerów computeC.

Używa modułu local_compute do uruchomienia wielu zakresów równolegle na
lokalnym komputerze.
"""

import argparse
from pathlib import Path

from dotenv import load_dotenv

from local_compute import (
    DEFAULT_BINARY,
    aggregate_local_results,
    build_local_chunks,
    run_local_chunks,
)


def parse_args():
    parser = argparse.ArgumentParser(
        description="Lokalni workerzy dla computeC (np. 10x100 wartości)."
    )
    parser.add_argument("--sigma", type=int, required=True, help="Aktualna wartość σ")
    parser.add_argument("--workers", type=int, default=10, help="Liczba lokalnych workerów")
    parser.add_argument("--chunk-size", type=int, default=100, help="Rozmiar pojedynczego chunku")
    parser.add_argument(
        "--start",
        type=int,
        default=1,
        help="Początek zakresu dla pierwszego workera (domyślnie 1)",
    )
    parser.add_argument(
        "--binary",
        type=Path,
        default=DEFAULT_BINARY,
        help="Ścieżka do binarki computeC",
    )
    return parser.parse_args()


def main():
    load_dotenv()
    args = parse_args()

    chunks = build_local_chunks(
        start=args.start,
        chunk_size=args.chunk_size,
        workers=args.workers,
        sigma=args.sigma,
        total_limit=10000,
    )

    if not chunks:
        print("⚠️  Brak chunków do obliczenia (sprawdź parametry).")
        return

    print("=" * 60)
    print(f"🧮 Lokalni workerzy: {args.workers} × {args.chunk_size} wartości")
    print(f"σ = {args.sigma}")
    print(f"Zakres łączny: {chunks[0].start}-{chunks[-1].end}")
    print("=" * 60)

    results = run_local_chunks(chunks, binary=args.binary)
    for result in sorted(results, key=lambda r: r.worker_id):
        span = result.end - result.start + 1
        if result.success:
            print(
                f"  ✅ Worker-{result.worker_id} ({result.start}-{result.end}, {span} wartości) "
                f"=> {result.value} | {result.elapsed:.2f}s"
            )
        else:
            print(
                f"  ❌ Worker-{result.worker_id} ({result.start}-{result.end}) "
                f"błąd: {result.error}"
            )

    total_ok = sum(1 for r in results if r.success)
    print(f"\n🎯 Sukces: {total_ok}/{len(results)}")
    print(f"🎯 Wynik lokalny (mod 999999937): {aggregate_local_results(results)}")


if __name__ == "__main__":
    main()
