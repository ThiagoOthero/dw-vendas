"""Exporta o data warehouse para o dashboard (docs/dados.json)."""
import json

from etl.banco import conectar

PRODUTOS = """
SELECT d.AnoMes, c.Segmento, p.Descricao, p.Categoria,
       SUM(f.VlBruto) AS Bruto, SUM(f.VlDesconto) AS Desconto
FROM dw.FatoVenda f
JOIN dw.DimData d    ON d.SkData = f.SkData
JOIN dw.DimCliente c ON c.SkCliente = f.SkCliente
JOIN dw.DimProduto p ON p.SkProduto = f.SkProduto
WHERE f.Status = 'Faturado'
GROUP BY d.AnoMes, c.Segmento, p.Descricao, p.Categoria
ORDER BY d.AnoMes, c.Segmento, p.Descricao
"""

# O pedido tem um cliente só, então a contagem pode ser somada entre meses, segmentos e estados
ESTADOS = """
SELECT d.AnoMes, c.Segmento, c.UF, SUM(f.VlLiquido) AS Liquido, COUNT(DISTINCT f.IdPedido) AS Pedidos
FROM dw.FatoVenda f
JOIN dw.DimData d    ON d.SkData = f.SkData
JOIN dw.DimCliente c ON c.SkCliente = f.SkCliente
WHERE f.Status = 'Faturado'
GROUP BY d.AnoMes, c.Segmento, c.UF
ORDER BY d.AnoMes, c.Segmento, c.UF
"""


def exportar(destino="docs/dados.json"):
    con = conectar()
    produtos = con.execute(PRODUTOS).fetchall()
    estados = con.execute(ESTADOS).fetchall()
    con.close()

    dados = {
        "produtos": [[l.AnoMes, l.Segmento, l.Descricao, l.Categoria, float(l.Bruto), float(l.Desconto)] for l in produtos],
        "estados": [[l.AnoMes, l.Segmento, l.UF, float(l.Liquido), l.Pedidos] for l in estados],
    }
    with open(destino, "w", encoding="utf-8", newline="\n") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, separators=(",", ":"))
    return dados


if __name__ == "__main__":
    dados = exportar()
    print("%d linhas de produto e %d de estado" % (len(dados["produtos"]), len(dados["estados"])))
