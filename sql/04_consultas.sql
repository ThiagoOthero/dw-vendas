-- Faturamento por mês, com o mesmo mês do ano anterior
CREATE OR ALTER VIEW dw.vwFaturamentoMensal
AS
WITH Mensal AS (
    SELECT d.Ano, d.Mes, d.AnoMes,
           SUM(f.VlLiquido) AS Faturamento,
           COUNT(DISTINCT f.IdPedido) AS Pedidos
    FROM dw.FatoVenda f
    JOIN dw.DimData d ON d.SkData = f.SkData
    WHERE f.Status = 'Faturado'
    GROUP BY d.Ano, d.Mes, d.AnoMes
)
SELECT m.AnoMes, m.Ano, m.Mes, m.Faturamento, m.Pedidos,
       CONVERT(DECIMAL(14,2), m.Faturamento / m.Pedidos) AS TicketMedio,
       a.Faturamento AS FaturamentoAnoAnterior,
       CONVERT(DECIMAL(9,1), 100.0 * (m.Faturamento - a.Faturamento) / NULLIF(a.Faturamento, 0)) AS VariacaoPct
FROM Mensal m
LEFT JOIN Mensal a ON a.Ano = m.Ano - 1 AND a.Mes = m.Mes;
GO

-- Curva ABC: A até 80% do faturamento acumulado, B até 95%, C o resto
CREATE OR ALTER VIEW dw.vwCurvaABC
AS
WITH Produto AS (
    SELECT p.IdProduto, p.Descricao, p.Categoria, SUM(f.VlLiquido) AS Faturamento
    FROM dw.FatoVenda f
    JOIN dw.DimProduto p ON p.SkProduto = f.SkProduto
    WHERE f.Status = 'Faturado'
    GROUP BY p.IdProduto, p.Descricao, p.Categoria
),
Acumulado AS (
    SELECT *,
           -- soma antes do produto, para o item que cruza os 80% ainda ser A
           SUM(Faturamento) OVER (ORDER BY Faturamento DESC, IdProduto ROWS UNBOUNDED PRECEDING) - Faturamento AS Antes,
           SUM(Faturamento) OVER () AS Total
    FROM Produto
)
SELECT IdProduto, Descricao, Categoria, Faturamento,
       CONVERT(DECIMAL(5,1), 100.0 * (Antes + Faturamento) / Total) AS AcumuladoPct,
       CASE WHEN Antes < 0.80 * Total THEN 'A' WHEN Antes < 0.95 * Total THEN 'B' ELSE 'C' END AS Classe
FROM Acumulado;
GO

-- Usa a versão do cliente na data da venda: quem mudou de segmento
-- continua contando no segmento antigo para as vendas antigas
CREATE OR ALTER VIEW dw.vwFaturamentoSegmento
AS
SELECT d.Ano, c.Segmento, SUM(f.VlLiquido) AS Faturamento, COUNT(DISTINCT c.IdCliente) AS Clientes
FROM dw.FatoVenda f
JOIN dw.DimData d    ON d.SkData = f.SkData
JOIN dw.DimCliente c ON c.SkCliente = f.SkCliente
WHERE f.Status = 'Faturado'
GROUP BY d.Ano, c.Segmento;
GO
