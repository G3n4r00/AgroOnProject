# AgroGuard — Sistema de Automação Agrícola
*Agricultural Automation System*

**Sistema de monitoramento de campo com simulação ao vivo, motor de decisão e painel interativo.**

---

## Início Rápido

```bash
# Execução completa — gera dados, roda o motor, abre o painel
python main.py --regenerate-data --serve
```

Abra o navegador em **http://localhost:8080/dashboard/index.html**

---

## Modo de Simulação ao Vivo

Inicie toda a pilha em tempo real com um único comando:

```bash
python main.py --live
```

Isso inicia três processos em paralelo:
- **Simulador** — anexa uma nova linha de sensor a cada 5 segundos
- **Motor ao vivo** — reavalia as regras de decisão a cada nova linha
- **Servidor do painel** — serve o painel com atualização automática

### Controles

| Ação | Como |
|------|------|
| Injetar um pico agora | Clique em "🔴 Acionar Pico" no cabeçalho do painel |
| Alterar velocidade do simulador | `python engine/simulator.py --speed 5` (5× mais rápido) |
| Executar apenas o simulador | `python engine/simulator.py --interval 3` |
| Executar apenas o motor ao vivo | `python engine/live_engine.py` |

### Como funciona

O simulador, o motor ao vivo e o painel são intencionalmente desacoplados:
- O simulador escreve apenas em `data/daily_readings.csv`
- O motor ao vivo lê o CSV, executa as regras e grava em `output/`
- O painel lê ambos os arquivos via `fetch()` a cada 5 segundos — sem WebSockets

Isso significa que qualquer componente pode ser parado e reiniciado independentemente.

### Execução de demonstração completa

```bash
python main.py --regenerate-data   # começar do zero
python main.py --live              # iniciar ao vivo
```

Abra o painel. Aguarde 10–15 segundos para o gráfico se estender. Clique em **🔴 Acionar Pico** e veja um alerta CRÍTICO ser disparado dentro de um ciclo de verificação.

---

## Regras de Decisão

| ID da Regra | Condição de Acionamento | Severidade |
|-------------|------------------------|------------|
| `INFESTATION_ALERT` | `diseased_leaves_pct > 30` | HIGH |
| `PEST_CONTROL_PLAN` | Mesmo tipo de praga detectado por 3+ dias consecutivos no mesmo talhão | HIGH |
| `IRRIGATION_NEEDED` | `soil_moisture_pct < 25` E `temperature_c > 30` E `irrigation_active == False` | MEDIUM |
| `HIGH_RISK_ALERT` | `diseased_leaves_pct > 20` E `pest_detected == True` E `humidity_pct > 70` | CRITICAL |
| `RECOVERY_NOTICE` | `diseased_leaves_pct < 10` E `pest_detected == False` E dia anterior teve alerta | LOW |

---

## Estrutura de Arquivos

```
agroguard/
├── data/
│   ├── daily_readings.csv        # 90 linhas de leituras diárias (30 dias × 3 talhões)
│   └── pest_history.json         # 90 registros de detecção de pragas
├── output/
│   ├── alerts/                   # Arquivos .txt de alertas gerados
│   ├── reports/                  # Arquivos .txt de relatórios de intervenção
│   └── action_log.json           # Log completo de ações (array JSON)
├── engine/
│   ├── data_generator.py         # Gerador de dados simulados
│   ├── decision_engine.py        # Avaliador de regras booleanas
│   ├── automation.py             # Gravador de arquivos + resumo no terminal
│   ├── simulator.py              # Simulador ao vivo (anexa linhas ao CSV)
│   └── live_engine.py            # Motor ao vivo (monitora CSV e reavalia regras)
├── dashboard/
│   └── index.html                # Painel web autossuficiente
├── main.py                       # Ponto de entrada CLI
└── requirements.txt              # Nenhum pacote de terceiros necessário
```

---

## Opções de CLI

| Flag | Efeito |
|------|--------|
| *(nenhuma)* | Executa o motor nos dados existentes e gera saídas |
| `--regenerate-data` | Regenera `daily_readings.csv` e `pest_history.json` antes de executar |
| `--serve` | Inicia o servidor HTTP na porta 8080 e abre o painel no navegador |
| `--live` | Inicia simulador, motor ao vivo e servidor simultaneamente |
| `--regenerate-data --serve` | Execução completa com painel ao vivo |

---

## Gerador de Dados

O gerador (`engine/data_generator.py`) é determinístico por padrão (`seed=42`) e produz:

- **90 linhas CSV** — 30 dias × 3 talhões (F1=soja, F2=milho, F3=trigo)
- **90 registros JSON** — uma entrada de log de pragas por talhão por dia

Inclui quatro casos extremos programados que garantem que todas as regras de decisão sejam acionadas:

| Caso Extremo | Aciona |
|--------------|--------|
| F2 dias 10–12: `pest_type=aphid` por três dias consecutivos | Regra 2 |
| F1 dia 20: `diseased=38%`, `pest=aphid`, `humidity=82%` | Regra 1 + Regra 4 |
| F3 dia 25: `soil_moisture=18%`, `temp=34°C`, `irrigation=False` | Regra 3 |
| F1 dia 21: `diseased=6%`, sem praga (dia após alerta das Regras 1/4) | Regra 5 |

### Personalizando o gerador

```python
from engine.data_generator import AgroDataGenerator

# Semente diferente, 60 dias, 4 talhões
gen = AgroDataGenerator(seed=99, num_days=60, fields=["F1", "F2", "F3", "F4"])
gen.generate_all()
```

---

## Seções do Painel

| Seção | Descrição |
|-------|-----------|
| **Cabeçalho** | Relógio ao vivo, índice de saúde da fazenda |
| **Cartões de Status dos Talhões** | Últimas leituras por talhão com minigrafico de doença dos últimos 7 dias |
| **Alertas Ativos** | Todos os alertas acionados ordenados por severidade |
| **Regras de Decisão** | Tabela de referência mostrando quais regras foram acionadas |
| **Tendência de Doença (30 dias)** | Gráfico SVG multi-linha com tooltip ao passar o mouse |
| **Relatórios de Intervenção** | Links para os arquivos `.txt` de relatórios gerados |

---

> Todos os dados são simulados. Nenhum sensor real é necessário.
