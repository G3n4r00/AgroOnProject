"""
AgroGuard — Ponto de entrada principal.

Uso:
  python main.py                              # Executa com dados existentes
  python main.py --regenerate-data            # Regenera todos os dados antes de executar
  python main.py --serve                      # Abre o painel no navegador após execução
  python main.py --regenerate-data --serve    # Execução completa com painel
  python main.py --live                       # Simulador + motor ao vivo + painel
"""

import argparse
import io
import subprocess
import sys
import webbrowser
from pathlib import Path

# Garante saída UTF-8 no Windows para exibir emojis corretamente
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

_BOLD   = "\033[1m"
_GREEN  = "\033[92m"
_CYAN   = "\033[96m"
_YELLOW = "\033[93m"
_RESET  = "\033[0m"


def main() -> None:
    parser = argparse.ArgumentParser(description="AgroGuard — Sistema de Automação Agrícola")
    parser.add_argument("--regenerate-data", action="store_true",
                        help="Regenera todos os dados simulados antes de executar")
    parser.add_argument("--serve", action="store_true",
                        help="Inicia o servidor HTTP e abre o painel no navegador")
    parser.add_argument("--live", action="store_true",
                        help="Inicia o simulador, o motor ao vivo e o servidor simultaneamente")
    args = parser.parse_args()

    import os
    project_root = Path(__file__).parent
    os.chdir(project_root)

    print(f"\n{_BOLD}{_GREEN}🌿 AgroGuard — Sistema de Automação Agrícola{_RESET}\n")

    # ── Modo ao vivo: inicia os três processos em paralelo ──────────
    if args.live:
        import time
        print(f"{_YELLOW}🔄 Iniciando modo de simulação ao vivo...{_RESET}")
        print(f"   → Simulador:       python engine/simulator.py")
        print(f"   → Motor ao vivo:   python engine/live_engine.py")
        print(f"   → Painel:          http://localhost:8080/dashboard/index.html\n")

        procs = [
            subprocess.Popen([sys.executable, "engine/simulator.py"]),
            subprocess.Popen([sys.executable, "engine/live_engine.py"]),
            subprocess.Popen([sys.executable, "-m", "http.server", "8080"]),
        ]

        time.sleep(1.5)
        webbrowser.open("http://localhost:8080/dashboard/index.html")

        print(f"\n{_BOLD}⚡ Modo ao vivo ativo. Pressione Ctrl+C para encerrar todos os processos.{_RESET}\n")
        try:
            for p in procs:
                p.wait()
        except KeyboardInterrupt:
            print(f"\n{_YELLOW}🛑 Encerrando todos os processos...{_RESET}")
            for p in procs:
                p.terminate()
            print(f"{_GREEN}✅ Encerrado.{_RESET}")
        return

    # ── Modo de lote padrão ─────────────────────────────────────────
    step  = 1
    total = 4 if not args.regenerate_data else 5

    if args.regenerate_data:
        print(f"{_CYAN}🌱 [{step}/{total}] Gerando dados simulados...{_RESET}")
        from engine.data_generator import AgroDataGenerator
        AgroDataGenerator().generate_all()
        step += 1

    print(f"{_CYAN}⚙️  [{step}/{total}] Executando motor de decisão...{_RESET}")
    from engine.decision_engine import DecisionEngine
    engine = DecisionEngine()
    results = engine.run()
    print(f"   → {len(results)} regra(s) acionada(s)")
    step += 1

    print(f"{_CYAN}📋 [{step}/{total}] Executando ações automatizadas...{_RESET}")
    from engine.automation import AutomationEngine
    auto = AutomationEngine(results, engine.pest_history)
    auto.run()
    step += 1

    if args.serve:
        print(f"{_CYAN}🌐 [{step}/{total}] Iniciando painel em http://localhost:8080/dashboard/index.html{_RESET}")
        webbrowser.open("http://localhost:8080/dashboard/index.html")
        try:
            subprocess.run([sys.executable, "-m", "http.server", "8080"])
        except KeyboardInterrupt:
            print("\n🛑 Servidor encerrado.")
    else:
        print(f"{_GREEN}✅ [{step}/{total}] Concluído. Execute com --serve para abrir o painel.{_RESET}\n")


if __name__ == "__main__":
    main()
