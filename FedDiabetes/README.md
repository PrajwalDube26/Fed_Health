# FedDiabetes — Federated Clinical Diabetes Risk Intelligence

A **privacy-preserving federated deep learning system** where multiple clinical hospital nodes train local diabetes prediction models and share **only model weights** — never sensitive patient EHR records — with a central coordinator that aggregates them via **Federated Averaging (FedAvg)** into an optimized global model.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                 CENTRAL FEDERATED SERVER                    │
│  ┌─────────────────────────────────────────────────────┐    │
│  │  FedAvg Aggregation  │  Central Test Evaluation     │    │
│  │  Model Checkpointing │  Clinical Metrics Logging    │    │
│  └─────────────────────────────────────────────────────┘    │
│              ▲ weights          │ global weights             │
└──────────────┼──────────────────┼───────────────────────────┘
               │    gRPC (TLS)    │
    ┌──────────┴─────┬────────────┴──────┬──────────┐
    ▼                ▼                   ▼          ▼
┌────────┐    ┌────────┐          ┌────────┐  ┌────────┐
│Hospital│    │Hospital│          │Hospital│  │Hospital│
│Node 01 │    │Node 02 │          │Node 03 │  │Node N  │
│(Apollo)│    │(Metro) │          │(Fortis)│  │        │
│        │    │        │          │        │  │        │
│Local   │    │Local   │          │Local   │  │Local   │
│Tabular │    │Tabular │          │Tabular │  │Tabular │
│ResNet  │    │ResNet  │          │ResNet  │  │ResNet  │
└────┬───┘    └────┬───┘          └────┬───┘  └────┬───┘
     │             │                   │            │
  Patient       Patient             Patient      Patient
  Records       Records             Records      Records
 (PRIVATE)     (PRIVATE)           (PRIVATE)    (PRIVATE)
```

---

## Key Features

- **HIPAA & GDPR Privacy-Preserving**: Raw patient vitals (Glucose, BMI, Blood Pressure, Insulin) remain strictly on edge devices. Only weight gradients are transmitted.
- **Deep Tabular Residual Network (`DiabetesNet`)**: Tailored MLP with skip connections, batch normalization, and dropout to capture non-linear biomarker interactions while resisting gradient vanishing.
- **Clinical Zero Imputation**: Handles biologically invalid zeroes (missing measurements in Glucose, BP, Skin Thickness, Insulin, BMI) via median imputation derived strictly from training data, eliminating data leakage.
- **Focal Loss Imbalance Optimization**: Uses parameterized Focal Loss ($\gamma = 2.0$) with class-weighted penalties to prevent false negatives on critical diabetic cases.
- **Non-IID Hospital Heterogeneity**: Simulates realistic clinic variances (e.g. endocrinology specialist vs community screening center) using a Dirichlet concentration distribution ($\alpha = 0.5$).
- **Centralized Test Evaluation**: Evaluates global checkpoints on held-out test data after each federated round, logging Sensitivity, Specificity, Precision, Macro-F1, and ROC-AUC.
- **Real-Time Clinical Risk Engine**: Multi-tiered stratification (Low, Moderate, High, Critical) with ADA guideline biomarker anomaly alerts.
- **Interactive Monitoring Dashboard**: Dark-mode glassmorphic web UI with live Chart.js convergence curves, confusion matrix visualizer, and an interactive patient risk calculator.

---

## Project Structure

```
FedDiabetes/
├── client.py                    # Flower FL client node (runs at each hospital)
├── server.py                    # Flower FL server (FedAvg aggregation & checkpointing)
├── evaluate_best_model.py       # Final evaluation script for best global model
├── demo_diabetes_client.py      # Simulates clinical patient cases against model/API
├── monitoring_server.py         # FastAPI backend serving telemetry & dashboard
├── config.yaml                  # System configuration & hyperparameters
├── requirements.txt             # Python package dependencies
├── models/
│   ├── __init__.py
│   ├── diabetes_net.py          # Tabular Residual Neural Network (~10.4K params)
│   └── losses.py                # Focal Loss for clinical class imbalance
├── utils/
│   ├── __init__.py
│   ├── data_loader.py           # Preprocessing, biological zero handling & loaders
│   ├── metrics.py               # Clinical metrics (Sensitivity, Specificity, ROC-AUC)
│   └── prepare_data.py          # Data ingestion & Dirichlet non-IID partitioning
├── clinical/
│   ├── __init__.py
│   └── inference_engine.py      # Real-time risk calculator & biomarker rule-engine
├── dashboard/
│   ├── index.html               # Frontend dashboard UI with navigation tabs
│   └── static/
│       ├── styles.css           # Modern medical-tech glassmorphism CSS
│       └── app.js               # Chart.js visualizations & interactive slider logic
├── docker/
│   ├── Dockerfile.server        # Server container definition
│   ├── Dockerfile.client        # Client container definition
│   └── docker-compose.yml       # Multi-container cluster orchestration
├── checkpoints/                 # Saved global model weights (.pt)
├── logs/                        # Round metrics CSV logs
└── data/                        # Client partitions & centralized test set
```

---

## Quick Start Guide

### 1. Install Dependencies

Activate your Python virtual environment (e.g., `FedHealth/.venv` or a dedicated environment) and install:

```bash
pip install -r requirements.txt
```

### 2. Prepare and Partition the Dataset

Run the automated data preparation script pointing to `diabetes.csv`:

```bash
# Using the diabetes.csv in workspace
python utils/prepare_data.py --data-source ../diabetes.csv --num-clients 3 --alpha 0.5
```

This creates:
- `data/client1/` to `data/client3/` (per-node training partitions)
- `data/test/` (centralized held-out validation cohort)
- `data/scaler_params.json` (imputation medians and scaling parameters)
- `data/client_summary.json` (node demographic summary)

### 3. Start Federated Training

**Terminal 1 — Central Server:**
```bash
python server.py --rounds 30 --min-clients 3
```

**Terminals 2, 3, and 4 — Hospital Client Nodes (one per terminal):**
```bash
# Hospital 1: Apollo Endocrinology & Diabetes Center
python client.py --client-id 1

