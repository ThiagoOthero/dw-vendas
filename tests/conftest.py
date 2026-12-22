import os

# os testes apagam o banco: nunca usam o mesmo da carga normal
os.environ["DW_BANCO"] = "dw_vendas_teste"
