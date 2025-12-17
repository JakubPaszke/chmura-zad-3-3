#!/usr/bin/env python3
"""
Remote benchmark helper for computeC on Hetzner VMs.
Creates a small pool of servers, uploads computeC and measures execution
time for sample ranges (1, 10, 100 values) to estimate per-node throughput.
"""

import os
import time
from typing import List, Tuple

from dotenv import load_dotenv

from compute_cluster import ComputeCluster, WorkChunk


SAMPLE_RANGES: List[Tuple[int, int]] = [
    (1, 1),
    (1, 10),
    (1, 100),
]


def main():
    load_dotenv()

    api_token = os.getenv("HETZNER_API_TOKEN")
    label = os.getenv("LABEL", "benchmark")
    ssh_public_key = os.getenv("SSH_PUBLIC_KEY")
    existing_key_name = os.getenv("SSH_KEY_NAME")
    server_type = os.getenv("SERVER_TYPE", "cx22")
    location = os.getenv("LOCATION", "hel1")
    servers_count = int(os.getenv("BENCHMARK_SERVERS", "1"))
    sigma = int(os.getenv("BENCHMARK_SIGMA", "123"))

    if not api_token:
        print("❌ Brak HETZNER_API_TOKEN w pliku .env")
        return

    if not ssh_public_key and not existing_key_name:
        print("❌ Brak SSH_PUBLIC_KEY lub SSH_KEY_NAME w pliku .env")
        return

    cluster = ComputeCluster(api_token, label, existing_key_name=existing_key_name)

    print("=" * 60)
    print("🧪 Remote computeC benchmark")
    print("=" * 60)
    print(f"Serwery: {servers_count} x {server_type} ({location})")
    print(f"Zakresy testowe: {SAMPLE_RANGES}")
    print("=" * 60)

    try:
        cluster.setup_ssh_key(ssh_public_key)
        cluster.create_servers(servers_count, server_type, location)
        cluster.wait_for_ssh()
        cluster.upload_binary()

        for idx, server in enumerate(cluster.servers):
            print(f"\n🖥️  Serwer #{idx}: {server.name} ({server.public_net.ipv4.ip})")

            for start, end in SAMPLE_RANGES:
                chunk = WorkChunk(worker_id=idx, start=start, end=end, sigma=sigma)
                result = cluster._execute_chunk(server, chunk)

                if result.success:
                    item_count = end - start + 1
                    print(
                        f"  ✅ Zakres {start}-{end} ({item_count} wartości): "
                        f"{result.result} | czas {result.elapsed_time:.2f}s"
                    )
                else:
                    print(f"  ❌ Zakres {start}-{end}: {result.error}")
    finally:
        cluster.cleanup()


if __name__ == "__main__":
    main()
