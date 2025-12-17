#!/usr/bin/env python3
"""
Awaryjne czyszczenie zasobów Hetzner stworzonych przez compute_cluster.py.

Usuwa wszystkie serwery z etykietą `creator=<LABEL>` oraz (jeżeli został
utworzony przez skrypt) klucz SSH o nazwie `<LABEL>-compute-key`.
"""

import os
from dotenv import load_dotenv
from hcloud import Client


def main():
    load_dotenv()
    api_token = os.getenv("HETZNER_API_TOKEN")
    label = os.getenv("LABEL", "test")
    existing_key_name = os.getenv("SSH_KEY_NAME")

    if not api_token:
        print("❌ Brak HETZNER_API_TOKEN w pliku .env")
        return

    client = Client(token=api_token)

    print("=" * 60)
    print("🧹 Awaryjne czyszczenie klastra")
    print("=" * 60)

    # Usuń serwery z etykietą creator=<label>
    servers = client.servers.get_all()
    targets = [srv for srv in servers if srv.labels.get("creator") == label]

    if not targets:
        print("Brak serwerów do usunięcia.")
    else:
        for server in targets:
            try:
                server.delete()
                print(f"  🗑️  Usunięto serwer: {server.name}")
            except Exception as exc:
                print(f"  ❌ Błąd kasowania {server.name}: {exc}")

    # Usuń klucz SSH, jeżeli został utworzony przez skrypt
    temp_key_name = f"{label}-compute-key"
    if not existing_key_name or existing_key_name == temp_key_name:
        key = client.ssh_keys.get_by_name(temp_key_name)
        if key:
            try:
                key.delete()
                print(f"  🗑️  Usunięto klucz SSH: {temp_key_name}")
            except Exception as exc:
                print(f"  ❌ Błąd kasowania klucza SSH: {exc}")
        else:
            print("Brak tymczasowego klucza do usunięcia.")
    else:
        print("Pominięto usuwanie klucza SSH (używano istniejącego wpisu).")

    print("\n✅ Czyszczenie zakończone.")


if __name__ == "__main__":
    main()
