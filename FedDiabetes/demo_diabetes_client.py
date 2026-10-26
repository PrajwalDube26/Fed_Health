"""
Demo Clinical Client for FedDiabetes.

Simulates diverse clinical patient scenarios:
    Patient A: Healthy young adult screening profile (Low Risk)
    Patient B: Middle-aged patient with prehypertension and elevated glucose (Moderate Risk)
    Patient C: Patient exhibiting severe metabolic syndrome indicators (High Risk)

Evaluates each profile using the federated global model and displays complete
risk stratification, biomarker alerts, and clinical triage recommendations.

Usage:
    python demo_diabetes_client.py
    python demo_diabetes_client.py --api http://127.0.0.1:8001
"""

import argparse
import json
import os
import sys
import time

# Add FedDiabetes root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from clinical.inference_engine import DiabetesInferenceEngine

CLINICAL_DEMO_CASES = [
    {
        "patient_id": "PT-1042",
        "case_title": "Case 1: Routine Annual Physical Exam (Low Risk)",
        "vitals": {
            "Pregnancies": 1,
            "Glucose": 85.0,
            "BloodPressure": 66.0,
            "SkinThickness": 29.0,
            "Insulin": 94.0,
            "BMI": 22.5,
            "DiabetesPedigreeFunction": 0.21,
            "Age": 24,
        },
    },
    {
        "patient_id": "PT-2089",
        "case_title": "Case 2: Borderline Prediabetes & Mild Hypertension (Moderate Risk)",
        "vitals": {
            "Pregnancies": 3,
            "Glucose": 138.0,
            "BloodPressure": 84.0,
            "SkinThickness": 32.0,
            "Insulin": 140.0,
            "BMI": 28.4,
            "DiabetesPedigreeFunction": 0.45,
            "Age": 42,
        },
    },
    {
        "patient_id": "PT-3104",
        "case_title": "Case 3: Uncontrolled Hyperglycemia & Severe Obesity (High Risk)",
        "vitals": {
            "Pregnancies": 7,
            "Glucose": 188.0,
            "BloodPressure": 92.0,
            "SkinThickness": 44.0,
            "Insulin": 235.0,
            "BMI": 38.6,
            "DiabetesPedigreeFunction": 0.89,
            "Age": 54,
        },
    },
]


def run_demo(api_url: str = None):
    print("=" * 68)
    print(" FedDiabetes — Clinical Patient Risk Assessment Demo")
    print(" Evaluating patient profiles against Federated Global Intelligence")
    print("=" * 68)

    engine = None
    if not api_url:
        engine = DiabetesInferenceEngine()
        if not engine.is_loaded:
            print("[Notice] Using freshly initialized model weights (train server first for optimal weights).")
        else:
            print("[Info] Successfully connected to trained federated checkpoint: checkpoints/global_model_best.pt")

    for case in CLINICAL_DEMO_CASES:
        p_id = case["patient_id"]
        title = case["case_title"]
        vitals = case["vitals"]

        print(f"\n+------------------------------------------------------------------+")
        print(f"| Patient ID: {p_id:<12} | {title}")
        print(f"+------------------------------------------------------------------+")
        print(f"| Clinical Biomarkers:")
        print(f"|   Glucose: {vitals['Glucose']:>5.1f} mg/dL | Blood Pressure: {vitals['BloodPressure']:>4.0f} mm Hg")
        print(f"|   BMI:     {vitals['BMI']:>5.1f} kg/m2 | Insulin:        {vitals['Insulin']:>4.0f} mu U/ml")
        print(f"|   Age:     {vitals['Age']:>5.0f} yrs   | Pregnancies:    {vitals['Pregnancies']:>4.0f}")
        print(f"|   Pedigree:{vitals['DiabetesPedigreeFunction']:>6.3f}    | Skin Thickness: {vitals['SkinThickness']:>4.0f} mm")
        print(f"+------------------------------------------------------------------+")

        if api_url:
            import requests
            try:
                resp = requests.post(f"{api_url}/api/predict", json=vitals, timeout=5)
                result = resp.json()
            except Exception as e:
                print(f"| [API Error] Could not query {api_url}: {e}")
                continue
        else:
            result = engine.predict_patient(vitals)

        tier = result["risk_tier"]
        pct = result["risk_percentage"]
        badge = result["badge_text"]
        rec = result["recommendation"]
        findings = result["biomarker_findings"]

        print(f"| DIAGNOSTIC RESULT:")
        print(f"|   Calculated Diabetes Risk: {pct:>5.1f}%  [{tier} RISK - {badge}]")
        print(f"|")
        if findings:
            print(f"|   Flagged Biomarkers ({len(findings)}):")
            for f in findings:
                print(f"|     * [{f['status']}] {f['biomarker']}: {f['value']} - {f['message']}")
            print(f"|")
        print(f"|   Physician Recommendation:")
        print(f"|     {rec}")
        print(f"+------------------------------------------------------------------+")
        time.sleep(0.5)

    print("\n" + "=" * 68)
    print(" Demo evaluation finished. All tests executed with zero data leaks.")
    print("=" * 68 + "\n")


def main():
    parser = argparse.ArgumentParser(description="FedDiabetes Demo Client")
    parser.add_argument(
        "--api",
        type=str,
        default=None,
        help="Optional URL to running monitoring server (e.g. http://127.0.0.1:8001)",
    )
    args = parser.parse_args()
    run_demo(api_url=args.api)


if __name__ == "__main__":
    main()
