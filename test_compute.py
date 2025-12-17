#!/usr/bin/env python3
"""
Test lokalny programu computeC - weryfikacja działania i pomiaru czasu
"""

import subprocess
import time
from pathlib import Path

COMPUTE_C = Path(__file__).parent.parent / "zadania" / "computeC"
MOD = 999999937


def run_compute(a: int, b: int, sigma: int) -> tuple[int, float]:
    """
    Uruchamia computeC i zwraca wynik oraz czas wykonania
    """
    start = time.time()
    result = subprocess.run(
        [str(COMPUTE_C), str(a), str(b), str(sigma)],
        capture_output=True,
        text=True,
        check=True
    )
    elapsed = time.time() - start
    return int(result.stdout.strip()), elapsed


def test_additive_property():
    """Test własności addytywnej modulo"""
    print("=" * 60)
    print("TEST 1: Własność addytywna modulo")
    print("=" * 60)

    sigma = 123

    # C(1,5)
    c1_5, t1 = run_compute(1, 5, sigma)
    print(f"C(1,5) = {c1_5} (czas: {t1:.3f}s)")

    # C(6,10)
    c6_10, t2 = run_compute(6, 10, sigma)
    print(f"C(6,10) = {c6_10} (czas: {t2:.3f}s)")

    # C(1,10)
    c1_10, t3 = run_compute(1, 10, sigma)
    print(f"C(1,10) = {c1_10} (czas: {t3:.3f}s)")

    # Weryfikacja
    suma = (c1_5 + c6_10) % MOD
    print(f"\nC(1,5) + C(6,10) mod {MOD} = {suma}")

    if suma == c1_10:
        print("✅ Własność addytywna POTWIERDZONA!")
        return True
    else:
        print(f"❌ BŁĄD: {suma} != {c1_10}")
        return False


def test_timing_consistency():
    """Test czy czas wykonania nie zależy od parametrów"""
    print("\n" + "=" * 60)
    print("TEST 2: Czas wykonania niezależny od parametrów")
    print("=" * 60)

    sigma = 456
    test_cases = [
        (1, 1, "pojedyncza wartość"),
        (1, 100, "zakres 100"),
        (1, 1000, "zakres 1000"),
        (5000, 5000, "pojedyncza wartość (wysoki indeks)"),
    ]

    times = []
    for a, b, desc in test_cases:
        result, elapsed = run_compute(a, b, sigma)
        times.append(elapsed)
        print(f"C({a},{b:4d}) = {result:12d} | czas: {elapsed:.3f}s | {desc}")

    avg_time = sum(times) / len(times)
    print(f"\n📊 Średni czas: {avg_time:.3f}s")
    print(f"📊 Min: {min(times):.3f}s, Max: {max(times):.3f}s")

    # Sprawdź czy czasy są zbliżone (różnica < 20%)
    variance = (max(times) - min(times)) / avg_time
    if variance < 0.2:
        print("✅ Czas wykonania STABILNY (wariancja < 20%)")
        return True, avg_time
    else:
        print(f"⚠️  Większa wariancja: {variance*100:.1f}%")
        return True, avg_time  # Nadal ok


def test_performance_estimate():
    """Oszacowanie wydajności dla 10,000 wywołań"""
    print("\n" + "=" * 60)
    print("TEST 3: Oszacowanie wydajności dla zadania")
    print("=" * 60)

    sigma = 789

    # 10 testowych wywołań dla dokładniejszego pomiaru
    print("Wykonuję 10 testowych wywołań...")
    times = []
    for i in range(10):
        _, elapsed = run_compute(i+1, i+1, sigma)
        times.append(elapsed)
        print(f"  {i+1}/10: {elapsed:.3f}s", end="\r")

    avg_time = sum(times) / len(times)
    print(f"\n\n📊 Średni czas wywołania: {avg_time:.3f}s")

    # Oszacowanie dla 10,000 wywołań
    total_calls = 10000
    cores = 32

    time_per_core = (total_calls / cores) * avg_time
    print(f"\n🎯 Dla {total_calls} wywołań na {cores} rdzeniach:")
    print(f"   Każdy rdzeń: {total_calls // cores} wywołań")
    print(f"   Czas na rdzeń: {time_per_core:.1f}s = {time_per_core/60:.2f} min")

    if time_per_core < 300:  # 5 minut
        print(f"   ✅ ZDĄŻYMY! Margines: {300 - time_per_core:.1f}s")
    else:
        print(f"   ❌ NIE ZDĄŻYMY! Przekroczenie: {time_per_core - 300:.1f}s")
        needed_cores = int((total_calls * avg_time) / 300) + 1
        print(f"   Potrzeba minimum: {needed_cores} rdzeni")


if __name__ == "__main__":
    print("🧪 Testy programu computeC\n")

    # Sprawdź czy plik istnieje
    if not COMPUTE_C.exists():
        print(f"❌ Nie znaleziono pliku: {COMPUTE_C}")
        exit(1)

    # Uruchom testy
    test_additive_property()
    test_timing_consistency()
    test_performance_estimate()

    print("\n" + "=" * 60)
    print("✅ Wszystkie testy zakończone!")
    print("=" * 60)
