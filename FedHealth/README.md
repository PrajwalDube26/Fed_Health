# FedHealth

Privacy-first federated ECG arrhythmia detection. Patient data never leaves the hospital boundary — only model weights are exchanged.

## Architecture

```text
┌─────────────────────────────────────────────────────┐
│                  CENTRAL SERVER                      │
│                                                      │
│  ┌──────────────┐   ┌───────────────────────────┐   │
│  │  FL Server    │   │  Monitoring Dashboard     │   │
│  │  (Flower)     │   │  Port 8000                │   │
│  │  Port 8080    │   │  - Global accuracy stats  │   │
│  │               │   │  - Hospital node status   │   │
│  │  Aggregates   │   │  - Retrain trigger        │   │
│  │  weights via  │   │  - NO patient data shown  │   │
│  │  FedAvg       │   │                           │   │
│  └──────┬────────┘   └───────────────────────────┘   │
│         │  Weights only (no patient data)             │
└─────────┼───────────────────────────────────────────-─┘
          │
    ┌─────┴──────┬──────────────┐
    ▼            ▼              ▼
┌────────┐  ┌────────┐  ┌────────────┐
│ Node 1 │  │ Node 2 │  │  Node 3    │
│ :8001  │  │ :8002  │  │  :8003     │
│        │  │        │  │            │
│ Local  │  │ Local  │  │ Local      │
│ ECG    │  │ ECG    │  │ ECG        │
│ + AI   │  │ + AI   │  │ + AI       │
│ + UI   │  │ + UI   │  │ + UI       │
└────────┘  └────────┘  └────────────┘
  City         Westside     County
  General      Clinic       Medical
```

Each hospital node:
- Generates/receives ECG signals locally
- Runs real-time arrhythmia inference using the shared FL model
- Hosts its own ICU-style monitoring dashboard
- Sends ONLY model weights to the central server (never patient data)

## Quick Start

### Prerequisites
- Python 3.11+ (Docker image uses `python:3.11-slim`)
- pip

### 1. Setup Environment

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
```

### 2. Prepare Dataset

```powershell
.\.venv\Scripts\python.exe launcher.py prepare-data --profile single_machine
```

### 3. Launch Everything (One Command)

**Option A** — Launcher (local single-machine without TLS):
```powershell
.\.venv\Scripts\python.exe launcher.py launch-all --profile single_machine --client-count 3
```

**Option B** — Batch file (double-click):
```
start_all.bat
```

**Option C** — PowerShell script:
```powershell
.\start_all.ps1
```

**Option D** — Docker Compose (3 Hospital Nodes connecting to AWS Server):
```powershell
# 1. Configure SERVER_ADDRESS in .env and copy ca.pem to ./certificates/ca.pem
# 2. Start all 3 hospital containers (ports 8001-8003):
docker compose up --build

# Central server + dashboard on AWS EC2 (ports 8080 & 8000):
docker compose -f docker-compose.aws.yml up --build
```

### 4. Open the Dashboards

| Dashboard | URL | What It Shows |
|-----------|-----|---------------|
| **Central Orchestrator** | http://127.0.0.1:8000 | Global model stats, hospital node status, retrain controls |
| **City General Hospital** | http://127.0.0.1:8001 | Live ECG waveform, real-time AI predictions, incident log |
| **Westside Clinic** | http://127.0.0.1:8002 | Same — independent local monitor |
| **County Medical Center** | http://127.0.0.1:8003 | Same — independent local monitor |

### 5. Stop

Press `Ctrl+C` in the terminal.

## Project Structure

```text
FedHealth/
├── launcher.py              # Orchestrates all components
├── server.py                # Flower FL server (FedAvg aggregation)
├── client.py                # Flower FL client logic (headless)
├── hospital_node.py         # Hospital edge node (inference + local UI + FL client)
├── monitoring_server.py     # Central dashboard API
├── evaluate_best_model.py   # Evaluates best global checkpoint on test set
├── config.yaml              # Training & deployment configuration
├── Dockerfile               # Client/server container image (python:3.11-slim)
├── docker-compose.yml       # Local PC 3-container hospital cluster
├── docker-compose.aws.yml   # AWS EC2 server + central dashboard compose
├── .env.example             # Sample client environment variables
├── start_all.bat            # One-click Windows launcher
├── start_all.ps1            # PowerShell launcher
├── certificates/
│   └── generate_certs.sh    # TLS CA & SAN server certificate generator
├── dashboard/
│   ├── index.html           # Central orchestrator UI
│   ├── hospital.html        # Central hospital portal view
│   ├── hospital_dash.html   # Hospital ICU monitor UI (ports 8001-8003)
│   └── static/
│       ├── app.js           # Central dashboard logic
│       └── styles.css       # Design system
├── models/
│   └── ecg_resnet.py        # ECGResNet classifier (5-class)
├── realtime/
│   ├── beat_detector.py     # R-peak detection from ECG signal
│   └── inference_engine.py  # Beat classification engine
├── utils/
│   ├── data_loader.py       # MIT-BIH data partitioning
│   ├── prepare_data.py      # Dataset partitioning (--num-clients 3 default)
│   └── runtime.py           # Config/session/TLS management
└── runs/                    # Training artifacts (per session)
```

## How Weight Exchange Works

1. **Central server** starts a Flower FL server on port 8080
2. **Hospital nodes** connect as Flower clients
3. Each node **trains locally** on its partition of ECG data
4. After local training, the node sends **only the model weights** (numpy arrays) to the server
5. The server **aggregates** weights using Federated Averaging (FedAvg)
6. The improved global model is sent back to all nodes
7. Nodes update their local inference engine with the new weights
8. This repeats for N training rounds

**No patient data, ECG signals, or inference results ever leave the hospital node.**

## Central Dashboard API

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/health` | GET | Server health check |
| `/api/sessions` | GET | List training sessions |
| `/api/summary` | GET | Global model accuracy + round count |
| `/api/rounds` | GET | Per-round training metrics |

