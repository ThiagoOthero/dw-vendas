"""Carga incremental: arquivos -> staging -> dimensões -> fato -> conferência."""
import argparse
from pathlib import Path

from etl import fonte
from etl.banco import conectar, criar_banco


class ConferenciaError(Exception):
    pass


def _marca(cur, origem):
    linha = cur.execute("SELECT AtualizadoEm FROM etl.MarcaDagua WHERE Origem = ?", origem).fetchone()
    return linha[0] if linha else None


def _novos(linhas, marca):
    """Linhas alteradas desde a última carga. A data é a última coluna.

    Usa >= porque pode ter chegado outra alteração no mesmo segundo da marca;
    recarregar a mesma linha não muda o resultado. Linha sem data entra sempre.
    """
    return [l for l in linhas if marca is None or l[-1] is None or l[-1] >= marca]


def _gravar_marca(cur, origem, linhas):
    datas = [l[-1] for l in linhas if l[-1]]
    if datas:
        cur.execute(
            """MERGE etl.MarcaDagua AS destino
               USING (SELECT ? AS Origem, CONVERT(DATETIME2(0), ?) AS AtualizadoEm) AS origem
                  ON destino.Origem = origem.Origem
               WHEN MATCHED THEN UPDATE SET AtualizadoEm = origem.AtualizadoEm
               WHEN NOT MATCHED THEN INSERT (Origem, AtualizadoEm) VALUES (origem.Origem, origem.AtualizadoEm);""",
            origem, max(datas))


def _staging(cur, tabela, linhas):
    cur.execute(f"TRUNCATE TABLE stg.{tabela}")
    if linhas:
        cur.fast_executemany = True
        cur.executemany(f"INSERT stg.{tabela} VALUES ({','.join('?' * len(linhas[0]))})", linhas)


def carregar(pasta):
    """Roda a carga numa transação só: ou entra tudo, ou nada muda (nem a marca d'água)."""
    pasta = Path(pasta)
    log = conectar(autocommit=True)
    id_carga = log.execute(
        "INSERT etl.Carga (Inicio, Situacao) OUTPUT inserted.IdCarga VALUES (SYSDATETIME(), 'rodando')"
    ).fetchval()

    con = conectar()
    cur = con.cursor()
    try:
        clientes = _novos(fonte.clientes(pasta), _marca(cur, "crm_clientes"))
        produtos = _novos(fonte.produtos(pasta), _marca(cur, "erp_produtos"))
        pedidos = _novos(fonte.pedidos(pasta), _marca(cur, "erp_pedidos"))
        # item não tem data de alteração na origem: vem junto com o pedido
        ids = {p[0] for p in pedidos}
        itens = [i for i in fonte.itens(pasta) if i[0] in ids]

        _staging(cur, "Cliente", clientes)
        _staging(cur, "Produto", produtos)
        _staging(cur, "Pedido", pedidos)
        _staging(cur, "PedidoItem", itens)

        cur.execute("EXEC dw.CargaDimProduto")
        cur.execute("EXEC dw.CargaDimCliente")
        cur.execute("EXEC dw.CargaFatoVenda")

        diferencas = cur.execute("EXEC etl.Conferencia").fetchall()
        if diferencas:
            raise ConferenciaError(f"{len(diferencas)} pedido(s) não batem com a origem, ex.: {diferencas[0]}")

        _gravar_marca(cur, "crm_clientes", clientes)
        _gravar_marca(cur, "erp_produtos", produtos)
        _gravar_marca(cur, "erp_pedidos", pedidos)
        con.commit()
    except Exception as erro:
        con.rollback()
        log.execute("UPDATE etl.Carga SET Fim = SYSDATETIME(), Situacao = 'erro', Mensagem = ? WHERE IdCarga = ?",
                    str(erro)[:2000], id_carga)
        raise
    finally:
        con.close()

    log.execute("UPDATE etl.Carga SET Fim = SYSDATETIME(), Situacao = 'ok', Pedidos = ?, Itens = ? WHERE IdCarga = ?",
                len(ids), len(itens), id_carga)
    log.close()
    return {"clientes": len(clientes), "produtos": len(produtos), "pedidos": len(ids), "itens": len(itens)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pasta", default="dados", help="pasta com os arquivos de origem")
    args = parser.parse_args()

    criar_banco()
    total = carregar(args.pasta)
    print("carga ok:", ", ".join(f"{qtd} {nome}" for nome, qtd in total.items()))
