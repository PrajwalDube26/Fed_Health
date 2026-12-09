"""
Alert manager for real-time ECG monitoring.

Manages alert thresholds, formats alert messages, and maintains
a log of all detected arrhythmia events.
"""

import json
import os
import time
from collections import deque
from datetime import datetime
from typing import Dict, List, Optional


class AlertManager:
    """
    Manages clinical alerts based on ECG classification results.

    Features:
        - Suppresses duplicate alerts (cooldown period)
        - Formats alert messages for WebSocket clients
        - Maintains alert history log
        - Supports configurable severity levels
    """

    # Alert severity levels
    SEVERITY = {
        "N": "normal",
        "S": "warning",     # Supraventricular — moderate concern
        "V": "critical",    # Ventricular — life-threatening
        "F": "warning",     # Fusion — requires attention
        "Q": "info",        # Unknown/paced
        "uncertain": "info",
    }

    def __init__(
        self,
        cooldown_seconds: float = 10.0,
        alert_log_path: str = "./logs/alerts.jsonl",
        max_history: int = 1000,
    ):
        """
        Args:
            cooldown_seconds: minimum time between alerts of the same type
            alert_log_path: path to JSONL alert log file
            max_history: maximum number of recent alerts to keep in memory
        """
        self.cooldown_seconds = cooldown_seconds
        self.alert_log_path = alert_log_path
        self.max_history = max_history

        # Track last alert time per class
        self.last_alert_time: Dict[str, float] = {}

        # Recent alert history
        self.alert_history: deque = deque(maxlen=max_history)

        # Track patient statuses
        self.patient_statuses: Dict[str, Dict] = {}

        # Ensure log directory exists
        os.makedirs(os.path.dirname(alert_log_path), exist_ok=True)

    def process_classification(self, result: Dict, patient_id: str = "unknown") -> Optional[Dict]:
        """
        Process a beat classification result and generate alert if needed.

        Args:
            result: classification result from InferenceEngine.classify_beat()
            patient_id: identifier for the patient/device

        Returns:
            Alert dict if an alert should be sent, None otherwise
        """
        class_name = result.get("class_name", "N")
        confidence = result.get("confidence", 0.0)
        is_abnormal = result.get("is_abnormal", False)
        alert_triggered = result.get("alert", False)

        # Always create a beat message (for live monitoring dashboard)
        beat_message = self._format_beat_message(result, patient_id)

        # Only create an alert for abnormal beats with sufficient confidence
        if not alert_triggered:
            return beat_message

        # Update patient status for every alert-worthy classification,
        # even if the alert itself is suppressed by cooldown.
        self._update_patient_status(patient_id, class_name)

        # Check cooldown
        now = time.time()
        if class_name in self.last_alert_time:
            elapsed = now - self.last_alert_time[class_name]
            if elapsed < self.cooldown_seconds:
                return beat_message  # Still in cooldown, just send beat data

        # Generate alert
        alert = self._format_alert(result, patient_id)
        self.last_alert_time[class_name] = now

        # Save to history and log
        self.alert_history.append(alert)
        self._log_alert(alert)

        return alert

    def _format_beat_message(self, result: Dict, patient_id: str) -> Dict:
        """Format a standard beat classification message for WebSocket."""
        return {
            "type": "beat_classification",
            "timestamp": datetime.now().isoformat(),
            "patient_id": str(patient_id),
            "class_id": int(result.get("class_id", 0)),
            "class_name": str(result.get("class_name", "N")),
            "class_description": str(result.get("class_description", "Normal")),
            "confidence": float(round(float(result.get("confidence", 0.0)), 4)),
            "is_abnormal": bool(result.get("is_abnormal", False)),
            "severity": str(self.SEVERITY.get(result.get("class_name", "N"), "info")),
            "inference_time_ms": float(round(float(result.get("inference_time_ms", 0.0)), 2)),
            "probabilities": {str(k): float(v) for k, v in result.get("all_probabilities", {}).items()},
        }

    def _format_alert(self, result: Dict, patient_id: str) -> Dict:
        """Format a clinical alert message."""
        class_name = str(result.get("class_name", "N"))
        severity = str(self.SEVERITY.get(class_name, "info"))

        alert_messages = {
            "V": "CRITICAL: Ventricular ectopic beats detected - possible ventricular tachycardia risk",
            "S": "WARNING: Supraventricular ectopic beats detected - atrial arrhythmia possible",
            "F": "WARNING: Fusion beats detected - mixed ventricular/normal conduction",
        }

        return {
            "type": "arrhythmia_alert",
            "timestamp": datetime.now().isoformat(),
            "patient_id": str(patient_id),
            "class_name": class_name,
            "class_description": str(result.get("class_description", "")),
            "severity": severity,
            "confidence": float(round(float(result.get("confidence", 0.0)), 4)),
            "message": alert_messages.get(class_name, f"Abnormal beat detected: {class_name}"),
            "probabilities": {str(k): float(v) for k, v in result.get("all_probabilities", {}).items()},
        }

    def _log_alert(self, alert: Dict):
        """Append alert to JSONL log file."""
        try:
            with open(self.alert_log_path, "a") as f:
                f.write(json.dumps(alert) + "\n")
        except Exception as e:
            print(f"[AlertManager] Failed to log alert: {e}")

    def get_recent_alerts(self, n: int = 10) -> List[Dict]:
        """Get the N most recent alerts."""
        return list(self.alert_history)[-n:]

    def get_alert_summary(self) -> Dict:
        """Get summary statistics of alerts."""
        if not self.alert_history:
            return {"total_alerts": 0}

        summary = {"total_alerts": len(self.alert_history)}
        class_counts: Dict[str, int] = {}
        for alert in self.alert_history:
            cls = alert.get("class_name", "unknown")
            class_counts[cls] = class_counts.get(cls, 0) + 1
        summary["by_class"] = class_counts
        return summary

    def _update_patient_status(self, patient_id: str, class_name: str):
        """Update the status for a patient based on abnormal beat detection."""
        if patient_id not in self.patient_statuses:
            self.patient_statuses[patient_id] = {
                "status": "normal",
                "abnormal_counts": {},
                "dominant_abnormal_class": None
            }

        counts = self.patient_statuses[patient_id]["abnormal_counts"]
        counts[class_name] = counts.get(class_name, 0) + 1

        total_abnormal = sum(counts.values())
        if total_abnormal >= 3:
            status = "critical"
        elif total_abnormal >= 2:
            status = "watch"
        else:
            status = "normal"

        dominant = max(counts, key=counts.get) if counts else None

        self.patient_statuses[patient_id]["status"] = status
        self.patient_statuses[patient_id]["dominant_abnormal_class"] = dominant

    def get_patient_summary(self, patient_id: str) -> Dict:
        """Get the current status summary for a patient."""
        return self.patient_statuses.get(patient_id, {
            "status": "normal",
            "dominant_abnormal_class": None
        })