# Hospital 2: Metro Family Health Center
python client.py --client-id 2

# Hospital 3: Fortis Community Metabolic Clinic
python client.py --client-id 3
```

Training begins automatically when all 3 hospital nodes connect to the server!

### 4. Evaluate the Best Global Model

After training concludes:

```bash
python evaluate_best_model.py
```

This generates a clinical performance report showing Accuracy, Sensitivity, Specificity, ROC-AUC, and the Confusion Matrix.

### 5. Launch the Web Dashboard & Risk Tool

Start the FastAPI monitoring server:

```bash
python -m uvicorn monitoring_server:app --reload --port 8001
```

Open your browser at:
👉 **`http://localhost:8001`**

Explore:
1. **Global Server Hub**: Real-time FL convergence trajectories and confusion matrix.
2. **Hospital Nodes Tab**: Institutional demographics and local partition distributions.
3. **Live Clinical Risk Tool**: Adjust patient vitals (Glucose, BMI, Blood Pressure) with live sliders to view instant risk percentages and ADA biomarker alerts.

### 6. Run the Demo Client

Simulate patient profiles against the federated model:

```bash
python demo_diabetes_client.py
```

---

## Configuration Reference (`config.yaml`)

| Section | Parameter | Default | Description |
|---|---|---|---|
| `federated` | `num_rounds` | 30 | Communication rounds |
| `federated` | `min_clients` | 3 | Minimum clients before round starts |
| `federated` | `server_address` | `127.0.0.1:8081` | Remote server target for clients |
| `federated` | `server_bind_address` | `0.0.0.0:8081` | gRPC server listening address |
| `model` | `input_dim` | 8 | Input biomarkers (Pima Indian features) |
| `model` | `hidden_dims` | `[64, 64, 32]` | Hidden layer dimensions |
| `training` | `local_epochs` | 5 | Local training epochs per client per round |
| `training` | `learning_rate` | 0.001 | Adam optimizer learning rate |
| `training` | `focal_loss_gamma` | 2.0 | Focusing factor down-weighting easy cases |
| `training` | `class_weights` | `[1.0, 1.865]` | Penalizes false negatives on diabetics |
| `data` | `dirichlet_alpha` | 0.5 | Degree of non-IID heterogeneity |

---

## Dataset Description (Pima Indians Diabetes)

The dataset contains diagnostic measurements for female patients of Pima Indian heritage:
1. **Pregnancies**: Number of times pregnant
2. **Glucose**: 2-hour plasma glucose concentration in oral glucose tolerance test (mg/dL)
3. **BloodPressure**: Diastolic blood pressure (mm Hg)
4. **SkinThickness**: Triceps skin fold thickness (mm)
5. **Insulin**: 2-Hour serum insulin (mu U/ml)
6. **BMI**: Body mass index (weight in kg / (height in m)²)
7. **DiabetesPedigreeFunction**: Genetic pedigree score
8. **Age**: Patient age in years
9. **Outcome**: Class target (0 = Non-diabetic, 1 = Diabetic)

---

## AWS EC2 + Local Docker Deployment

For split deployment with the central Flower server on AWS EC2 (Ubuntu) and 3 isolated hospital clients running locally in Docker:

1. **Dataset Verification**
   - Pre-partitioned files (`data/client1..3/` and `data/test/`) are included in the repository. To regenerate 3 partitions:
     ```bash
     python utils/prepare_data.py --data-source ../diabetes.csv --num-clients 3 --alpha 0.5
     ```

2. **AWS EC2 (Central Server — Port `8081` & Optional Dashboard — Port `8001`)**
   - Allow inbound TCP `8081` (and `8001` if exposing the central dashboard) in the EC2 Security Group.
   - Generate TLS certificates using your EC2 Public IP:
     ```bash
     bash certificates/generate_certs.sh <AWS_PUBLIC_IP>
     ```
   - Start the central server (and optionally the central dashboard):
     ```bash
     # Direct Python:
     python server.py --config config.yaml
     uvicorn monitoring_server:app --host 0.0.0.0 --port 8001

     # Or both together with Docker Compose (from FedDiabetes/docker/):
     docker compose -f docker-compose.aws.yml up --build
     ```

3. **Local PC (3 Isolated Docker Client Containers)**
   - Copy `certificates/ca.pem` from AWS EC2 to `FedDiabetes/certificates/ca.pem`.
   - Copy `docker/.env.example` to `docker/.env` and set `SERVER_ADDRESS=<AWS_PUBLIC_IP>:8081`.
   - From `FedDiabetes/docker/`, start the 3 hospital containers (`client_id=1, 2, 3`), each mounting only its own `data/clientN` partition:
     ```bash
     docker compose up --build
     ```
