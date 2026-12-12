"""
Automated Federated Training Orchestrator for FedDiabetes.

Starts the FL server and all participating hospital client nodes concurrently
in separate sub-processes, streams their logs, and coordinates completion.

Usage:
    python run_federated_pipeline.py
    python run_federated_pipeline.py --rounds 10 --clients 3
"""

import argparse
import os
import subprocess
import sys
import time

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))


def run_pipeline(rounds: int = 10, num_clients: int = 3, server_port: int = 8081):
    print("=" * 68)
    print(" FedDiabetes — Automated Federated Training Pipeline")
    print(f" Target Rounds: {rounds} | Hospital Nodes: {num_clients} | Port: {server_port}")
    print("=" * 68)

    python_exe = sys.executable

    # 1. Start Server
    server_cmd = [
        python_exe,
        os.path.join(ROOT_DIR, "server.py"),
        "--rounds", str(rounds),
        "--min-clients", str(num_clients),
        "--server-address", f"127.0.0.1:{server_port}",
        "--no-tls",
    ]
    print(f"\n[Orchestrator] Launching FL Server on 127.0.0.1:{server_port}...")
    server_proc = subprocess.Popen(
        server_cmd,
        cwd=ROOT_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )

    # Allow server to initialize gRPC port
    time.sleep(3)

    # 2. Launch Client Nodes
    client_procs = []
    for client_id in range(1, num_clients + 1):
        client_cmd = [
            python_exe,
            os.path.join(ROOT_DIR, "client.py"),
            "--client-id", str(client_id),
            "--server", f"127.0.0.1:{server_port}",
            "--no-tls",
        ]
        print(f"[Orchestrator] Launching Hospital Node #{client_id}...")
        proc = subprocess.Popen(
            client_cmd,
            cwd=ROOT_DIR,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        client_procs.append((client_id, proc))
        time.sleep(0.5)

    print("\n[Orchestrator] All nodes active. Streaming server aggregation logs...\n" + "-" * 68)

    # Stream server output
    try:
        while True:
            line = server_proc.stdout.readline()
            if not line and server_proc.poll() is not None:
                break
            if line:
                sys.stdout.write(line)
                sys.stdout.flush()
    except KeyboardInterrupt:
        print("\n[Orchestrator] Terminating pipeline...")
        server_proc.kill()
        for _, p in client_procs:
            p.kill()
        return

    # Wait for clients
    for client_id, proc in client_procs:
        proc.wait()

    server_proc.wait()
    print("-" * 68)
    print("[Orchestrator] Federated training run completed!")
    print(f"[Orchestrator] Best model saved to: {os.path.join(ROOT_DIR, 'checkpoints', 'global_model_best.pt')}")
    print(f"[Orchestrator] Metrics logged to:    {os.path.join(ROOT_DIR, 'logs', 'server_metrics.csv')}")
    print("=" * 68 + "\n")


def main():
    parser = argparse.ArgumentParser(description="FedDiabetes Orchestrator")
    parser.add_argument("--rounds", type=int, default=10, help="Number of FL rounds")
    parser.add_argument("--clients", type=int, default=3, help="Number of hospital clients")
    parser.add_argument("--port", type=int, default=8081, help="FL server port")
    args = parser.parse_args()

    run_pipeline(rounds=args.rounds, num_clients=args.clients, server_port=args.port)


if __name__ == "__main__":
    main()
