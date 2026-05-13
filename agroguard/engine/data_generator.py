"""
AgroGuard — Gerador de Dados
Produz arquivos CSV e JSON com leituras simuladas de campo.
Execução direta: python engine/data_generator.py
"""

import csv
import io
import json
import random
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")


CROP_MAP = {"F1": "soybean", "F2": "corn", "F3": "wheat"}

PEST_POOL = ["none"] * 6 + ["aphid"] * 2 + ["whitefly"] * 1 + ["spider_mite"] * 1

# Casos especiais codificados por (field_id, índice_do_dia).
# Sobrescrevem valores aleatórios para garantir o acionamento das regras.
EDGE_CASES = {
    ("F2", 10): {"pest_type": "aphid", "diseased_leaves_pct": 15.0},
    ("F2", 11): {"pest_type": "aphid", "diseased_leaves_pct": 17.0},
    ("F2", 12): {"pest_type": "aphid", "diseased_leaves_pct": 19.0},   # → Regra 2
    ("F1", 20): {"diseased_leaves_pct": 38.0, "pest_type": "aphid", "humidity_pct": 82.0},  # → Regra 1 + 4
    ("F3", 25): {"soil_moisture_pct": 18.0, "temperature_c": 34.0, "irrigation_active": False},  # → Regra 3
    ("F1", 21): {"diseased_leaves_pct": 6.0, "pest_type": "none"},     # → Regra 5
}

SEVERITY_EDGE = {
    ("F2", 10): "medium",
    ("F2", 11): "high",
    ("F2", 12): "high",
    ("F1", 20): "critical",
    ("F3", 25): "medium",
    ("F1", 21): "none",
}


def _random_time_for_day(base_date: date) -> datetime:
    """Gera um horário aleatório realista para uma data (entre 06:00 e 20:00)."""
    hour   = random.randint(6, 20)
    minute = random.randint(0, 59)
    second = random.randint(0, 59)
    return datetime(base_date.year, base_date.month, base_date.day, hour, minute, second)


class AgroDataGenerator:
    """Gera dados simulados de campo agrícola e salva em /data/."""

    def __init__(self, seed: int = 42, num_days: int = 30, fields: list[str] | None = None):
        self.seed = seed
        self.num_days = num_days
        self.fields = fields or ["F1", "F2", "F3"]
        random.seed(seed)
        self._base_date = date.today() - timedelta(days=num_days)
        self._data_dir = Path(__file__).parent.parent / "data"
        self._data_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # API pública
    # ------------------------------------------------------------------

    def generate_all(self) -> None:
        """Gera ambos os arquivos CSV e JSON e os salva em /data/."""
        self.generate_daily_readings()
        self.generate_pest_history()

    # ------------------------------------------------------------------
    # Geração do CSV
    # ------------------------------------------------------------------

    def generate_daily_readings(self) -> None:
        """Grava data/daily_readings.csv com 90 linhas (30 dias × 3 talhões)."""
        total = self.num_days * len(self.fields)
        print(f"🌱 Gerando leituras diárias... ({total} linhas em {len(self.fields)} talhões)")

        rows = []
        for field_id in self.fields:
            for day_idx in range(self.num_days):
                row = self._make_reading_row(field_id, day_idx)
                rows.append(row)

        out_path = self._data_dir / "daily_readings.csv"
        fieldnames = [
            "datetime", "field_id", "crop_type", "healthy_leaves_pct",
            "diseased_leaves_pct", "pest_detected", "pest_type",
            "temperature_c", "humidity_pct", "soil_moisture_pct", "irrigation_active",
        ]
        with open(out_path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)

        print("✅ Salvo: data/daily_readings.csv")

    def _make_reading_row(self, field_id: str, day_idx: int) -> dict:
        """Constrói uma linha do CSV, aplicando casos especiais quando necessário."""
        current_date = self._base_date + timedelta(days=day_idx)
        row_dt = _random_time_for_day(current_date)

        # Valores aleatórios base
        diseased     = round(random.uniform(2.0, 18.0), 2)
        pest_type    = random.choice(PEST_POOL)
        temperature  = round(random.uniform(22.0, 36.0), 2)
        humidity     = round(random.uniform(45.0, 85.0), 2)
        soil_moisture = round(random.uniform(28.0, 55.0), 2)

        row = {
            "datetime":           row_dt.strftime("%Y-%m-%d %H:%M:%S"),
            "field_id":           field_id,
            "crop_type":          CROP_MAP.get(field_id, "unknown"),
            "diseased_leaves_pct": diseased,
            "pest_type":          pest_type,
            "temperature_c":      temperature,
            "humidity_pct":       humidity,
            "soil_moisture_pct":  soil_moisture,
        }

        # Aplica casos especiais
        overrides = EDGE_CASES.get((field_id, day_idx), {})
        row.update(overrides)

        # Campos derivados
        row["pest_detected"] = row["pest_type"] != "none"
        row["healthy_leaves_pct"] = round(100.0 - row["diseased_leaves_pct"], 2)
        row["irrigation_active"] = (
            overrides["irrigation_active"]
            if "irrigation_active" in overrides
            else row["soil_moisture_pct"] <= 30.0
        )

        return row

    # ------------------------------------------------------------------
    # Geração do JSON
    # ------------------------------------------------------------------

    def generate_pest_history(self) -> None:
        """Grava data/pest_history.json com 40+ registros de detecção de pragas."""
        print("🐛 Gerando histórico de pragas... (40 registros)")

        records = self._build_pest_records()

        out_path = self._data_dir / "pest_history.json"
        with open(out_path, "w") as f:
            json.dump(records, f, indent=2)

        print("✅ Salvo: data/pest_history.json")

    def _build_pest_records(self) -> list[dict]:
        records = []

        # Um registro por talhão por dia garante cobertura completa.
        for field_id in self.fields:
            for day_idx in range(self.num_days):
                current_date = self._base_date + timedelta(days=day_idx)
                row_dt = _random_time_for_day(current_date)
                ec = EDGE_CASES.get((field_id, day_idx))
                pest_type = ec["pest_type"] if ec and "pest_type" in ec else random.choice(PEST_POOL)

                sev_ec = SEVERITY_EDGE.get((field_id, day_idx))
                if sev_ec:
                    severity = sev_ec
                elif pest_type == "none":
                    severity = "none"
                else:
                    severity = random.choice(["low", "low", "medium", "medium", "high"])

                records.append({
                    "datetime": row_dt.strftime("%Y-%m-%d %H:%M:%S"),
                    "field_id": field_id,
                    "pest_type": pest_type,
                    "severity": severity,
                    "notes": "Detectado automaticamente pelo sensor AgroGuard",
                })

        return records


if __name__ == "__main__":
    AgroDataGenerator().generate_all()
