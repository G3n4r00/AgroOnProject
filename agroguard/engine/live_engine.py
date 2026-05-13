"""
AgroGuard — Motor ao Vivo
Monitora o arquivo daily_readings.csv por novas linhas e reavalia
as regras de decisão automaticamente.

Uso:
    python engine/live_engine.py
"""

import io
import json
import sys
import time
from pathlib import Path

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

_RESET  = "\033[0m"
_GREEN  = "\033[92m"
_YELLOW = "\033[93m"
_CYAN   = "\033[96m"
_BOLD   = "\033[1m"


class LiveEngine:
    """Verifica o CSV por novas linhas e re-executa os motores de decisão e automação."""

    def __init__(self, csv_path: str = "data/daily_readings.csv", poll_interval: float = 3.0):
        self._root      = Path(__file__).parent.parent
        self._csv_path  = self._root / csv_path
        self._log_path  = self._root / "output" / "action_log.json"
        self.poll_interval  = poll_interval
        self.last_row_count = 0

    # ------------------------------------------------------------------
    # Método principal
    # ------------------------------------------------------------------

    def run(self) -> None:
        """Loop principal — verifica o CSV e aciona o motor quando o número de linhas aumenta."""
        print(f"{_BOLD}{_GREEN}Motor ao Vivo AgroGuard iniciado{_RESET}  "
              f"(verificação a cada {self.poll_interval}s)")
        print(f"{_CYAN}Pressione Ctrl+C para encerrar.{_RESET}\n")

        # Inicializa a linha de base para não reprocessar dados existentes
        self.last_row_count = self._count_rows()
        print(f"[início] Base: {self.last_row_count} linhas existentes no CSV\n")

        spike_req = self._root / "output" / ".spike_trigger_request"
        spike_dst = self._root / "output" / ".spike_trigger"

        try:
            while True:
                time.sleep(self.poll_interval)

                # Encaminha solicitações de pico do painel para o simulador
                if spike_req.exists():
                    try:
                        spike_req.unlink()
                        spike_dst.touch()
                        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {_YELLOW}Solicitação de pico encaminhada ao simulador{_RESET}")
                    except OSError:
                        pass

                new_count = self._count_rows()
                if new_count > self.last_row_count:
                    added = new_count - self.last_row_count
                    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {_YELLOW}+{added} nova(s) leitura(s){_RESET} detectada(s) — executando motor…")
                    self._process_new_rows(new_count)
                    self.last_row_count = new_count
        except KeyboardInterrupt:
            print(f"\n{_YELLOW}Motor ao vivo encerrado.{_RESET}")

    # ------------------------------------------------------------------
    # Métodos internos
    # ------------------------------------------------------------------

    def _count_rows(self) -> int:
        """Conta as linhas de dados (sem o cabeçalho) no CSV. Retorna 0 se o arquivo não existir."""
        if not self._csv_path.exists():
            return 0
        count = 0
        with open(self._csv_path, newline="") as f:
            for i, _ in enumerate(f):
                if i > 0:  # ignora o cabeçalho
                    count += 1
        return count

    def _process_new_rows(self, new_count: int) -> None:
        """Executa os motores de decisão e automação, ignorando entradas já registradas."""
        import os
        os.chdir(self._root)

        # Carrega o log existente para deduplicação
        existing_log = self._load_existing_log()

        from engine.decision_engine import DecisionEngine
        from engine.automation import AutomationEngine

        engine = DecisionEngine()
        results = engine.run()

        auto = AutomationEngine(results, engine.pest_history, existing_log=existing_log)
        auto.run(silent=True)  # suprime o resumo a cada verificação

        # Exibe apenas os novos alertas registrados
        new_log = self._load_existing_log()
        net_new = len(new_log) - len(existing_log)
        if net_new > 0:
            print(f"  → {_GREEN}{net_new} novo(s) alerta(s) registrado(s){_RESET}")
        else:
            print("  → nenhum novo alerta")

    def _load_existing_log(self) -> list[dict]:
        """Retorna o conteúdo atual do action_log.json ou [] se ausente."""
        if not self._log_path.exists():
            return []
        try:
            with open(self._log_path) as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return []


if __name__ == "__main__":
    LiveEngine().run()
