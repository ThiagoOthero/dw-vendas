CREATE OR ALTER PROCEDURE dw.CargaFatoVenda
AS
BEGIN
    SET NOCOUNT ON;

    -- A origem repete linha de vez em quando; fica a mais recente
    SELECT IdPedido, IdCliente, DtPedido, Status
    INTO #Pedido
    FROM (
        SELECT IdPedido, IdCliente, DtPedido, TRIM(Status) AS Status,
               ROW_NUMBER() OVER (PARTITION BY IdPedido ORDER BY AtualizadoEm DESC) AS Ordem
        FROM stg.Pedido
    ) p
    WHERE Ordem = 1;

    SELECT i.IdPedido, i.NrItem, i.IdProduto, i.Quantidade, i.VlUnitario,
           COALESCE(i.VlDesconto, 0) AS VlDesconto,
           p.IdCliente, p.DtPedido, p.Status,
           CASE
               WHEN p.DtPedido IS NULL                          THEN 'pedido sem data'
               WHEN d.SkData IS NULL                            THEN 'data fora do calendario'
               WHEN COALESCE(i.Quantidade, 0) <= 0              THEN 'quantidade invalida'
               WHEN i.VlUnitario IS NULL OR i.VlUnitario < 0    THEN 'valor invalido'
           END AS Motivo,
           d.SkData
    INTO #Item
    FROM (SELECT DISTINCT IdPedido, NrItem, IdProduto, Quantidade, VlUnitario, VlDesconto FROM stg.PedidoItem) i
    JOIN #Pedido p ON p.IdPedido = i.IdPedido
    LEFT JOIN dw.DimData d ON d.Data = p.DtPedido;

    DELETE r FROM etl.ItemRejeitado r JOIN #Pedido p ON p.IdPedido = r.IdPedido;

    INSERT etl.ItemRejeitado (IdPedido, NrItem, Motivo)
    SELECT IdPedido, NrItem, Motivo FROM #Item WHERE Motivo IS NOT NULL;

    -- Item que saiu do pedido na origem sai do fato também
    DELETE f
    FROM dw.FatoVenda f
    JOIN #Pedido p ON p.IdPedido = f.IdPedido
    WHERE NOT EXISTS (
        SELECT 1 FROM #Item i
        WHERE i.IdPedido = f.IdPedido AND i.NrItem = f.NrItem AND i.Motivo IS NULL
    );

    MERGE dw.FatoVenda AS destino
    USING (
        SELECT i.IdPedido, i.NrItem, i.SkData,
               COALESCE(c.SkCliente, 0) AS SkCliente,
               COALESCE(pr.SkProduto, 0) AS SkProduto,
               i.Status, i.Quantidade,
               CONVERT(DECIMAL(14,2), ROUND(i.Quantidade * i.VlUnitario, 2)) AS VlBruto,
               i.VlDesconto
        FROM #Item i
        -- versão do cliente que valia no dia do pedido
        LEFT JOIN dw.DimCliente c ON c.IdCliente = i.IdCliente
                                 AND i.DtPedido >= c.ValidoDe AND i.DtPedido < c.ValidoAte
        LEFT JOIN dw.DimProduto pr ON pr.IdProduto = i.IdProduto
        WHERE i.Motivo IS NULL
    ) AS origem
       ON destino.IdPedido = origem.IdPedido AND destino.NrItem = origem.NrItem
    WHEN MATCHED THEN
        UPDATE SET SkData = origem.SkData, SkCliente = origem.SkCliente, SkProduto = origem.SkProduto,
                   Status = origem.Status, Quantidade = origem.Quantidade,
                   VlBruto = origem.VlBruto, VlDesconto = origem.VlDesconto
    WHEN NOT MATCHED BY TARGET THEN
        INSERT (IdPedido, NrItem, SkData, SkCliente, SkProduto, Status, Quantidade, VlBruto, VlDesconto)
        VALUES (origem.IdPedido, origem.NrItem, origem.SkData, origem.SkCliente, origem.SkProduto,
                origem.Status, origem.Quantidade, origem.VlBruto, origem.VlDesconto);
END
GO

-- Compara o que chegou na staging com o que ficou no fato.
-- Só devolve linha quando algum pedido não bate.
CREATE OR ALTER PROCEDURE etl.Conferencia
AS
BEGIN
    SET NOCOUNT ON;

    WITH Origem AS (
        SELECT IdPedido, COUNT(*) AS Itens,
               SUM(IIF(Quantidade > 0 AND VlUnitario >= 0,
                       ROUND(Quantidade * VlUnitario, 2) - COALESCE(VlDesconto, 0), 0)) AS Valor
        FROM (SELECT DISTINCT IdPedido, NrItem, IdProduto, Quantidade, VlUnitario, VlDesconto FROM stg.PedidoItem) i
        GROUP BY IdPedido
    ),
    Destino AS (
        SELECT IdPedido, COUNT(*) AS Itens, SUM(VlLiquido) AS Valor
        FROM dw.FatoVenda GROUP BY IdPedido
    ),
    Rejeitado AS (
        SELECT IdPedido, COUNT(*) AS Itens FROM etl.ItemRejeitado GROUP BY IdPedido
    )
    SELECT o.IdPedido, o.Itens AS ItensOrigem,
           COALESCE(d.Itens, 0) AS ItensFato, COALESCE(r.Itens, 0) AS ItensRejeitados,
           o.Valor AS ValorOrigem, COALESCE(d.Valor, 0) AS ValorFato
    FROM Origem o
    LEFT JOIN Destino d   ON d.IdPedido = o.IdPedido
    LEFT JOIN Rejeitado r ON r.IdPedido = o.IdPedido
    WHERE o.Itens <> COALESCE(d.Itens, 0) + COALESCE(r.Itens, 0)
       OR o.Valor <> COALESCE(d.Valor, 0);
END
GO
