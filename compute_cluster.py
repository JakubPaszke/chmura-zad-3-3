#!/usr/bin/env python3
"""
Distributed compute cluster for solving C_sigma(1, 10000)
Using Hetzner Cloud VMs in parallel
"""

import os
import time
from pathlib import Path
from typing import List, Tuple, Optional
from dataclasses import dataclass
from concurrent.futures import ThreadPoolExecutor, as_completed

from dotenv import load_dotenv
from hcloud import Client
from hcloud.images.domain import Image
from hcloud.server_types.domain import ServerType
from hcloud.locations.domain import Location
from hcloud.servers.domain import Server
import paramiko
import json
import requests

from local_compute import (
    DEFAULT_BINARY as LOCAL_COMPUTE_BINARY,
    aggregate_local_results,
    build_local_chunks,
    run_local_chunks,
    LocalChunk,
)


# Constants
MOD = 999999937
TOTAL_RANGE = 10000
COMPUTE_BINARY = Path(__file__).parent.parent / "zadania" / "computeC"


@dataclass
class WorkChunk:
    """Reprezentuje fragment pracy do wykonania"""
    worker_id: int
    start: int
    end: int
    sigma: int

    def __repr__(self):
        return f"Worker-{self.worker_id}: C({self.start}, {self.end}, {self.sigma})"


@dataclass
class WorkResult:
    """Wynik obliczenia"""
    worker_id: int
    start: int
    end: int
    result: int
    elapsed_time: float
    success: bool
    error: str = ""


