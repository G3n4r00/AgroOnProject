"""
AgroGuard — Simulador ao Vivo
Anexa novas leituras de sensores ao CSV a cada N segundos.
Ocasionalmente injeta eventos de pico para acionar regras de decisão.

Uso:
    python engine/simulator.py              # padrão: 1 linha nova a cada 5 segundos
    python engine/simulator.py --interval 2  # mais rápido: a cada 2 segundos
    python engine/simulator.py --speed 5     # 5× acelerado (intervalo ÷ 5)
"""

import argparse
import csv
import io
import random
import sys
import time
from datetime import datetime
from pathlib import Path

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

CROP_MAP    = {"F1": "soybean", "F2": "corn", "F3": "wheat"}
PEST_POOL   = ["none"] * 6 + ["aphid"] * 2 + ["whitefly"] * 1 + ["spider_mite"] * 1
SPIKE_TYPES = ["DISEASE_SPIKE", "PEST_STREAK", "DRY_SPELL", "COMBINED"]

# Rótulos de pico em português para o terminal
SPIKE_LABELS = {
    "DISEASE_SPIKE": "PICO:DOENÇA",
    "PEST_STREAK":   "PICO:SEQUÊNCIA_PRAGA",
    "DRY_SPELL":     "PICO:SECA",
    "COMBINED":      "PICO:COMBINADO",
}

CSV_HEADERS = [
    "datetime", "field_id", "crop_type", "healthy_leaves_pct", "diseased_leaves_pct",
    "pest_detected", "pest_type", "temperature_c", "humidity_pct",
    "soil_moisture_pct", "irrigation_active",
]

_RESET  = "\033[0m"
_RED    = "\033[91m"
_GREEN  = "\033[92m"
_YELLOW = "\033[93m"
_CYAN   = "\033[96m"
_BOLD   = "\033[1m"


