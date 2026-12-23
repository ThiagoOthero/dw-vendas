# dw-vendas

[![testes](https://github.com/ThiagoOthero/dw-vendas/actions/workflows/testes.yml/badge.svg)](https://github.com/ThiagoOthero/dw-vendas/actions/workflows/testes.yml)

Data warehouse de vendas em SQL Server, com carga incremental em Python. Junta duas fontes que não conversam entre si, os pedidos de um ERP e o cadastro de clientes de um CRM, e entrega as tabelas prontas para dashboard.

Os dados são fictícios e gerados pelo próprio projeto.

**[Abrir o dashboard](https://thiagoothero.github.io/dw-vendas/)**

[![Dashboard com faturamento, segmentos, produtos, curva ABC e estados](docs/dashboard.png)](https://thiagoothero.github.io/dw-vendas/)

## Como funciona

```mermaid
flowchart LR
    ERP["ERP: pedidos, itens, produtos"] --> STG[("staging")]
    CRM["CRM: clientes"] --> STG
    STG --> DIM[("dimensões")]
    STG --> FATO[("FatoVenda")]
    DIM --> FATO
    FATO --> CONF{"confere com a origem?"}
    CONF -->|sim| VW["dashboard"]
    CONF -->|não| RB["desfaz a carga"]
```

- **Incremental:** guarda a última alteração lida de cada fonte e só busca o que mudou depois dela.
- **Pode rodar de novo:** repetir a carga não duplica nem altera nada.
- **Histórico de cliente (SCD tipo 2):** se o cliente muda de segmento ou cidade, as vendas antigas continuam no segmento antigo.
- **Conferência:** compara itens e valor de cada pedido com a origem. Se não bater, a transação inteira é desfeita.
- **Dado ruim não some:** item com quantidade ou valor inválido vai para `etl.ItemRejeitado` com o motivo, e venda de cliente sem cadastro entra como "Não informado".

## Rodar

Precisa de Docker, Python 3.11 ou mais novo e o [ODBC Driver 18](https://learn.microsoft.com/sql/connect/odbc/download-odbc-driver-for-sql-server).

```bash
cp .env.example .env
docker compose up -d
pip install -r requirements.txt
export DW_SENHA='Estudo@Local2025'      # PowerShell: $env:DW_SENHA='Estudo@Local2025'

python -m etl.gerar_dados --ate 2025-06-30   # primeira exportação
python -m etl.carga
python -m etl.gerar_dados                    # exportação seguinte
python -m etl.carga                          # agora só entra o que mudou
```

O SQL Server leva alguns segundos para subir na primeira vez. A segunda carga lê 1.859 pedidos, de um total de 6 mil:

```
carga ok: 220 clientes, 57 produtos, 4253 pedidos, 9224 itens
carga ok: 8 clientes, 57 produtos, 1859 pedidos, 3989 itens
```

Para atualizar o dashboard com os dados do banco e abrir em `localhost:8000`:

```bash
python -m etl.exportar
python -m http.server -d docs
```

Os testes usam um banco separado (`dw_vendas_teste`), criado do zero a cada rodada:

```bash
python -m pytest
```

Para usar outro servidor, defina `DW_SERVIDOR`, `DW_USUARIO` e `DW_SENHA`. Sem senha, a conexão usa a autenticação do Windows. No LocalDB, defina também `DW_CRIPTOGRAFIA=no`.

## Modelo

`dw.FatoVenda` tem uma linha por item de pedido e se liga a `DimData`, `DimCliente` e `DimProduto`.

| View | Responde |
|---|---|
| `dw.vwFaturamentoMensal` | Quanto vendeu no mês, ticket médio e variação sobre o ano anterior |
| `dw.vwCurvaABC` | Quais produtos somam 80% do faturamento |
| `dw.vwFaturamentoSegmento` | Faturamento por segmento, com o segmento que o cliente tinha na data da venda |

## Pastas

```
etl/     leitura das fontes, carga, gerador de dados e exportação
docs/    dashboard em HTML e JavaScript, publicado no GitHub Pages
sql/     estrutura, procedures de dimensão e fato, views
tests/   testes da leitura e da carga num SQL Server de verdade
```

## Limites

- Pedido apagado na origem continua no fato: a carga só enxerga o que foi alterado, não o que sumiu.
- Se o cliente muda duas vezes entre uma carga e outra, só a última mudança vira histórico.
