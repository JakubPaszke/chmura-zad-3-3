# Zadanie 3.3 - Distributed Computing

Rozwiązanie zadania obliczeniowego `C_σ(1, 10000)` z wykorzystaniem rozproszonego klastra w Hetzner Cloud.

## 🎯 Cel

Policzyć wartość:
```
C_σ(1, 10000) = Σ f(i) mod 999999937  (dla i od 1 do 10000)
```

w czasie **< 5 minut** dla zadanej wartości `σ`.

## 🏗️ Architektura - Rozwiązanie Hybrydowe

Zadanie rozwiązano przy użyciu **hybrydy obliczeniowej**: połączenia lokalnych workerów (na PC/WSL) oraz maszyn w chmurze Hetzner.

```
Control Node (laptop)
    │
    ├─→ Fetch σ from API
    ├─→ Create 19 VMs in Hetzner (limit projektu)
    ├─→ Upload computeC binary na VM
    ├─→ Split work:
    │    ├─→ Zakresy lokalne: 1-2000 (20 workerów lokalnych)
    │    └─→ Zakresy zdalne: 2001-10000 (19 VMs)
    ├─→ Execute in parallel:
    │    ├─→ Local: 20 workerów na lokalnym PC/WSL
    │    └─→ Remote: 19 VMs w chmurze Hetzner
    ├─→ Aggregate results (local + remote)
    └─→ Submit answer to API
```

### Podział Pracy

**Finalny deployment** (284.8s, ✅ VALIDATED):
- **Lokalne workersy**: 20 workerów × 100 wartości = zakres 1-2000
- **Hetzner Cloud**: 19 VMs × ~421 wartości = zakres 2001-10000
- **Całkowity czas**: 284.8s (< 300s limit ✅)

**Dlaczego hybrydowe rozwiązanie?**
- Limit projektu Hetzner: 19 VM
- Samych 19 VM nie wystarczy na < 5 minut
- Dodanie lokalnych workerów (PC/WSL) uzupełnia moc obliczeniową
- Równoległe wykonanie: chmura + lokalnie jednocześnie

## 📦 Instalacja

```bash
cd zadanie_3_3

# Zainstaluj zależności
pip install -r requirements.txt

# Skonfiguruj environment
cp .env.example .env
# Edytuj .env i dodaj swoje dane
```

## ⚙️ Konfiguracja

Plik `.env`:
```bash
HETZNER_API_TOKEN=your_hetzner_token
LABEL=your_name
SSH_PUBLIC_KEY=ssh-ed25519 AAAA... your@email.com
# SSH_KEY_NAME=jakpas-pzc-pc        # użyj jeśli chcesz skorzystać z istniejącego klucza w Hetzner
PZC_INDEX=s12345
# PZC_API_BASE=https://bikol.vm.wmi.amu.edu.pl/pzc/Z3.3
PZC_VERIFY_SSL=true
BENCHMARK_SERVERS=1
BENCHMARK_SIGMA=123
LOCAL_WORKERS=0
LOCAL_CHUNK_SIZE=100
LOCAL_RANGE_START=1
# LOCAL_BINARY=/path/to/computeC
NUM_WORKERS=2
SERVER_TYPE=cx22
LOCATION=hel1
```

Jeśli projekt Hetznera ma już dodany wpis klucza SSH, ustaw `SSH_KEY_NAME` i możesz pominąć `SSH_PUBLIC_KEY`. W przeciwnym razie zostaw `SSH_KEY_NAME` zakomentowane, a skrypt sam doda/usunie wpis w trakcie działania.

Zmienne `PZC_INDEX` i `PZC_API_BASE` służą do komunikacji z API prowadzącego. `PZC_VERIFY_SSL` kontroluje weryfikację certyfikatu HTTPS (zmieniaj na `false` tylko jeśli serwer ma przeterminowany certyfikat). `LOCAL_*` pozwalają włączyć hybrydowy tryb (część zakresu liczona lokalnie). `NUM_WORKERS` określa ile maszyn tworzymy (np. 19 zgodnie z limitem projektu).

## 🧪 Użycie

### Test lokalny programu computeC
```bash
python3 test_compute.py
```

Testuje wydajność `computeC` lokalnie dla różnych rozmiarów zakresów.

### Rozwiązanie produkcyjne - HYBRYDOWE (✅ ZALICZONE)