class LiveSimulator:
    """Anexa linhas de sensores ao daily_readings.csv em intervalo configurável."""

    def __init__(self, interval: float = 5.0, speed: float = 1.0, fields: list[str] | None = None):
        self.fields = fields or ["F1", "F2", "F3"]
        self.effective_interval = interval / max(speed, 0.01)
        self._root        = Path(__file__).parent.parent
        self._csv_path    = self._root / "data" / "daily_readings.csv"
        self._trigger_path = self._root / "output" / ".spike_trigger"

        # Rastreia a última linha por talhão para continuidade dos valores
        self._last: dict[str, dict] = {}
        self._load_existing_state()

    # ------------------------------------------------------------------
    # Método principal
    # ------------------------------------------------------------------

    def run(self) -> None:
        """Loop principal — anexa uma linha por talhão a cada ciclo e aguarda."""
        print(f"{_BOLD}{_GREEN}Simulador AgroGuard iniciado{_RESET}  "
              f"(intervalo: {self.effective_interval:.1f}s, talhões: {', '.join(self.fields)})")
        print(f"{_CYAN}Pressione Ctrl+C para encerrar.{_RESET}\n")

        try:
            while True:
                force_spike = self._check_spike_trigger()
                for field_id in self.fields:
                    row, spike_type = self._generate_row(field_id, force_spike)
                    self._append_row(row)
                    self._print_status(row, spike_type)
                    self._last[field_id] = row
                time.sleep(self.effective_interval)
        except KeyboardInterrupt:
            print(f"\n{_YELLOW}Simulador encerrado.{_RESET}")

    # ------------------------------------------------------------------
    # Geração de linhas
    # ------------------------------------------------------------------

    def _generate_row(self, field_id: str, force_spike: bool = False) -> tuple[dict, str | None]:
        """Gera uma linha. Retorna (dict_linha, tipo_de_pico_ou_None)."""
        last = self._last.get(field_id, self._default_state(field_id))

        # Variação normal a partir da última leitura
        diseased    = self._clamp(last["diseased_leaves_pct"] + random.uniform(-2.5, 2.5), 0, 28)
        pest_type   = last["pest_type"] if random.random() < 0.85 else random.choice(PEST_POOL)
        temperature = self._clamp(last["temperature_c"] + random.uniform(-1.5, 1.5), 18, 40)
        humidity    = self._clamp(last["humidity_pct"] + random.uniform(-3, 3), 35, 95)
        soil        = self._clamp(last["soil_moisture_pct"] + random.uniform(-2, 1), 10, 65)

        row = {
            "datetime":            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "field_id":            field_id,
            "crop_type":           CROP_MAP.get(field_id, "unknown"),
            "diseased_leaves_pct": round(diseased, 2),
            "pest_type":           pest_type,
            "temperature_c":       round(temperature, 2),
            "humidity_pct":        round(humidity, 2),
            "soil_moisture_pct":   round(soil, 2),
        }

        # Decide se injeta um pico (20% de probabilidade ou forçado)
        spike_type = None
        if force_spike or random.random() < 0.20:
            spike_type = "COMBINED" if force_spike else random.choice(SPIKE_TYPES)
            row = self._inject_spike(field_id, row, spike_type)

        # Campos derivados
        row["irrigation_active"]  = row["soil_moisture_pct"] < 25
        row["pest_detected"]      = row["pest_type"] != "none"
        row["healthy_leaves_pct"] = round(100.0 - row["diseased_leaves_pct"], 2)

        return row, spike_type

    def _inject_spike(self, field_id: str, row: dict, spike_type: str) -> dict:
        """Aplica um pico específico à linha gerada."""
        if spike_type == "DISEASE_SPIKE":
            # Pico de doença: ultrapassa o limite da Regra 1
            row["diseased_leaves_pct"] = round(random.uniform(32, 55), 2)

        elif spike_type == "PEST_STREAK":
            # Sequência de praga: usa a mesma praga das linhas anteriores
            last1 = self._last.get(field_id, {})
            prev_pest = last1.get("pest_type", "aphid")
            if prev_pest == "none":
                prev_pest = "aphid"
            row["pest_type"] = prev_pest

        elif spike_type == "DRY_SPELL":
            # Seca: aciona a Regra 3 (baixa umidade + alta temperatura)
            row["soil_moisture_pct"] = round(random.uniform(10, 22), 2)
            row["temperature_c"]     = round(random.uniform(32, 38), 2)
            row["irrigation_active"] = False

        elif spike_type == "COMBINED":
            # Combinado: aciona a Regra 4 (alto risco)
            row["diseased_leaves_pct"] = round(random.uniform(22, 45), 2)
            row["pest_type"]           = "aphid"
            row["pest_detected"]       = True
            row["humidity_pct"]        = round(random.uniform(72, 92), 2)

        return row

    # ------------------------------------------------------------------
    # Entrada/saída de arquivo
    # ------------------------------------------------------------------

    def _append_row(self, row: dict) -> None:
        """Anexa uma linha ao CSV sem reescrever o cabeçalho."""
        with open(self._csv_path, "a", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_HEADERS)
            if f.tell() == 0:
                writer.writeheader()
            writer.writerow({k: row[k] for k in CSV_HEADERS})

    def _check_spike_trigger(self) -> bool:
        """Retorna True e apaga o arquivo de gatilho se ele existir."""
        if self._trigger_path.exists():
            try:
                self._trigger_path.unlink()
            except OSError:
                pass
            return True
        return False

    def _load_existing_state(self) -> None:
        """Lê a última linha por talhão do CSV existente para manter continuidade."""
        if not self._csv_path.exists():
            for f in self.fields:
                self._last[f] = self._default_state(f)
            return

        last_by_field: dict[str, dict] = {}
        with open(self._csv_path, newline="") as f:
            for row in csv.DictReader(f):
                fid = row.get("field_id", "").strip()
                if fid in self.fields:
                    last_by_field[fid] = {
                        "diseased_leaves_pct": float(row.get("diseased_leaves_pct", 10)),
                        "pest_type":           row.get("pest_type", "none").strip(),
                        "temperature_c":       float(row.get("temperature_c", 27)),
                        "humidity_pct":        float(row.get("humidity_pct", 65)),
                        "soil_moisture_pct":   float(row.get("soil_moisture_pct", 40)),
                    }

        for fid in self.fields:
            self._last[fid] = last_by_field.get(fid, self._default_state(fid))

    # ------------------------------------------------------------------
    # Saída no terminal
    # ------------------------------------------------------------------

    def _print_status(self, row: dict, spike_type: str | None) -> None:
        """Exibe uma linha de status no terminal para cada linha gerada."""
        dt_str = row.get("datetime", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        dis    = float(row["diseased_leaves_pct"])
        pest   = row["pest_type"]
        moist  = float(row["soil_moisture_pct"])

        if spike_type:
            label     = SPIKE_LABELS.get(spike_type, spike_type)
            indicator = _RED + label + _RESET
            dot       = _RED + "●" + _RESET
        else:
            indicator = _GREEN + "OK" + _RESET
            dot       = _GREEN + "●" + _RESET

        print(
            f"[{dt_str}] {row['field_id']} {dot}  "
            f"doença: {dis:.1f}%  "
            f"praga: {pest:<12}  "
            f"umidade solo: {moist:.0f}%  "
            f"{indicator}"
        )

    # ------------------------------------------------------------------
    # Auxiliares
    # ------------------------------------------------------------------

    @staticmethod
    def _clamp(value: float, lo: float, hi: float) -> float:
        return max(lo, min(hi, value))

    @staticmethod
    def _default_state(field_id: str) -> dict:
        return {
            "diseased_leaves_pct": 10.0,
            "pest_type":           "none",
            "temperature_c":       27.0,
            "humidity_pct":        65.0,
            "soil_moisture_pct":   40.0,
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Simulador ao Vivo AgroGuard")
    parser.add_argument("--interval", type=float, default=5.0,
                        help="Segundos entre linhas (padrão: 5)")
    parser.add_argument("--speed",    type=float, default=1.0,
                        help="Multiplicador de velocidade (divide o intervalo)")
    args = parser.parse_args()
    LiveSimulator(interval=args.interval, speed=args.speed).run()
