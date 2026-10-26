# FedDiabetes: Theory & Mathematical Formulation

This document outlines the clinical motivation, mathematical foundations, model architecture, and architectural patterns implemented in **FedDiabetes**. For setup and execution steps, refer to [README.md](./README.md).

---

## 1. Clinical Motivation & Privacy Mandate

Diabetes mellitus affects over 537 million adults globally, with a large fraction remaining undiagnosed until vascular complications (retinopathy, nephropathy, coronary artery disease) manifest. Early risk stratification dramatically alters prognosis.

However, healthcare organizations face severe regulatory constraints:
- **HIPAA (Health Insurance Portability and Accountability Act)** in the United States
- **GDPR (General Data Protection Regulation)** in the European Union
- **DISHA / Digital Personal Data Protection Act** in India

Institutions cannot legally pool raw Electronic Health Records (EHR) into a centralized data lake due to privacy hazards and cross-border transfer laws. **Federated Learning (FL)** resolves this conflict: models travel to the data, and only model weight parameter vectors are shared with the central coordinator.

```
Individual Hospital Nodes:  w_t^k = w_t - \eta \nabla L(w_t; D_k)
Central FL Aggregation:     w_{t+1} = \sum_{k=1}^K \frac{n_k}{n} w_t^k
```

---

## 2. Mathematical Formulations

### 2.1 Federated Averaging (FedAvg)

Let $K$ represent the total number of hospital nodes. Each node $k \in \{1, \dots, K\}$ maintains a private dataset $D_k$ with $n_k = |D_k|$ patient records. The global objective function is:

$$\min_{w \in \mathbb{R}^d} f(w) = \sum_{k=1}^K \frac{n_k}{n} F_k(w)$$

where $n = \sum_{k=1}^K n_k$ is the total patient population across the network, and $F_k(w)$ is the local empirical loss:

$$F_k(w) = \frac{1}{n_k} \sum_{i \in D_k} \mathcal{L}(w; x_i, y_i)$$

At communication round $t$:
1. The server broadcasts the current global parameters $w_t$ to selected clients.
2. Each client initializes its local model with $w_t$ and performs $E$ local epochs of stochastic gradient descent (SGD) or Adam:
   $$w_{t+1}^k = \text{LocalTrain}(w_t, D_k, E, \eta)$$
3. The central server computes the parameter average weighted by client dataset size:
   $$w_{t+1} = \sum_{k=1}^K \frac{n_k}{n} w_{t+1}^k$$

### 2.2 Dirichlet Non-IID Partitioning

In clinical reality, data distributions across hospitals are **Non-IID (Not Independently and Identependently Distributed)**:
- Specialist endocrine clinics treat patients with severe hyperglycemia.
- Primary care clinics evaluate mostly healthy screening patients.

To emulate this institutional heterogeneity, FedDiabetes applies a symmetric Dirichlet distribution $\text{Dir}(\alpha)$ across class labels:

$$\mathbf{p}_c = (p_{c,1}, p_{c,2}, \dots, p_{c,K}) \sim \text{Dir}(\alpha \cdot \mathbf{1}_K)$$

where $p_{c,k}$ is the proportion of class $c$ allocated to hospital node $k$.
- When $\alpha \to \infty$, partitions become identically distributed (IID).
- When $\alpha = 0.5$ (default), severe class imbalance and demographic skew arise across nodes, testing the robustness of federated aggregation.

### 2.3 Focal Loss for Medical Triage Safety

In standard binary Cross-Entropy:

$$\text{CE}(p_t) = -\log(p_t)$$

The 65.1% majority of non-diabetic examples in screening data can dominate gradient updates, leading to false negatives on true diabetic patients. FedDiabetes incorporates **Focal Loss**:

$$\text{FL}(p_t) = -\alpha_t (1 - p_t)^\gamma \log(p_t)$$

where:
- $p_t$ is the model's estimated probability for the true class.
- $\gamma \ge 0$ is the tunable focusing parameter ($\gamma = 2.0$). As $p_t \to 1$ (well-classified easy healthy patient), $(1 - p_t)^\gamma \to 0$, suppressing its gradient contribution.
- $\alpha_t$ applies inverse-frequency weighting: $\alpha_0 = 1.0$, $\alpha_1 = 1.865$, heavily penalizing misclassified diabetic cases.

### 2.4 Tabular Residual Neural Network (`DiabetesNet`)

Standard Multi-Layer Perceptrons (MLPs) struggle on tabular medical data due to feature scale disparities and vanishing gradients. `DiabetesNet` utilizes:
1. **Stem Layer**: Linear projection ($8 \to 64$) with `BatchNorm1d` to adaptively standardize input scales during federated updates.
2. **Tabular Residual Block**:
   $$\mathbf{z} = \mathbf{x} + \mathcal{F}(\mathbf{x})$$
   $$\mathcal{F}(\mathbf{x}) = \text{BN}_2(\mathbf{W}_2 \cdot \text{Dropout}(\sigma(\text{BN}_1(\mathbf{W}_1 \mathbf{x}))))$$
   Skip connections maintain identity mappings, allowing gradients to propagate directly through the block.
3. **Bottleneck & Softmax Head**: Compresses features ($64 \to 32 \to 2$) with Dropout regularization, outputting calibrated probabilities.

---

## 3. Clinical Diagnostic Metrics

In clinical epidemiology, simple accuracy is insufficient. FedDiabetes evaluates:

| Metric | Formulation | Clinical Significance |
|---|---|---|
| **Sensitivity (Recall)** | $\frac{\text{TP}}{\text{TP} + \text{FN}}$ | Screening safety: Proportion of actual diabetics detected. High sensitivity prevents missed diagnoses. |
| **Specificity** | $\frac{\text{TN}}{\text{TN} + \text{FP}}$ | Diagnostic specificity: Proportion of healthy individuals correctly ruled out. Prevents unnecessary drug prescriptions. |
| **Precision (PPV)** | $\frac{\text{TP}}{\text{TP} + \text{FP}}$ | Positive Predictive Value: Probability that a flagged patient is truly diabetic. |
| **Negative Predictive Value (NPV)** | $\frac{\text{TN}}{\text{TN} + \text{FN}}$ | Confidence that a negative result rules out diabetes. |
| **ROC-AUC** | $\int_0^1 \text{TPR}(FPR^{-1}(t)) dt$ | Threshold-independent discrimination capacity across all clinical operating points. |

---

## 4. Software Architectural Pattern (MVC)

FedDiabetes follows an **MVC (Model-View-Controller)** pattern adapted for machine learning:

1. **Model Layer (`models/`, `utils/data_loader.py`)**:
   - `DiabetesNet`: Mathematical architecture and parameter storage.
   - `FocalLoss`: Loss surface calculation.
   - `data_loader.py`: State and transformations of clinical records.

2. **Controller Layer (`server.py`, `client.py`, `clinical/inference_engine.py`)**:
   - `server.py`: Coordinates federated rounds, aggregates weight updates, drives test evaluation.
   - `client.py`: Controls local training loop, executes SGD, manages gRPC transmission.
   - `inference_engine.py`: Preprocesses single patient inputs and applies clinical decision boundaries.

3. **View Layer (`dashboard/`, `monitoring_server.py`)**:
   - `index.html`, `styles.css`, `app.js`: Interactive visual interface for clinicians and researchers.
   - `monitoring_server.py`: REST API endpoints exposing metrics and live predictions.