class ComputeCluster:
    """Zarządza klastrem obliczeniowym w Hetzner Cloud"""

    def __init__(self, api_token: str, label: str, ssh_key_path: str = None, existing_key_name: Optional[str] = None):
        self.client = Client(token=api_token)
        self.label = label
        self.ssh_key_path = ssh_key_path or str(Path.home() / ".ssh" / "id_ed25519")
        self.ssh_key_name = existing_key_name
        self.reuse_existing_key = existing_key_name is not None
        self.ssh_key = None
        self.servers: List[Server] = []

    def setup_ssh_key(self, public_key_content: Optional[str]):
        """Dodaje klucz SSH do projektu"""
        key_name = self.ssh_key_name or f"{self.label}-compute-key"
        existing = self.client.ssh_keys.get_by_name(key_name)

        # Jeśli poproszono o użycie istniejącego klucza, nie twórz nowego
        if self.reuse_existing_key:
            if existing:
                self.ssh_key = existing
                print(f"🔑 Używam istniejącego klucza SSH: {key_name}")
                return
            raise ValueError(f"Nie znaleziono klucza SSH o nazwie {key_name}")

        # Usuń stary klucz jeśli istnieje
        if existing:
            existing.delete()
            print(f"🗑️  Usunięto stary klucz SSH: {key_name}")

        # Dodaj nowy
        if not public_key_content:
            raise ValueError("Brak klucza publicznego do utworzenia wpisu SSH")

        self.ssh_key = self.client.ssh_keys.create(
            name=key_name,
            public_key=public_key_content
        )
        print(f"🔑 Dodano klucz SSH: {key_name}")

    def create_servers(self, count: int, server_type: str = "cx22", location: str = "hel1"):
        """Tworzy maszyny wirtualne"""
        print(f"\n🚀 Tworzenie {count} maszyn wirtualnych...")

        futures = []
        with ThreadPoolExecutor(max_workers=10) as executor:
            for i in range(count):
                future = executor.submit(
                    self._create_single_server,
                    i,
                    server_type,
                    location
                )
                futures.append(future)

            # Zbierz wyniki
            for future in as_completed(futures):
                server = future.result()
                if server:
                    self.servers.append(server)

        print(f"✅ Utworzono {len(self.servers)} maszyn wirtualnych")
        return self.servers

    def _create_single_server(self, index: int, server_type: str, location: str):
        """Tworzy pojedynczą maszynę"""
        name = f"{self.label}-compute-{index}"

        try:
            response = self.client.servers.create(
                name=name,
                server_type=ServerType(server_type),
                image=Image(name="ubuntu-24.04"),
                ssh_keys=[self.ssh_key],
                location=Location(location),
                labels={"creator": self.label, "purpose": "compute"}
            )

            # Poczekaj na gotowość
            response.action.wait_until_finished()
            server = self.client.servers.get_by_name(name)

            print(f"  ✅ {name}: {server.public_net.ipv4.ip}")
            return server

        except Exception as e:
            print(f"  ❌ Błąd tworzenia {name}: {e}")
            return None

    def wait_for_ssh(self, timeout: int = 120):
        """Czeka aż SSH będzie dostępne na wszystkich maszynach"""
        print(f"\n⏳ Czekam na dostępność SSH (timeout: {timeout}s)...")

        start_time = time.time()
        ready = set()

        while len(ready) < len(self.servers) and (time.time() - start_time) < timeout:
            for server in self.servers:
                if server.name in ready:
                    continue

                try:
                    ssh = paramiko.SSHClient()
                    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
                    ssh.connect(
                        server.public_net.ipv4.ip,
                        username='root',
                        key_filename=self.ssh_key_path,
                        timeout=5,
                        banner_timeout=5,
                        auth_timeout=5
                    )
                    ssh.close()
                    ready.add(server.name)
                    print(f"  ✅ SSH ready: {server.name}")
                except:
                    pass

            time.sleep(2)

        if len(ready) == len(self.servers):
            print(f"✅ Wszystkie serwery gotowe!")
            return True
        else:
            print(f"⚠️  Timeout! Gotowe: {len(ready)}/{len(self.servers)}")
            return False

    def upload_binary(self):
        """Kopiuje plik binarny computeC na wszystkie maszyny"""
        print(f"\n📤 Kopiowanie computeC na maszyny...")

        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = []
            for server in self.servers:
                future = executor.submit(self._upload_to_server, server)
                futures.append(future)

            success_count = sum(1 for f in as_completed(futures) if f.result())

        print(f"✅ Skopiowano na {success_count}/{len(self.servers)} maszyn")
        return success_count == len(self.servers)

    def _upload_to_server(self, server: Server) -> bool:
        """Kopiuje plik na pojedynczą maszynę"""
        try:
            ssh = paramiko.SSHClient()
            ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            ssh.connect(
                server.public_net.ipv4.ip,
                username='root',
                key_filename=self.ssh_key_path,
                timeout=10
            )

            # Kopiuj plik
            sftp = ssh.open_sftp()
            sftp.put(str(COMPUTE_BINARY), '/root/computeC')
            sftp.chmod('/root/computeC', 0o755)
            sftp.close()
            ssh.close()

            print(f"  ✅ {server.name}")
            return True

        except Exception as e:
            print(f"  ❌ {server.name}: {e}")
            return False

    def execute_work(self, chunks: List[WorkChunk]) -> List[WorkResult]:
        """Wykonuje obliczenia równolegle na wszystkich maszynach"""
        print(f"\n🔥 Rozpoczynam obliczenia ({len(chunks)} zadań)...")

        results = []
        with ThreadPoolExecutor(max_workers=len(chunks)) as executor:
            futures = {}

            for i, chunk in enumerate(chunks):
                server = self.servers[i % len(self.servers)]
                print(f"  ▶️  Worker-{chunk.worker_id} -> {server.name} ({server.public_net.ipv4.ip}) zakres {chunk.start}-{chunk.end}")
                future = executor.submit(self._execute_chunk, server, chunk)
                futures[future] = chunk

            # Zbierz wyniki
            for future in as_completed(futures):
                result = future.result()
                results.append(result)

                if result.success:
                    print(f"  ✅ Worker-{result.worker_id}: {result.result} ({result.elapsed_time:.1f}s)")
                else:
                    print(f"  ❌ Worker-{result.worker_id}: {result.error}")

        return results

    def _execute_chunk(self, server: Server, chunk: WorkChunk) -> WorkResult:
        """Wykonuje obliczenie na pojedynczej maszynie"""
        try:
            ssh = paramiko.SSHClient()
            ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            ssh.connect(
                server.public_net.ipv4.ip,
                username='root',
                key_filename=self.ssh_key_path,
                timeout=10
            )

            # Wykonaj computeC
            cmd = f"./computeC {chunk.start} {chunk.end} {chunk.sigma}"
            start_time = time.time()
            print(f"     ⏱️  Worker-{chunk.worker_id} startuje polecenie: {cmd}")

            stdin, stdout, stderr = ssh.exec_command(cmd)
            output = stdout.read().decode().strip()
            error = stderr.read().decode().strip()
            elapsed = time.time() - start_time

            ssh.close()

            if error:
                return WorkResult(
                    worker_id=chunk.worker_id,
                    start=chunk.start,
                    end=chunk.end,
                    result=0,
                    elapsed_time=elapsed,
                    success=False,
                    error=error
                )

            result = int(output)
            return WorkResult(
                worker_id=chunk.worker_id,
                start=chunk.start,
                end=chunk.end,
                result=result,
                elapsed_time=elapsed,
                success=True
            )

        except Exception as e:
            return WorkResult(
                worker_id=chunk.worker_id,
                start=chunk.start,
                end=chunk.end,
                result=0,
                elapsed_time=0,
                success=False,
                error=str(e)
            )

    def cleanup(self):
        """Usuwa wszystkie utworzone zasoby"""
        print(f"\n🧹 Czyszczenie zasobów...")

        # Usuń serwery
        for server in self.servers:
            try:
                server.delete()
                print(f"  🗑️  Usunięto: {server.name}")
            except Exception as e:
                print(f"  ❌ Błąd usuwania {server.name}: {e}")

        # Usuń klucz SSH jeśli został utworzony przez skrypt
        if self.ssh_key and not self.reuse_existing_key:
            try:
                self.ssh_key.delete()
                print(f"  🗑️  Usunięto klucz SSH")
            except:
                pass

        print("✅ Cleanup zakończony")


