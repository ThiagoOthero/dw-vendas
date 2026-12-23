"""Testes da carga num SQL Server de verdade, com arquivos pequenos escritos à mão."""
import pytest

from etl import carga, gerar_dados
from etl.banco import conectar, criar_banco, nome_banco
from etl.exportar import exportar as exportar_painel

CLIENTES = ["C1,Loja Um,Varejo,Santos,SP,2024-01-01T08:00:00", "C2,Loja Dois,Atacado,Recife,PE,2024-01-01T08:00:00"]
PRODUTOS = ["P1;Mesa;Escritório;01/01/2024 08:00:00", "P2;Mouse;Informática;01/01/2024 08:00:00"]
PEDIDOS = ["1;C1;10/01/2025;Faturado;11/01/2025 09:00:00", "2;C2;12/01/2025;Aberto;12/01/2025 09:00:00"]
ITENS = ["1;1;P1;2;100,00;20,00", "1;2;P2;1;50,00;0,00", "2;1;P2;3;50,00;0,00"]


@pytest.fixture(scope="session")
def servidor():
    """Recria o banco de teste uma vez por rodada."""
    assert nome_banco() == "dw_vendas_teste"
    con = conectar("master", autocommit=True)
    con.execute("""IF DB_ID('dw_vendas_teste') IS NOT NULL
                   BEGIN
                       ALTER DATABASE dw_vendas_teste SET SINGLE_USER WITH ROLLBACK IMMEDIATE;
                       DROP DATABASE dw_vendas_teste;
                   END""")
    con.close()
    criar_banco()


@pytest.fixture
def banco(servidor):
    con = conectar(autocommit=True)
    for tabela in ("dw.FatoVenda", "etl.MarcaDagua", "etl.ItemRejeitado", "etl.Carga"):
        con.execute(f"DELETE {tabela}")
    con.execute("DELETE dw.DimCliente WHERE SkCliente > 0")
    con.execute("DELETE dw.DimProduto WHERE SkProduto > 0")
    yield con
    con.close()


@pytest.fixture
def exportar(tmp_path):
    def _exportar(clientes=CLIENTES, produtos=PRODUTOS, pedidos=PEDIDOS, itens=ITENS):
        for nome, codificacao, cabecalho, linhas in [
            ("crm_clientes.csv", "utf-8", "id,nome,segmento,cidade,uf,updated_at", clientes),
            ("erp_produtos.csv", "latin-1", "CODIGO;DESCRICAO;GRUPO;ALTERACAO", produtos),
            ("erp_pedidos.csv", "latin-1", "PEDIDO;CLIENTE;EMISSAO;STATUS;ALTERACAO", pedidos),
            ("erp_itens.csv", "latin-1", "PEDIDO;ITEM;PRODUTO;QTD;VLUNIT;DESCONTO", itens),
        ]:
            (tmp_path / nome).write_text("\n".join([cabecalho, *linhas]), encoding=codificacao)
        return tmp_path
    return _exportar


def fato(con):
    return [tuple(l) for l in con.execute(
        """SELECT f.IdPedido, f.NrItem, c.Nome, c.Segmento, p.Descricao, f.Status, CONVERT(FLOAT, f.VlLiquido)
           FROM dw.FatoVenda f
           JOIN dw.DimCliente c ON c.SkCliente = f.SkCliente
           JOIN dw.DimProduto p ON p.SkProduto = f.SkProduto
           ORDER BY f.IdPedido, f.NrItem""")]


def test_primeira_carga(banco, exportar):
    carga.carregar(exportar())
    assert fato(banco) == [
        ("1", 1, "Loja Um", "Varejo", "Mesa", "Faturado", 180.0),
        ("1", 2, "Loja Um", "Varejo", "Mouse", "Faturado", 50.0),
        ("2", 1, "Loja Dois", "Atacado", "Mouse", "Aberto", 150.0),
    ]


def test_rodar_de_novo_nao_duplica(banco, exportar):
    pasta = exportar()
    carga.carregar(pasta)
    antes = fato(banco)
    carga.carregar(pasta)
    assert fato(banco) == antes
    assert banco.execute("SELECT COUNT(*) FROM dw.DimCliente WHERE SkCliente > 0").fetchval() == 2


def test_segunda_carga_so_le_o_que_mudou(banco, exportar):
    carga.carregar(exportar())
    faturado = "2;C2;12/01/2025;Faturado;15/01/2025 10:00:00"
    total = carga.carregar(exportar(pedidos=[PEDIDOS[0], faturado]))
    assert (total["pedidos"], total["itens"]) == (1, 1)
    assert fato(banco)[2][5] == "Faturado"


