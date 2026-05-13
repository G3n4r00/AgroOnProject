"""
AgroGuard — Motor de Decisão
Carrega dados de campo e avalia 5 regras de monitoramento.
Execução direta: python engine/decision_engine.py
"""

import csv
import json
from datetime import date, datetime, timedelta
from pathlib import Path


class DecisionEngine:
    """Lê daily_readings.csv e pest_history.json e aciona as regras de decisão."""

    def __init__(
        self,
        csv_path: str = "data/daily_readings.csv",
        json_path: str = "data/pest_history.json",
    ):
        self._csv_path = Path(csv_path)
        self._json_path = Path(json_path)
        self.readings: list[dict] = []
        self.pest_history: list[dict] = []
        self.triggered: list[dict] = []

    # ------------------------------------------------------------------
    # API pública
    # ------------------------------------------------------------------

    def run(self) -> list[dict]:
        """Carrega os dados, avalia todas as regras e retorna a lista de ações."""
        self.load_data()
        self._evaluate_all()
        return self.triggered

    # ------------------------------------------------------------------
    # Carregamento de dados
    # ------------------------------------------------------------------

    def load_data(self) -> None:
        """Lê o CSV em self.readings e o JSON em self.pest_history."""
        self.readings = self._load_csv()
        self.pest_history = self._load_json()

    def _load_csv(self) -> list[dict]:
        rows = []
        with open(self._csv_path, newline="") as f:
            for row in csv.DictReader(f):
                rows.append({
                    "datetime":           row["datetime"].strip(),
                    "field_id":           row["field_id"].strip(),
                    "crop_type":          row["crop_type"].strip(),
                    "healthy_leaves_pct": float(row["healthy_leaves_pct"]),
                    "diseased_leaves_pct": float(row["diseased_leaves_pct"]),
                    "pest_detected":      row["pest_detected"].strip().lower() == "true",
                    "pest_type":          row["pest_type"].strip(),
                    "temperature_c":      float(row["temperature_c"]),
                    "humidity_pct":       float(row["humidity_pct"]),
                    "soil_moisture_pct":  float(row["soil_moisture_pct"]),
                    "irrigation_active":  row["irrigation_active"].strip().lower() == "true",
                })
        # Ordena por talhão e depois por data/hora para processamento determinístico
        rows.sort(key=lambda r: (r["field_id"], r["datetime"]))
        return rows

    def _load_json(self) -> list[dict]:
        with open(self._json_path) as f:
            return json.load(f)

    # ------------------------------------------------------------------
    # Avaliação das regras
    # ------------------------------------------------------------------

    def _evaluate_all(self) -> None:
        """Avalia todas as regras em todos os talhões."""
        self.triggered = []
        # Armazena (field_id, data_calendário) dos eventos já alertados
        alerted_field_dates: set[tuple[str, str]] = set()

        for field_id, field_rows in self._group_by_field().items():
            # Regra 2 opera sobre a sequência completa do talhão
            self._eval_rule2(field_rows, alerted_field_dates)

            for row in field_rows:
                # Regras 1, 3, 4 — nível de linha
                self._eval_rule1(row, alerted_field_dates)
                self._eval_rule3(row)
                self._eval_rule4(row, alerted_field_dates)

                # Regra 5 precisa saber se o dia anterior teve alerta
                prev_date = self._prev_date_str(row["datetime"])
                prev_had_alert = (row["field_id"], prev_date) in alerted_field_dates
                self._eval_rule5(row, prev_had_alert)

        # Ordenação estável: cronológica dentro de cada talhão
        self.triggered.sort(key=lambda a: (a["field_id"], a["datetime"]))

    def _group_by_field(self) -> dict[str, list[dict]]:
        """Retorna {field_id: [linhas ordenadas por data/hora]}."""
        groups: dict[str, list[dict]] = {}
        for row in self.readings:
            groups.setdefault(row["field_id"], []).append(row)
        for rows in groups.values():
            rows.sort(key=lambda r: r["datetime"])
        return groups

    @staticmethod
    def _date_part(dt_str: str) -> str:
        """Extrai a parte da data (YYYY-MM-DD) de uma string de data/hora."""
        return dt_str.split(" ")[0]

    # ------------------------------------------------------------------
    # Regra 1 — Alerta de Infestação
    # ------------------------------------------------------------------

    def _eval_rule1(self, row: dict, alerted: set) -> None:
        """Regra 1: diseased_leaves_pct > 30 → INFESTATION_ALERT (HIGH)."""
        if row["diseased_leaves_pct"] > 30:
            action = self._make_action(
                "INFESTATION_ALERT",
                "HIGH",
                f"Nível de doença em {row['diseased_leaves_pct']:.1f}% — limite de infestação ultrapassado.",
                row,
            )
            self.triggered.append(action)
            alerted.add((row["field_id"], self._date_part(row["datetime"])))

    # ------------------------------------------------------------------
    # Regra 2 — Plano de Controle de Pragas Consecutivo
    # ------------------------------------------------------------------

    def _eval_rule2(self, field_rows: list[dict], alerted: set) -> None:
        """Regra 2: mesma praga (não 'none') por 3+ dias consecutivos → PEST_CONTROL_PLAN (HIGH)."""
        n = len(field_rows)
        # Rastreia datas já acionadas para não repetir o mesmo evento
        triggered_dates: set[str] = set()

        for i in range(n - 2):
            p0 = field_rows[i]["pest_type"]
            p1 = field_rows[i + 1]["pest_type"]
            p2 = field_rows[i + 2]["pest_type"]

            if p0 == p1 == p2 and p0 != "none":
                trigger_row = field_rows[i + 2]
                # Usa a data calendário para evitar duplicatas no mesmo dia
                trigger_date = self._date_part(trigger_row["datetime"])
                if trigger_date not in triggered_dates:
                    triggered_dates.add(trigger_date)
                    pest_pt = _pest_name_pt(p0)
                    action = self._make_action(
                        "PEST_CONTROL_PLAN",
                        "HIGH",
                        f"{pest_pt} detectado(a) por 3 dias consecutivos. Acionar plano de controle de pragas.",
                        trigger_row,
                    )
                    self.triggered.append(action)
                    alerted.add((trigger_row["field_id"], trigger_date))

    # ------------------------------------------------------------------
    # Regra 3 — Recomendação de Irrigação
    # ------------------------------------------------------------------

    def _eval_rule3(self, row: dict) -> None:
        """Regra 3: umidade solo < 25 E temp > 30 E irrigação desligada → IRRIGATION_NEEDED (MEDIUM)."""
        if (
            row["soil_moisture_pct"] < 25
            and row["temperature_c"] > 30
            and not row["irrigation_active"]
        ):
            action = self._make_action(
                "IRRIGATION_NEEDED",
                "MEDIUM",
                f"Umidade do solo em {row['soil_moisture_pct']:.1f}% com temperatura {row['temperature_c']:.1f}°C. Irrigação recomendada.",
                row,
            )
            self.triggered.append(action)

    # ------------------------------------------------------------------
    # Regra 4 — Alerta de Alto Risco Combinado
    # ------------------------------------------------------------------

    def _eval_rule4(self, row: dict, alerted: set) -> None:
        """Regra 4: doença > 20 E praga detectada E umidade > 70 → HIGH_RISK_ALERT (CRITICAL)."""
        if (
            row["diseased_leaves_pct"] > 20
            and row["pest_detected"]
            and row["humidity_pct"] > 70
        ):
            action = self._make_action(
                "HIGH_RISK_ALERT",
                "CRITICAL",
                (
                    f"Alta carga de doença ({row['diseased_leaves_pct']:.1f}%) + praga detectada"
                    f" + umidade elevada ({row['humidity_pct']:.1f}%). Ação imediata necessária."
                ),
                row,
            )
            self.triggered.append(action)
            alerted.add((row["field_id"], self._date_part(row["datetime"])))

    # ------------------------------------------------------------------
    # Regra 5 — Aviso de Recuperação
    # ------------------------------------------------------------------

    def _eval_rule5(self, row: dict, prev_had_alert: bool) -> None:
        """Regra 5: doença < 10 E sem pragas E dia anterior teve alerta → RECOVERY_NOTICE (LOW)."""
        if (
            row["diseased_leaves_pct"] < 10
            and not row["pest_detected"]
            and prev_had_alert
        ):
            action = self._make_action(
                "RECOVERY_NOTICE",
                "LOW",
                f"Nível de doença normalizado em {row['diseased_leaves_pct']:.1f}%. Sem pragas detectadas. Talhão em recuperação.",
                row,
            )
            self.triggered.append(action)

    # ------------------------------------------------------------------
    # Auxiliares
    # ------------------------------------------------------------------

    def _make_action(self, rule_id: str, severity: str, message: str, row: dict) -> dict:
        """Constrói um dicionário padronizado de ação acionada."""
        return {
            "datetime": row["datetime"],
            "field_id": row["field_id"],
            "rule_id": rule_id,
            "severity": severity,
            "message": message,
            "data_snapshot": {
                "crop_type":           row["crop_type"],
                "diseased_leaves_pct": row["diseased_leaves_pct"],
                "pest_detected":       row["pest_detected"],
                "pest_type":           row["pest_type"],
                "temperature_c":       row["temperature_c"],
                "humidity_pct":        row["humidity_pct"],
                "soil_moisture_pct":   row["soil_moisture_pct"],
                "irrigation_active":   row["irrigation_active"],
            },
        }

    @staticmethod
    def _prev_date_str(dt_str: str) -> str:
        """Retorna a data calendário do dia anterior à data/hora fornecida."""
        d = date.fromisoformat(dt_str.split(" ")[0])
        return (d - timedelta(days=1)).isoformat()


def _pest_name_pt(pest: str) -> str:
    """Traduz o nome da praga para português."""
    names = {
        "aphid":       "Afídeo",
        "whitefly":    "Mosca-branca",
        "spider_mite": "Ácaro-rajado",
    }
    return names.get(pest, pest.capitalize())


if __name__ == "__main__":
    engine = DecisionEngine()
    results = engine.run()
    for r in results:
        print(f"[{r['severity']:8s}] {r['datetime']}  {r['field_id']}  {r['rule_id']:20s}  {r['message']}")
    print(f"\nTotal de acionamentos: {len(results)}")