## Hospital Node API (Local Only)

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/ecg_stream` | GET | Latest raw ECG samples from signal generator |
| `/api/live_status` | GET | Current model prediction, confidence, heart rate |
| `/api/local_alerts` | GET | Timestamped incident log |
| `/api/meta` | GET | Hospital name and client ID |

## Tech Stack

- **ML**: PyTorch (ECGResNet), 5-class MIT-BIH arrhythmia classification
- **Federated Learning**: Flower (flwr)
- **Backend**: FastAPI + Uvicorn
- **Frontend**: Vanilla HTML/CSS/JS with HTML5 Canvas
- **Signal Processing**: Custom beat detection from synthetic ECG

## AWS EC2 + Local Docker Deployment

For split deployment with the central Flower server on AWS EC2 (Ubuntu) and 3 isolated hospital clients running locally in Docker:

1. **Prepare Datasets (`data/` is excluded from Git)**
   - Generate 3 hospital partitions (`client1`..`client3`) and the held-out test set (`test/`):
     ```bash
     python utils/prepare_data.py --num-clients 3 --alpha 0.5
     # Or for smoke testing without Kaggle MIT-BIH CSVs:
     python utils/prepare_data.py --synthetic --num-clients 3
     ```
   - Keep `data/client1`, `data/client2`, `data/client3` on your **Local PC**, and copy `data/test/` (`X_test.npy`, `y_test.npy`) to **AWS EC2**.

2. **AWS EC2 (Central Server — Port `8080` & Optional Dashboard — Port `8000`)**
   - Allow inbound TCP `8080` (and `8000` if exposing the central dashboard) in the EC2 Security Group.
   - Generate TLS certificates using your EC2 Public IP:
     ```bash
     bash certificates/generate_certs.sh <AWS_PUBLIC_IP>
     ```
   - Start the central server (and optionally the central dashboard):
     ```bash
     # Direct Python:
     python server.py --config config.yaml --profile aws_ec2
     uvicorn monitoring_server:app --host 0.0.0.0 --port 8000

     # Or both together with Docker Compose:
     docker compose -f docker-compose.aws.yml up --build
     ```

3. **Local PC (3 Isolated Docker Client Containers)**
   - Copy `certificates/ca.pem` from AWS EC2 to `FedHealth/certificates/ca.pem`.
   - Copy `.env.example` to `.env` and set `SERVER_ADDRESS=<AWS_PUBLIC_IP>:8080`.
   - By default (`CLIENT_SCRIPT=hospital_node.py`), each container starts FL training and serves its local Hospital ECG monitoring UI at `http://localhost:8001`, `8002`, and `8003` (set `CLIENT_SCRIPT=client.py` in `.env` for headless FL training only).
   - Start the 3 hospital containers (`client_id=1, 2, 3`), each mounting only its own `data/clientN` partition:
     ```bash
     docker compose up --build
     ```
