"""
AgroGuard — Motor de Automação
Executa ações com base nas decisões acionadas.
Grava arquivos de alerta/relatório, mantém action_log.json e exibe resumo ANSI.
"""

import io
import json
import sys
from datetime import datetime, date, timedelta
from pathlib import Path

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")


# Códigos de cor ANSI
_RESET  = "\033[0m"
_BOLD   = "\033[1m"
_RED    = "\033[91m"
_ORANGE = "\033[38;5;208m"
_YELLOW = "\033[93m"
_GREEN  = "\033[92m"
_CYAN   = "\033[96m"

# Planos de intervenção por tipo de praga
INTERVENTION_PLANS = {
    "aphid":       "Aplicar óleo de neem ou piretroide. Reinspecionar em 48h.",
    "whitefly":    "Instalar armadilhas adesivas amarelas. Aplicar sabão inseticida.",
    "spider_mite": "Aplicar acaricida. Aumentar umidade ao redor da cultura.",
}
DEFAULT_PLAN = "Inspecionar manualmente e consultar agrônomo."

# Ações recomendadas por tipo de praga nos alertas
ALERT_ACTIONS = {
    "aphid":       "Aplicar inseticida direcionado (classe piretroide). Reinspecionar em 48h.",
    "whitefly":    "Instalar armadilhas adesivas amarelas + sabão inseticida. Reinspecionar em 72h.",
    "spider_mite": "Aplicar acaricida. Elevar umidade ambiente. Reinspecionar em 48h.",
}
DEFAULT_ALERT_ACTION = "Inspecionar as linhas afetadas. Consultar agrônomo imediatamente."

# Tradução dos nomes de culturas
CROP_MAP_PT = {"F1": "soja", "F2": "milho", "F3": "trigo"}