Skonfiguruj `.env` dla rozwiązania hybrydowego:

```bash
# W pliku .env:
NUM_WORKERS=19              # Maksimum VM w projekcie Hetzner
LOCAL_WORKERS=20            # Liczba workerów lokalnych
LOCAL_CHUNK_SIZE=100        # Każdy lokalny worker liczy 100 wartości
LOCAL_RANGE_START=1         # Start zakresu lokalnego (1-2000)
```

**Uruchom rozwiązanie:**
```bash
python3 compute_cluster.py
```

Skrypt automatycznie:
1. Tworzy 19 VM w Hetzner Cloud
2. Startuje 20 lokalnych workerów na Twoim PC/WSL
3. Dzieli pracę:
   - Lokalnie: zakres 1-2000 (20 workerów × 100 = 2000)
   - Zdalnie: zakres 2001-10000 (19 VM × ~421 = 8000)
4. Wykonuje równolegle (local + remote)
5. Agreguje wyniki (suma mod 999999937)
6. Wysyła do API

**Wynik finalny:** ✅ **VALIDATED** w 284.8s

### Tylko chmura (bez lokalnych workerów)

Jeśli chcesz używać tylko VM w chmurze:

```bash
# W pliku .env:
NUM_WORKERS=32              # Dowolna liczba
LOCAL_WORKERS=0             # Wyłącz lokalne
```

⚠️ Uwaga: Z limitem 19 VM w projekcie Hetzner, samych VM nie wystarczy na < 5 minut!

### Pomiar prędkości pojedynczej VM
```bash
python3 remote_benchmark.py
```

Tworzy `BENCHMARK_SERVERS` maszyn i mierzy czasy wykonania dla różnych zakresów.

### Awaryjne czyszczenie zasobów
```bash
python3 cleanup_cluster.py
```

Usuwa wszystkie serwery z etykietą `creator=<LABEL>` oraz tymczasowy klucz SSH.

## 📊 Wydajność

### Testy lokalne (pojedyncza VM/PC)
- `computeC(1, 1)`: ~0.37s (jedna wartość)
- `computeC(1, 100)`: ~38.9s (zakres 100)
- `computeC(1, 1000)`: ~399.2s (zakres 1000)

### Finalny deployment (HYBRYDOWY)
- **19 VM (Hetzner Cloud)** + **20 workerów lokalnych (WSL)**
- Podział:
  - Lokalnie: 20 × 100 wartości = 2000 wartości (zakres 1-2000)
  - Zdalnie: 19 VM × ~421 wartości = 8000 wartości (zakres 2001-10000)
- **Całkowity czas: 284.8s** ✅
- **Status: VALIDATED** przez API ✅
- Margines bezpieczeństwa: ~15s do limitu 300s

### Kluczowe odkrycie
Program `computeC` przyjmuje **zakresy** (start, end), nie pojedyncze wartości!
- `computeC 1 100 σ` oblicza **sumę dla zakresu 1-100**, nie tylko wartość 100
- To pozwoliło zredukować liczbę wywołań z 10,000 do ~40 (19 VM + 20 lokalnych)

## 🔧 Szczegóły techniczne

### Podział pracy (hybrydowy)

**Lokalne workersy (PC/WSL):**
```python
# 20 workerów × 100 wartości każdy = 2000 wartości
Local-0: C(1, 100, σ)
Local-1: C(101, 200, σ)
...
Local-19: C(1901, 2000, σ)
```

**Zdalne VM (Hetzner Cloud):**
```python
# 19 VM × ~421 wartości każda = 8000 wartości
Remote-0: C(2001, 2421, σ)
Remote-1: C(2422, 2842, σ)
...
Remote-18: C(9580, 10000, σ)
```

### Algorytm podziału

1. **Wykluczenie lokalnych zakresów:**
   - Jeśli `LOCAL_WORKERS > 0`, zakresy lokalne (np. 1-2000) są wykluczane

2. **Podział zdalny:**
   - Funkcja `build_remote_chunks()` dzieli pozostały zakres (2001-10000)
   - Równe chunki dla każdej VM

3. **Równoległe wykonanie:**
   - `ThreadPoolExecutor` startuje jednocześnie:
     - Task 1: `cluster.execute_work()` - zdalne VM
     - Task 2: `run_local_chunks()` - lokalne workersy

