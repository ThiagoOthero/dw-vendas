CREATE OR ALTER PROCEDURE dw.CargaDimData @De DATE, @Ate DATE
AS
BEGIN
    SET NOCOUNT ON;

    WITH Digitos AS (SELECT n FROM (VALUES (0),(1),(2),(3),(4),(5),(6),(7),(8),(9)) d(n)),
    Numeros AS (
        SELECT a.n + 10 * b.n + 100 * c.n + 1000 * d.n + 10000 * e.n AS n
        FROM Digitos a CROSS JOIN Digitos b CROSS JOIN Digitos c CROSS JOIN Digitos d CROSS JOIN Digitos e
    ),
    Dias AS (
        SELECT DATEADD(DAY, n, @De) AS Data
        FROM Numeros
        WHERE n <= DATEDIFF(DAY, @De, @Ate)
    )
    INSERT dw.DimData (SkData, Data, Ano, Trimestre, Mes, AnoMes, DiaSemana, FimSemana)
    SELECT CONVERT(INT, CONVERT(CHAR(8), d.Data, 112)),
           d.Data,
           YEAR(d.Data),
           DATEPART(QUARTER, d.Data),
           MONTH(d.Data),
           CONVERT(CHAR(7), d.Data, 126),
           s.DiaSemana,
           IIF(s.DiaSemana >= 6, 1, 0)
    FROM Dias d
    -- 01/01/1900 foi segunda: o resto da divisão não depende do DATEFIRST do servidor
    CROSS APPLY (SELECT DATEDIFF(DAY, '19000101', d.Data) % 7 + 1 AS DiaSemana) s
    WHERE NOT EXISTS (SELECT 1 FROM dw.DimData x WHERE x.Data = d.Data);
END
GO

CREATE OR ALTER PROCEDURE dw.CargaDimProduto
AS
BEGIN
    SET NOCOUNT ON;

    WITH Origem AS (
        SELECT IdProduto,
               COALESCE(NULLIF(TRIM(Descricao), ''), N'Não informado') AS Descricao,
               COALESCE(NULLIF(TRIM(Categoria), ''), N'Não informado') AS Categoria,
               ROW_NUMBER() OVER (PARTITION BY IdProduto ORDER BY AtualizadoEm DESC) AS Ordem
        FROM stg.Produto
        WHERE IdProduto <> ''
    )
    MERGE dw.DimProduto AS destino
    USING (SELECT IdProduto, Descricao, Categoria FROM Origem WHERE Ordem = 1) AS origem
       ON destino.IdProduto = origem.IdProduto
    WHEN MATCHED AND (destino.Descricao <> origem.Descricao OR destino.Categoria <> origem.Categoria) THEN
        UPDATE SET Descricao = origem.Descricao, Categoria = origem.Categoria
    WHEN NOT MATCHED BY TARGET THEN
        INSERT (IdProduto, Descricao, Categoria)
        VALUES (origem.IdProduto, origem.Descricao, origem.Categoria);
END
GO

CREATE OR ALTER PROCEDURE dw.CargaDimCliente
AS
BEGIN
    SET NOCOUNT ON;

    SELECT IdCliente, Nome, Segmento, Cidade, UF, Desde
    INTO #Origem
    FROM (
        SELECT IdCliente,
               COALESCE(NULLIF(TRIM(Nome), ''), N'Não informado')     AS Nome,
               COALESCE(NULLIF(TRIM(Segmento), ''), N'Não informado') AS Segmento,
               COALESCE(NULLIF(TRIM(Cidade), ''), N'Não informado')   AS Cidade,
               CONVERT(CHAR(2), IIF(LEN(TRIM(UF)) = 2, UPPER(TRIM(UF)), '--')) AS UF,
               CONVERT(DATE, AtualizadoEm) AS Desde,
               ROW_NUMBER() OVER (PARTITION BY IdCliente ORDER BY AtualizadoEm DESC) AS Ordem
        FROM stg.Cliente
        WHERE IdCliente <> ''
    ) c
    WHERE Ordem = 1;

    -- Nome é correção de cadastro: vale para todas as versões
    UPDATE d SET Nome = o.Nome
    FROM dw.DimCliente d
    JOIN #Origem o ON o.IdCliente = d.IdCliente
    WHERE d.Nome <> o.Nome;

    -- Mudou de novo no mesmo dia: ajusta a versão em vez de abrir outra
    UPDATE d SET Segmento = o.Segmento, Cidade = o.Cidade, UF = o.UF
    FROM dw.DimCliente d
    JOIN #Origem o ON o.IdCliente = d.IdCliente
    WHERE d.Atual = 1
      AND o.Desde <= d.ValidoDe
      AND (d.Segmento <> o.Segmento OR d.Cidade <> o.Cidade OR d.UF <> o.UF);

    UPDATE d SET ValidoAte = o.Desde, Atual = 0
    FROM dw.DimCliente d
    JOIN #Origem o ON o.IdCliente = d.IdCliente
    WHERE d.Atual = 1
      AND (d.Segmento <> o.Segmento OR d.Cidade <> o.Cidade OR d.UF <> o.UF);

    -- Cliente novo vale desde sempre; cliente alterado, desde a data da mudança
    INSERT dw.DimCliente (IdCliente, Nome, Segmento, Cidade, UF, ValidoDe, ValidoAte, Atual)
    SELECT o.IdCliente, o.Nome, o.Segmento, o.Cidade, o.UF,
           IIF(EXISTS (SELECT 1 FROM dw.DimCliente x WHERE x.IdCliente = o.IdCliente), o.Desde, '19000101'),
           '99991231', 1
    FROM #Origem o
    WHERE NOT EXISTS (SELECT 1 FROM dw.DimCliente x WHERE x.IdCliente = o.IdCliente AND x.Atual = 1);
END
GO