def split_range(total: int, num_workers: int) -> List[Tuple[int, int]]:
    """
    Dzieli zakres [1, total] na num_workers równych części

    Returns:
        Lista tupli (start, end) dla każdego workera
    """
    chunk_size = total // num_workers
    remainder = total % num_workers

    ranges = []
    current = 1

    for i in range(num_workers):
        # Pierwsze 'remainder' chunków dostają +1 element
        size = chunk_size + (1 if i < remainder else 0)
        start = current
        end = current + size - 1
        ranges.append((start, end))
        current = end + 1

    return ranges


def aggregate_results(results: List[WorkResult]) -> int:
    """Agreguje wyniki z wszystkich workerów"""
    total = 0
    for result in results:
        if result.success:
            total = (total + result.result) % MOD
    return total


def normalize_exclusions(total: int, excluded: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
    """Normalizuje listę zakresów do wykluczenia."""
    merged: List[Tuple[int, int]] = []
    for start, end in sorted(excluded):
        start = max(1, min(start, total))
        end = max(1, min(end, total))
        if start > end:
            continue
        if not merged:
            merged.append((start, end))
            continue
        last_start, last_end = merged[-1]
        if start <= last_end + 1:
            merged[-1] = (last_start, max(last_end, end))
        else:
            merged.append((start, end))
    return merged


def complement_segments(total: int, excluded: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
    """Zwraca zakresy pokrywające [1,total] poza wykluczonymi."""
    segments: List[Tuple[int, int]] = []
    current = 1
    for start, end in excluded:
        if start > current:
            segments.append((current, start - 1))
        current = max(current, end + 1)
    if current <= total:
        segments.append((current, total))
    return segments


def build_remote_chunks(total: int, num_workers: int, excluded: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
    """Buduje zakresy dla workerów w chmurze z pominięciem wykluczeń."""
    normalized = normalize_exclusions(total, excluded)
    segments = complement_segments(total, normalized)

    remaining = sum(end - start + 1 for start, end in segments)
    if remaining <= 0 or num_workers <= 0:
        return []

    effective_workers = min(num_workers, remaining)
    sizes = [
        rng_end - rng_start + 1
        for rng_start, rng_end in split_range(remaining, effective_workers)
    ]

    ranges: List[Tuple[int, int]] = []
    seg_index = 0
    seg_start, seg_end = segments[seg_index]
    cursor = seg_start

    for size in sizes:
        if size <= 0:
            continue
        start = cursor
        remaining_in_chunk = size

        while remaining_in_chunk > 0:
            capacity = seg_end - cursor + 1
            take = min(remaining_in_chunk, capacity)
            cursor += take
            remaining_in_chunk -= take

            if remaining_in_chunk > 0:
                seg_index += 1
                if seg_index >= len(segments):
                    raise RuntimeError("Brak segmentów przy przydziale zakresów zdalnych")
                seg_start, seg_end = segments[seg_index]
                cursor = seg_start

        end = cursor - 1
        ranges.append((start, end))

    return ranges


def fetch_sigma(api_base: str, student_index: str, verify_ssl: bool = True) -> int:
    """Pobiera wartość sigma z API prowadzącego"""
    url = f"{api_base}/{student_index}"
    print(f"\n🌐 Pobieram σ z {url} ...")
    response = requests.get(url, timeout=10, verify=verify_ssl)
    response.raise_for_status()
    body = response.text.strip()

    try:
        data = json.loads(body)
        if isinstance(data, dict) and "sigma" in data:
            sigma = int(data["sigma"])
        else:
            raise ValueError("Brak klucza 'sigma' w odpowiedzi JSON")
    except json.JSONDecodeError:
        sigma = int(body)

    print(f"✅ Otrzymano σ = {sigma}")
    return sigma


def submit_result(api_base: str, student_index: str, result: int, verify_ssl: bool = True) -> bool:
    """Przesyła wynik końcowy do API sprawdzającego"""
    url = f"{api_base}/{student_index}/{result}"
    print(f"\n🌐 Wysyłam wynik na {url} ...")
    response = requests.post(url, timeout=10, verify=verify_ssl)
    if response.ok:
        print(f"✅ Serwer zaakceptował wynik: {response.text.strip()}")
        return True

    print(f"❌ Błąd wysyłania: {response.status_code} {response.text}")
    return False


def main():
    """Główna funkcja programu"""
    load_dotenv()

    # Konfiguracja
    api_token = os.getenv("HETZNER_API_TOKEN")
    label = os.getenv("LABEL", "test")
    ssh_public_key = os.getenv("SSH_PUBLIC_KEY")
    existing_key_name = os.getenv("SSH_KEY_NAME")
    server_type = os.getenv("SERVER_TYPE", "cx22")
    location = os.getenv("LOCATION", "hel1")
    student_index = os.getenv("PZC_INDEX")
    sigma_api_base = os.getenv("PZC_API_BASE", "https://bikol.vm.wmi.amu.edu.pl/pzc/Z3.3")
    num_workers = int(os.getenv("NUM_WORKERS", "2"))
    verify_ssl = os.getenv("PZC_VERIFY_SSL", "true").lower() not in {"false", "0", "no"}
    local_workers = int(os.getenv("LOCAL_WORKERS", "0"))
    local_chunk_size = int(os.getenv("LOCAL_CHUNK_SIZE", "0"))
    local_range_start = int(os.getenv("LOCAL_RANGE_START", "1"))
    local_binary = Path(os.getenv("LOCAL_BINARY", str(LOCAL_COMPUTE_BINARY)))

    if not api_token:
        print("❌ Brak HETZNER_API_TOKEN w pliku .env")
        return

    if not ssh_public_key and not existing_key_name:
        print("❌ Brak SSH_PUBLIC_KEY lub SSH_KEY_NAME w pliku .env")
        return

    if not student_index:
        print("❌ Brak PZC_INDEX w pliku .env (np. numer indeksu)")
        return

    print("=" * 60)
    print("🚀 Distributed Compute Cluster")
    print("=" * 60)
    print(f"Workers: {num_workers}")
    print(f"Server type: {server_type}")
    print("=" * 60)
    if not verify_ssl:
        print("⚠️  PZC_VERIFY_SSL=false — weryfikacja certyfikatu HTTPS zostanie pominięta")

    # Utwórz klaster
    cluster = ComputeCluster(api_token, label, existing_key_name=existing_key_name)

    sigma = None

    try:
        # Setup
        cluster.setup_ssh_key(ssh_public_key)
        cluster.create_servers(num_workers, server_type, location)
        cluster.wait_for_ssh()
        cluster.upload_binary()

        # Pobierz sigma dopiero gdy zasoby są gotowe
        try:
            sigma = fetch_sigma(sigma_api_base, student_index, verify_ssl=verify_ssl)
        except Exception as exc:
            print(f"❌ Nie udało się pobrać wartości σ: {exc}")
            return

        print(f"\n🎯 Zadanie: C_{sigma}(1, {TOTAL_RANGE}) — start obliczeń")

        # Przygotuj lokalne chunki
        local_chunks: List[LocalChunk] = []
        excluded_ranges: List[Tuple[int, int]] = []
        if local_workers > 0 and local_chunk_size > 0:
            local_chunks = build_local_chunks(
                start=local_range_start,
                chunk_size=local_chunk_size,
                workers=local_workers,
                sigma=sigma,
                total_limit=TOTAL_RANGE,
            )
            if local_chunks:
                excluded_ranges.append((local_chunks[0].start, local_chunks[-1].end))
                print(
                    f"\n🧮 Zaplanowano lokalnie: {len(local_chunks)} chunków, zakres "
                    f"{local_chunks[0].start}-{local_chunks[-1].end}"
                )

        # Podziel pracę w chmurze (z uwzględnieniem lokalnych zakresów)
        remote_ranges = build_remote_chunks(TOTAL_RANGE, num_workers, excluded_ranges)
        remote_chunks = [
            WorkChunk(worker_id=i, start=start, end=end, sigma=sigma)
            for i, (start, end) in enumerate(remote_ranges)
        ]

        if remote_chunks:
            print("\n📋 Podział pracy (chmura):")
            for chunk in remote_chunks:
                size = chunk.end - chunk.start + 1
                print(f"  {chunk} ({size} wartości)")

        if local_chunks:
            print("\n📋 Podział pracy (lokalnie):")
            for chunk in local_chunks:
                size = chunk.end - chunk.start + 1
                print(f"  Worker-L{chunk.worker_id}: C({chunk.start}, {chunk.end}, {chunk.sigma}) ({size} wartości)")

        # Wykonaj obliczenia równolegle (chmura + lokalnie)
        remote_results: List[WorkResult] = []
        local_results = []

        start_time = time.time()
        with ThreadPoolExecutor(max_workers=(1 + int(bool(local_chunks)))) as executor:
            future_map = {}
            if remote_chunks:
                future_map[executor.submit(cluster.execute_work, remote_chunks)] = "remote"
            if local_chunks:
                future_map[executor.submit(run_local_chunks, local_chunks, local_binary)] = "local"

            if future_map:
                for future in as_completed(future_map):
                    target = future_map[future]
                    if target == "remote":
                        remote_results = future.result()
                    else:
                        local_results = future.result()
        total_time = time.time() - start_time

        # Log lokalnych wyników
        if local_results:
            for result in sorted(local_results, key=lambda r: r.worker_id):
                span = result.end - result.start + 1
                if result.success:
                    print(
                        f"  ✅ Worker-L{result.worker_id}: ({result.start}-{result.end}, {span} wartości)"
                        f" -> {result.value} ({result.elapsed:.1f}s)"
                    )
                else:
                    print(f"  ❌ Worker-L{result.worker_id}: {result.error}")

        # Agreguj wyniki
        print("\n" + "=" * 60)
        print("📊 Wyniki:")
        print("=" * 60)

        remote_success = sum(1 for r in remote_results if r.success)
        local_success = sum(1 for r in local_results if r.success)
        remote_total = aggregate_results(remote_results)
        local_total = aggregate_local_results(local_results)
        final_result = (remote_total + local_total) % MOD

        if remote_results:
            print(f"Chmura: {remote_success}/{len(remote_results)} workerów OK")
        if local_results:
            print(f"Lokalnie: {local_success}/{len(local_results)} workerów OK")
        print(f"Całkowity czas: {total_time:.1f}s")
        print(f"\n🎯 C_{sigma}(1, {TOTAL_RANGE}) = {final_result}")

        # Wyślij wynik na API
        try:
            submit_result(sigma_api_base, student_index, final_result, verify_ssl=verify_ssl)
        except Exception as exc:
            print(f"❌ Nie udało się wysłać wyniku: {exc}")

    finally:
        # Cleanup
        cluster.cleanup()


if __name__ == "__main__":
    main()