def test_historico_do_cliente(banco, exportar):
    carga.carregar(exportar())
    mudou = "C1,Loja Um,Indústria,Curitiba,PR,2025-03-01T09:00:00"
    novo = "3;C1;05/03/2025;Faturado;06/03/2025 09:00:00"
    carga.carregar(exportar(clientes=[mudou, CLIENTES[1]], pedidos=[*PEDIDOS, novo],
                            itens=[*ITENS, "3;1;P1;1;100,00;0,00"]))
    segmento = {(l[0], l[1]): l[3] for l in fato(banco)}
    assert segmento[("1", 1)] == "Varejo"
    assert segmento[("3", 1)] == "Indústria"
    versoes = banco.execute("""SELECT CONVERT(CHAR(10), ValidoDe, 126), CONVERT(CHAR(10), ValidoAte, 126), Atual
                               FROM dw.DimCliente WHERE IdCliente = 'C1' ORDER BY ValidoDe""").fetchall()
    assert [tuple(v) for v in versoes] == [("1900-01-01", "2025-03-01", False), ("2025-03-01", "9999-12-31", True)]


def test_item_removido_do_pedido_sai_do_fato(banco, exportar):
    carga.carregar(exportar())
    alterado = "1;C1;10/01/2025;Faturado;20/01/2025 09:00:00"
    carga.carregar(exportar(pedidos=[alterado, PEDIDOS[1]], itens=[ITENS[0], ITENS[2]]))
    assert [(l[0], l[1]) for l in fato(banco)] == [("1", 1), ("2", 1)]


def test_cliente_sem_cadastro_e_item_invalido(banco, exportar):
    carga.carregar(exportar(pedidos=["9;C404;10/01/2025;Faturado;11/01/2025 09:00:00"],
                            itens=["9;1;P1;1;10,00;0,00", "9;2;P1;0;10,00;0,00"]))
    assert fato(banco) == [("9", 1, "Não informado", "Não informado", "Mesa", "Faturado", 10.0)]
    rejeitado = banco.execute("SELECT IdPedido, NrItem, Motivo FROM etl.ItemRejeitado").fetchall()
    assert [tuple(r) for r in rejeitado] == [("9", 2, "quantidade invalida")]


def test_erro_desfaz_a_carga_inteira(banco, exportar):
    carga.carregar(exportar())
    antes = fato(banco)
    # o mesmo item com dois preços: a origem está errada e a carga não escolhe por conta própria
    with pytest.raises(Exception):
        carga.carregar(exportar(pedidos=["1;C1;10/01/2025;Cancelado;01/02/2025 09:00:00"],
                                itens=["1;1;P1;2;100,00;0,00", "1;1;P1;2;999,00;0,00"]))
    assert fato(banco) == antes
    assert banco.execute("SELECT TOP 1 Situacao FROM etl.Carga ORDER BY IdCarga DESC").fetchval() == "erro"
    marca = banco.execute("SELECT AtualizadoEm FROM etl.MarcaDagua WHERE Origem = 'erp_pedidos'").fetchval()
    assert marca.isoformat() == "2025-01-12T09:00:00"


def test_duas_cargas_chegam_no_mesmo_lugar_que_uma(banco, tmp_path):
    """Exportar até junho e depois até dezembro dá o mesmo fato que exportar tudo de uma vez."""
    resumo = "SELECT COUNT(*), SUM(VlLiquido), SUM(IIF(Status = 'Faturado', VlLiquido, 0)) FROM dw.FatoVenda"
    gerar_dados.gerar(tmp_path / "1", gerar_dados.datetime(2025, 6, 30))
    gerar_dados.gerar(tmp_path / "2")
    carga.carregar(tmp_path / "1")
    parcial = carga.carregar(tmp_path / "2")
    incremental = tuple(banco.execute(resumo).fetchone())

    for tabela in ("dw.FatoVenda", "etl.MarcaDagua", "etl.ItemRejeitado"):
        banco.execute(f"DELETE {tabela}")
    completa = carga.carregar(tmp_path / "2")
    assert tuple(banco.execute(resumo).fetchone()) == incremental
    assert parcial["pedidos"] < completa["pedidos"] / 2


def test_exportacao_do_dashboard(banco, exportar, tmp_path):
    carga.carregar(exportar())
    dados = exportar_painel(tmp_path / "dados.json")
    # só o pedido 1 está faturado: 2 x 100 - 20 + 50
    assert sum(l[4] - l[5] for l in dados["produtos"]) == 230
    assert dados["estados"] == [["2025-01", "Varejo", "SP", 230.0, 1]]
