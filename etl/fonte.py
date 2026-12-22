"""Leitura dos arquivos de origem.

O ERP exporta em latin-1, com ponto e vírgula, data dd/mm/aaaa e vírgula decimal.
O CRM exporta em utf-8, com vírgula e data ISO.
"""
import csv
from datetime import datetime
from decimal import Decimal, InvalidOperation

FORMATOS_DATA = ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d")


def data(texto):
    for formato in FORMATOS_DATA:
        try:
            return datetime.strptime(texto.strip(), formato)
        except ValueError:
            continue
    return None


def decimal(texto):
    """'1.234,56' vira Decimal('1234.56'). Texto que não é número vira None."""
    try:
        return Decimal(texto.strip().replace(".", "").replace(",", "."))
    except InvalidOperation:
        return None


def _ler(caminho, separador, codificacao):
    with open(caminho, encoding=codificacao, newline="") as arquivo:
        yield from csv.DictReader(arquivo, delimiter=separador)


def clientes(pasta):
    for l in _ler(pasta / "crm_clientes.csv", ",", "utf-8"):
        yield l["id"], l["nome"], l["segmento"], l["cidade"], l["uf"], data(l["updated_at"])


def produtos(pasta):
    for l in _ler(pasta / "erp_produtos.csv", ";", "latin-1"):
        yield l["CODIGO"], l["DESCRICAO"], l["GRUPO"], data(l["ALTERACAO"])


def pedidos(pasta):
    for l in _ler(pasta / "erp_pedidos.csv", ";", "latin-1"):
        yield l["PEDIDO"], l["CLIENTE"], data(l["EMISSAO"]), l["STATUS"], data(l["ALTERACAO"])


def itens(pasta):
    for l in _ler(pasta / "erp_itens.csv", ";", "latin-1"):
        yield (l["PEDIDO"], int(l["ITEM"]), l["PRODUTO"], decimal(l["QTD"]),
               decimal(l["VLUNIT"]), decimal(l["DESCONTO"]))
