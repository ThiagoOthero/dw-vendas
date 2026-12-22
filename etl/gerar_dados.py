"""Gera os arquivos de origem com dados fictícios.

A semente é fixa: a mesma data em --ate gera sempre os mesmos arquivos. Gerar com
uma data maior simula a exportação seguinte, com pedidos novos, pedidos que mudaram
de status e clientes que mudaram de cidade ou segmento.
"""
import argparse
import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

INICIO = datetime(2024, 1, 1)
FIM = datetime(2025, 12, 31)
SEGMENTOS = ["Varejo", "Atacado", "Indústria", "Serviços"]
CIDADES = [("São Paulo", "SP"), ("Campinas", "SP"), ("Santos", "SP"), ("Rio de Janeiro", "RJ"),
           ("Belo Horizonte", "MG"), ("Uberlândia", "MG"), ("Curitiba", "PR"), ("Joinville", "SC"),
           ("Porto Alegre", "RS"), ("Salvador", "BA"), ("Recife", "PE"), ("Goiânia", "GO")]
CATEGORIAS = {
    "Escritório": ["Cadeira", "Mesa", "Armário", "Gaveteiro", "Luminária"],
    "Informática": ["Monitor", "Teclado", "Mouse", "Headset", "Webcam", "Nobreak"],
    "Embalagem": ["Caixa", "Fita", "Etiqueta", "Filme stretch"],
    "Limpeza": ["Detergente", "Desinfetante", "Pano", "Papel toalha"],
}
PRECO = {"Escritório": (180, 1500), "Informática": (60, 1800), "Embalagem": (8, 120), "Limpeza": (6, 70)}
SAZONALIDADE = [0.80, 0.82, 0.95, 0.95, 1.00, 0.97, 1.00, 1.05, 1.05, 1.12, 1.35, 1.20]


def _numero(valor):
    return f"{valor:.2f}".replace(".", ",")


def _gravar(caminho, separador, codificacao, cabecalho, linhas):
    with open(caminho, "w", encoding=codificacao, newline="") as arquivo:
        escritor = csv.writer(arquivo, delimiter=separador)
        escritor.writerow(cabecalho)
        escritor.writerows(linhas)


def gerar(pasta, ate=FIM):
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    ate = ate.replace(hour=23, minute=59, second=59)
    sorteio = random.Random(42)

    clientes = []
    for n in range(1, 221):
        cidade, uf = sorteio.choice(CIDADES)
        segmento = sorteio.choice(SEGMENTOS)
        cadastro = INICIO - timedelta(days=sorteio.randint(1, 900))
        linha = [f"C{n:04}", f"Cliente {n:03}", segmento, cidade, uf, cadastro]
        # 15% mudam de cidade ou de segmento durante o período
        if sorteio.random() < 0.15:
            quando = INICIO + timedelta(days=sorteio.randint(60, 700), hours=10)
            nova_cidade, nova_uf = sorteio.choice(CIDADES)
            novo_segmento = sorteio.choice(SEGMENTOS)
            if quando <= ate:
                linha = [linha[0], linha[1], novo_segmento, nova_cidade, nova_uf, quando]
        # cadastro digitado à mão: espaço sobrando e UF minúscula
        if sorteio.random() < 0.10:
            linha[1], linha[4] = f"  {linha[1]} ", linha[4].lower()
        clientes.append(linha[:5] + [linha[5].isoformat(timespec="seconds")])

    produtos, preco = [], {}
    for categoria, nomes in CATEGORIAS.items():
        for nome in nomes:
            for modelo in ("Básico", "Plus", "Pro"):
                codigo = f"P{len(produtos) + 1:03}"
                preco[codigo] = round(sorteio.uniform(*PRECO[categoria]), 2)
                produtos.append([codigo, f"{nome} {modelo}", categoria, INICIO.strftime("%d/%m/%Y %H:%M:%S")])
    codigos = list(preco)
    procura = [sorteio.paretovariate(1.1) for _ in codigos]  # poucos produtos vendem muito

    pedidos, itens, numero = [], [], 0
    for dia in range((FIM - INICIO).days + 1):
        emissao = INICIO + timedelta(days=dia)
        ritmo = 9 * SAZONALIDADE[emissao.month - 1] * (1 + 0.15 * dia / 365)
        if emissao.weekday() >= 5:
            ritmo *= 0.25
        for _ in range(max(0, round(sorteio.gauss(ritmo, 2)))):
            numero += 1
            pedido = f"{numero:06}"
            # 1% dos pedidos são de cliente que não está no CRM
            cliente = "C9999" if sorteio.random() < 0.01 else sorteio.choice(clientes)[0]
            criado = emissao + timedelta(hours=sorteio.randint(8, 18), minutes=sorteio.randint(0, 59))
            fechado = criado + timedelta(days=sorteio.randint(1, 6))
            final = "Cancelado" if sorteio.random() < 0.05 else "Faturado"
            linhas_pedido = []
            for item in range(1, sorteio.choice([1, 1, 2, 2, 3, 4]) + 1):
                codigo = sorteio.choices(codigos, procura)[0]
                quantidade = sorteio.randint(1, 12)
                unitario = round(preco[codigo] * sorteio.uniform(0.95, 1.08), 2)
                desconto = round(quantidade * unitario * sorteio.choice([0, 0, 0, 0.05, 0.10]), 2)
                if sorteio.random() < 0.002:
                    quantidade = 0  # erro de digitação na origem
                    desconto = 0
                linhas_pedido.append([pedido, item, codigo, quantidade, _numero(unitario), _numero(desconto)])
            repetido = sorteio.random() < 0.005

            if criado > ate:
                continue
            status, alteracao = (final, fechado) if fechado <= ate else ("Aberto", criado)
            linha = [pedido, cliente, emissao.strftime("%d/%m/%Y"), status, alteracao.strftime("%d/%m/%Y %H:%M:%S")]
            pedidos += [linha, linha] if repetido else [linha]
            itens += linhas_pedido

    _gravar(pasta / "crm_clientes.csv", ",", "utf-8",
            ["id", "nome", "segmento", "cidade", "uf", "updated_at"], clientes)
    _gravar(pasta / "erp_produtos.csv", ";", "latin-1", ["CODIGO", "DESCRICAO", "GRUPO", "ALTERACAO"], produtos)
    _gravar(pasta / "erp_pedidos.csv", ";", "latin-1",
            ["PEDIDO", "CLIENTE", "EMISSAO", "STATUS", "ALTERACAO"], pedidos)
    _gravar(pasta / "erp_itens.csv", ";", "latin-1",
            ["PEDIDO", "ITEM", "PRODUTO", "QTD", "VLUNIT", "DESCONTO"], itens)
    return len(pedidos), len(itens)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ate", type=datetime.fromisoformat, default=FIM, help="última data exportada (aaaa-mm-dd)")
    parser.add_argument("--pasta", default="dados")
    args = parser.parse_args()
    print("%d pedidos e %d itens" % gerar(args.pasta, args.ate))