4. **Agregacja wyników:**
```python
remote_total = aggregate_results(remote_results)  # Suma wyników z VM
local_total = aggregate_local_results(local_results)  # Suma wyników lokalnych
final = (remote_total + local_total) % 999999937
```

## 📁 Struktura plików

```
zadanie_3_3/
├── README.md                # Dokumentacja (ten plik)
├── requirements.txt         # Zależności Python (hcloud, paramiko, requests, etc.)
├── .env.example            # Przykład konfiguracji
├── .env                    # Twoja konfiguracja (nie commituj!)
├── compute_cluster.py      # Główny skrypt orchestracji (hybrydowy)
├── local_compute.py        # Moduł do lokalnych obliczeń
├── test_compute.py         # Testy wydajności computeC
├── remote_benchmark.py     # Benchmark pojedynczej VM
└── cleanup_cluster.py      # Awaryjne czyszczenie zasobów Hetzner
```

## 🐛 Troubleshooting

### Problem: SSH timeout podczas `wait_for_ssh()`
**Rozwiązanie**:
- VM mogą potrzebować więcej czasu na start
- Zwiększ timeout lub poczekaj 1-2 minuty
- Sprawdź czy VM się utworzyły w panelu Hetzner

### Problem: VM creation failed / Resource limit exceeded
**Rozwiązanie**:
- Sprawdź limity w projekcie Hetzner (Resources → Limits)
- Zmniejsz `NUM_WORKERS` do dostępnego limitu (np. 19)
- Użyj innej lokalizacji: `LOCATION=nbg1` lub `fsn1`
- Włącz lokalne workersy, aby uzupełnić moc obliczeniową

### Problem: Przekroczenie 5 minut (< 300s)
**Rozwiązanie - HYBRYDOWE**:
- ✅ Włącz lokalne workersy: `LOCAL_WORKERS=20`
- ✅ Ustaw chunk size: `LOCAL_CHUNK_SIZE=100`
- To doda moc Twojego PC/WSL do chmury

**Alternatywy**:
- Użyj szybszych VM: `SERVER_TYPE=cpx31` (4 vCPU, 8GB RAM)
- Dodaj komputery z WMI (uruchom `local_compute.py` na wielu maszynach)

### Problem: Lokalne workersy zbyt wolne (WSL)
**Rozwiązanie**:
- WSL2 ma dobrą wydajność dla obliczeń CPU
- Jeśli WSL jest wolny, zmniejsz `LOCAL_WORKERS` lub `LOCAL_CHUNK_SIZE`
- Możesz też uruchomić na native Windows/Linux

## ✅ Status Projektu

- [x] Testy lokalne computeC - odkrycie zachowania zakresowego
- [x] Skrypt podziału zakresu z wykluczeniami
- [x] PoC z 2 VMs - proof of concept
- [x] Integracja z API (GET σ, POST result)
- [x] Implementacja lokalnych workerów (hybrid mode)
- [x] Pełne rozwiązanie: 19 VM + 20 lokalnych workerów
- [x] **VALIDATED przez API w 284.8s** ✅
- [x] Automatyczne czyszczenie zasobów
- [x] Dokumentacja kompletna

**Dodatkowe usprawnienia (opcjonalne):**
- [ ] Monitoring w czasie rzeczywistym (progress bar)
- [ ] Retry logic dla failed workers
- [ ] Cost tracking i optimization
- [ ] Dashboard z metrykami

## 📚 Dokumentacja

- [Hetzner Cloud API](https://docs.hetzner.cloud/)
- [Python hcloud](https://github.com/hetznercloud/hcloud-python)
- [Paramiko SSH](http://www.paramiko.org/)

---

## 💡 Kluczowe Wnioski

1. **Hybrydowe rozwiązanie** (chmura + lokalnie) pozwala obejść limity zasobów w chmurze
2. **Empiryczne testowanie** (`test_compute.py`) ujawniło zachowanie zakresowe programu `computeC`
3. **Równoległe wykonanie** (ThreadPoolExecutor) maksymalizuje wykorzystanie zasobów
4. **Modular arithmetic** - agregacja wyników `mod 999999937` zapobiega overflow
5. **Infrastructure as Code** - automatyzacja całego cyklu (create → compute → cleanup)

**Wynik**: ✅ Zadanie zaliczone w **284.8s** (4 punkty)

---
