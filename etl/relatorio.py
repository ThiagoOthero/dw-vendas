"""Desenha o faturamento mensal a partir da view do data warehouse."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from etl.banco import conectar

MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def gerar(destino="docs/faturamento.png"):
    con = conectar()
    linhas = con.execute("SELECT Ano, Mes, Faturamento FROM dw.vwFaturamentoMensal ORDER BY Ano, Mes").fetchall()
    con.close()

    anos = sorted({l.Ano for l in linhas})[-2:]
    fig, eixo = plt.subplots(figsize=(10, 4.2), dpi=150)
    for ano, cor in zip(anos, ["#9AA3B5", "#3F6FE0"]):
        valores = {l.Mes: float(l.Faturamento) / 1000 for l in linhas if l.Ano == ano}
        meses = sorted(valores)
        eixo.plot(meses, [valores[m] for m in meses], color=cor, linewidth=2.4)
        eixo.annotate(str(ano), (meses[0], valores[meses[0]]), xytext=(-8, 0), textcoords="offset points",
                      color=cor, ha="right", va="center", fontweight="bold")
    eixo.set_title("Faturamento mensal (R$ mil)", loc="left", fontsize=13, pad=14)
    eixo.set_xticks(range(1, 13), MESES)
    eixo.set_xlim(0.2, 12.2)
    eixo.set_ylim(bottom=0)
    eixo.yaxis.set_major_formatter(lambda v, _: f"{v:,.0f}".replace(",", "."))
    eixo.grid(axis="y", color="#E6E8EE")
    eixo.set_axisbelow(True)
    eixo.tick_params(length=0)
    eixo.spines[:].set_visible(False)
    fig.tight_layout()
    fig.savefig(destino)
    return destino


if __name__ == "__main__":
    print(gerar())