class AutomationEngine:
    """Recebe ações de decisão acionadas e executa respostas em arquivo/log/terminal."""

    def __init__(
        self,
        triggered_actions: list[dict],
        pest_history: list[dict],
        existing_log: list[dict] | None = None,
    ):
        self.actions = triggered_actions
        self.pest_history = pest_history
        # Inicializa o log com entradas pré-existentes para deduplicação e acumulação
        self.log: list[dict] = list(existing_log or [])
        self.existing_keys: set[tuple] = {
            (e["field_id"], e["rule_id"], e.get("event_datetime", e.get("date", "")))
            for e in self.log
        }

        root = Path(__file__).parent.parent
        self._alerts_dir  = root / "output" / "alerts"
        self._reports_dir = root / "output" / "reports"
        self._log_path    = root / "output" / "action_log.json"

        self._alerts_dir.mkdir(parents=True, exist_ok=True)
        self._reports_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # API pública
    # ------------------------------------------------------------------

    def run(self, silent: bool = False) -> None:
        """Processa todas as ações, grava arquivos, salva log e exibe resumo."""
        handlers = {
            "INFESTATION_ALERT": self._handle_infestation_alert,
            "PEST_CONTROL_PLAN": self._handle_pest_control_plan,
            "IRRIGATION_NEEDED": self._handle_irrigation_needed,
            "HIGH_RISK_ALERT":   self._handle_high_risk_alert,
            "RECOVERY_NOTICE":   self._handle_recovery_notice,
        }

        for action in self.actions:
            if self._is_duplicate(action):
                continue
            handler = handlers.get(action["rule_id"])
            if handler:
                handler(action)

        self._save_action_log()
        if not silent:
            self._print_summary()

    def _is_duplicate(self, action: dict) -> bool:
        """Retorna True se (field_id, rule_id, event_datetime) já existe no log."""
        key = (action["field_id"], action["rule_id"], action["datetime"])
        return key in self.existing_keys

    # ------------------------------------------------------------------
    # Manipuladores de regras
    # ------------------------------------------------------------------

    def _handle_infestation_alert(self, action: dict) -> None:
        """Regra 1 — grava arquivo de alerta de infestação."""
        pest = action["data_snapshot"].get("pest_type", "unknown")
        recommended = ALERT_ACTIONS.get(pest, DEFAULT_ALERT_ACTION)
        content = self._format_alert(action, "INFESTATION_ALERT (Regra 1)", recommended)
        file_path = self._write_alert_file(action, content)
        self._log_entry(action, "alerta_criado", str(file_path))

    def _handle_pest_control_plan(self, action: dict) -> None:
        """Regra 2 — grava relatório de intervenção por pragas consecutivas."""
        content = self._format_report(action)
        file_path = self._write_report_file(action, content)
        self._log_entry(action, "relatorio_criado", str(file_path))

    def _handle_irrigation_needed(self, action: dict) -> None:
        """Regra 3 — grava arquivo de alerta de necessidade de irrigação."""
        recommended = "Acionar sistema de irrigação imediatamente. Verificar umidade do solo em 6h."
        content = self._format_alert(action, "IRRIGATION_NEEDED (Regra 3)", recommended)
        file_path = self._write_alert_file(action, content)
        self._log_entry(action, "alerta_criado", str(file_path))

    def _handle_high_risk_alert(self, action: dict) -> None:
        """Regra 4 — grava arquivo de alerta CRÍTICO de alto risco."""
        pest = action["data_snapshot"].get("pest_type", "unknown")
        recommended = f"Aplicar fungicida + {ALERT_ACTIONS.get(pest, DEFAULT_ALERT_ACTION)} Isolar linhas afetadas."
        content = self._format_alert(action, "HIGH_RISK_ALERT (Regra 4)", recommended)
        file_path = self._write_alert_file(action, content)
        self._log_entry(action, "alerta_criado", str(file_path))

    def _handle_recovery_notice(self, action: dict) -> None:
        """Regra 5 — registra recuperação no log; nenhum arquivo necessário."""
        self._log_entry(action, "aviso_recuperacao_registrado", "")

    # ------------------------------------------------------------------
    # Gravação de arquivos
    # ------------------------------------------------------------------

    def _write_alert_file(self, action: dict, content: str) -> Path:
        date_part = action["datetime"].split(" ")[0]
        filename = f"alert_{action['field_id']}_{date_part}.txt"
        path = self._alerts_dir / filename
        path.write_text(content, encoding="utf-8")
        return Path("output/alerts") / filename

    def _write_report_file(self, action: dict, content: str) -> Path:
        date_part = action["datetime"].split(" ")[0]
        filename = f"report_{action['field_id']}_{date_part}.txt"
        path = self._reports_dir / filename
        path.write_text(content, encoding="utf-8")
        return Path("output/reports") / filename

    # ------------------------------------------------------------------
    # Formatadores de conteúdo
    # ------------------------------------------------------------------

    def _format_alert(self, action: dict, rule_label: str, recommended: str) -> str:
        snap = action["data_snapshot"]
        crop = CROP_MAP_PT.get(action["field_id"], snap.get("crop_type", "unknown"))
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        return (
            "=== ALERTA AGROGUARD ===\n"
            f"Data e hora  : {action['datetime']}\n"
            f"Talhão       : {action['field_id']}\n"
            f"Cultura      : {crop}\n"
            f"Regra        : {rule_label}\n"
            f"Severidade   : {action['severity']}\n"
            f"Mensagem     : {action['message']}\n"
            f"Ação         : {recommended}\n"
            f"Gerado em    : {now_str}\n"
            "========================\n"
        )

    def _format_report(self, action: dict) -> str:
        snap = action["data_snapshot"]
        crop = CROP_MAP_PT.get(action["field_id"], snap.get("crop_type", "unknown"))
        pest = snap.get("pest_type", "unknown")
        plan = self._intervention_plan(pest)
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # Próxima inspeção = 2 dias após a data do evento
        date_part = action["datetime"].split(" ")[0]
        next_inspection = (date.fromisoformat(date_part) + timedelta(days=2)).isoformat()

        history_lines = self._format_history_block(action["field_id"], action["datetime"])
        pest_pt = _pest_name_pt(pest)

        return (
            "=== RELATÓRIO DE INTERVENÇÃO AGROGUARD ===\n"
            f"Data e hora    : {action['datetime']}\n"
            f"Talhão         : {action['field_id']}\n"
            f"Cultura        : {crop}\n"
            f"Acionamento    : PEST_CONTROL_PLAN (Regra 2)\n"
            f"Praga          : {pest_pt} (detectado(a) por 3 dias consecutivos)\n"
            "\n"
            "--- Histórico de Pragas (últimos 7 dias) ---\n"
            f"{history_lines}\n"
            "\n"
            "--- Plano de Intervenção ---\n"
            f"{plan}\n"
            f"Próxima inspeção programada: {next_inspection}\n"
            "\n"
            f"Gerado em: {now_str}\n"
            "==========================================\n"
        )

    def _format_history_block(self, field_id: str, end_dt: str) -> str:
        records = self._get_field_pest_history(field_id, end_dt, days=7)
        lines = []
        for r in records:
            dt_val = r.get("datetime", r.get("date", ""))
            lines.append(
                f"{dt_val} | {r['field_id']} | {r['pest_type']:<12} | severidade: {r['severity']}"
            )
        return "\n".join(lines) if lines else "(sem histórico disponível)"

    # ------------------------------------------------------------------
    # Log de ações
    # ------------------------------------------------------------------

    def _log_entry(self, action: dict, action_taken: str, file_path: str) -> None:
        entry = {
            "timestamp":      datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "event_datetime": action["datetime"],
            "field_id":       action["field_id"],
            "rule_id":        action["rule_id"],
            "severity":       action["severity"],
            "action_taken":   action_taken,
            "file":           file_path,
            "message":        action["message"],
        }
        self.log.append(entry)
        # Registra para deduplicação no mesmo ciclo de execução
        self.existing_keys.add((action["field_id"], action["rule_id"], action["datetime"]))

    def _save_action_log(self) -> None:
        with open(self._log_path, "w") as f:
            json.dump(self.log, f, indent=2, ensure_ascii=False)

    # ------------------------------------------------------------------
    # Resumo no terminal
    # ------------------------------------------------------------------

    def _print_summary(self) -> None:
        counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
        fields_with_issues: set[str] = set()

        for entry in self.log:
            sev = entry["severity"]
            counts[sev] = counts.get(sev, 0) + 1
            if sev != "LOW":
                fields_with_issues.add(entry["field_id"])

        # Índice de Saúde da Fazenda
        score = 100
        score -= counts.get("CRITICAL", 0) * 5
        score -= counts.get("HIGH", 0) * 2
        score -= counts.get("MEDIUM", 0) * 1
        score += counts.get("LOW", 0) * 1
        score = max(0, score)

        fields_str = ", ".join(sorted(fields_with_issues)) if fields_with_issues else "nenhum"

        width = 44
        border_top = "╔" + "═" * width + "╗"
        border_mid = "╠" + "═" * width + "╣"
        border_bot = "╚" + "═" * width + "╝"

        def row(text: str) -> str:
            pad = width - len(text) - 2
            return "║ " + text + " " * pad + " ║"

        c_crit = counts["CRITICAL"]
        c_high = counts["HIGH"]
        c_med  = counts["MEDIUM"]
        c_low  = counts["LOW"]

        print(f"\n{_BOLD}{border_top}{_RESET}")
        print(f"{_BOLD}{row('    AGROGUARD — RESUMO DA EXECUÇÃO      ')}{_RESET}")
        print(f"{_BOLD}{border_mid}{_RESET}")
        print(f"{_BOLD}{row(_RED    + f'CRÍTICO  : {c_crit}' + _RESET + _BOLD)}{_RESET}")
        print(f"{_BOLD}{row(_ORANGE + f'ALTO     : {c_high}' + _RESET + _BOLD)}{_RESET}")
        print(f"{_BOLD}{row(_YELLOW + f'MÉDIO    : {c_med}'  + _RESET + _BOLD)}{_RESET}")
        print(f"{_BOLD}{row(_GREEN  + f'BAIXO    : {c_low}'  + _RESET + _BOLD)}{_RESET}")
        print(f"{_BOLD}{row('')}{_RESET}")
        print(f"{_BOLD}{row(f'Talhões que precisam de ação: {fields_str}')}{_RESET}")
        print(f"{_BOLD}{row(f'Índice de Saúde da Fazenda: {score}/100')}{_RESET}")
        print(f"{_BOLD}{border_bot}{_RESET}\n")

    # ------------------------------------------------------------------
    # Auxiliares
    # ------------------------------------------------------------------

    def _get_field_pest_history(self, field_id: str, end_dt: str, days: int = 7) -> list[dict]:
        """Retorna os últimos N dias de histórico de pragas de um talhão até end_dt."""
        end = date.fromisoformat(end_dt.split(" ")[0])
        start = end - timedelta(days=days - 1)
        result = [
            r for r in self.pest_history
            if r["field_id"] == field_id
            and start <= date.fromisoformat(r.get("datetime", r.get("date", "")).split(" ")[0]) <= end
        ]
        result.sort(key=lambda r: r.get("datetime", r.get("date", "")))
        return result

    def _intervention_plan(self, pest_type: str) -> str:
        """Retorna orientação de intervenção específica para o tipo de praga."""
        return INTERVENTION_PLANS.get(pest_type, DEFAULT_PLAN)


def _pest_name_pt(pest: str) -> str:
    """Traduz o nome da praga para português."""
    names = {
        "aphid":       "Afídeo",
        "whitefly":    "Mosca-branca",
        "spider_mite": "Ácaro-rajado",
    }
    return names.get(pest, pest.capitalize())
