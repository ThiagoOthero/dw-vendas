IF SCHEMA_ID('stg') IS NULL EXEC('CREATE SCHEMA stg');
IF SCHEMA_ID('dw')  IS NULL EXEC('CREATE SCHEMA dw');
IF SCHEMA_ID('etl') IS NULL EXEC('CREATE SCHEMA etl');
GO

-- Staging: recebe a origem como veio, sem chave e aceitando nulo.
-- É esvaziada no começo de cada carga.
IF OBJECT_ID('stg.Cliente') IS NULL
CREATE TABLE stg.Cliente (
    IdCliente    VARCHAR(20)   NULL,
    Nome         NVARCHAR(150) NULL,
    Segmento     NVARCHAR(50)  NULL,
    Cidade       NVARCHAR(100) NULL,
    UF           NVARCHAR(10)  NULL,
    AtualizadoEm DATETIME2(0)  NULL
);

IF OBJECT_ID('stg.Produto') IS NULL
CREATE TABLE stg.Produto (
    IdProduto    VARCHAR(20)   NULL,
    Descricao    NVARCHAR(150) NULL,
    Categoria    NVARCHAR(50)  NULL,
    AtualizadoEm DATETIME2(0)  NULL
);

IF OBJECT_ID('stg.Pedido') IS NULL
CREATE TABLE stg.Pedido (
    IdPedido     VARCHAR(20)  NULL,
    IdCliente    VARCHAR(20)  NULL,
    DtPedido     DATE         NULL,
    Status       NVARCHAR(20) NULL,
    AtualizadoEm DATETIME2(0) NULL
);

IF OBJECT_ID('stg.PedidoItem') IS NULL
CREATE TABLE stg.PedidoItem (
    IdPedido   VARCHAR(20)   NULL,
    NrItem     INT           NULL,
    IdProduto  VARCHAR(20)   NULL,
    Quantidade DECIMAL(12,3) NULL,
    VlUnitario DECIMAL(12,2) NULL,
    VlDesconto DECIMAL(12,2) NULL
);
GO

IF OBJECT_ID('dw.DimData') IS NULL
CREATE TABLE dw.DimData (
    SkData    INT          NOT NULL CONSTRAINT PK_DimData PRIMARY KEY,  -- aaaammdd
    Data      DATE         NOT NULL,
    Ano       SMALLINT     NOT NULL,
    Trimestre TINYINT      NOT NULL,
    Mes       TINYINT      NOT NULL,
    AnoMes    CHAR(7)      NOT NULL,
    DiaSemana TINYINT      NOT NULL,  -- 1 = segunda
    FimSemana BIT          NOT NULL
);

-- Segmento, Cidade e UF guardam histórico (SCD tipo 2).
-- A versão vale de ValidoDe (inclusive) até ValidoAte (exclusive).
IF OBJECT_ID('dw.DimCliente') IS NULL
CREATE TABLE dw.DimCliente (
    SkCliente INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_DimCliente PRIMARY KEY,
    IdCliente VARCHAR(20)   NOT NULL,
    Nome      NVARCHAR(150) NOT NULL,
    Segmento  NVARCHAR(50)  NOT NULL,
    Cidade    NVARCHAR(100) NOT NULL,
    UF        CHAR(2)       NOT NULL,
    ValidoDe  DATE          NOT NULL,
    ValidoAte DATE          NOT NULL,
    Atual     BIT           NOT NULL,
    CONSTRAINT UQ_DimCliente UNIQUE (IdCliente, ValidoDe)
);

-- Produto não guarda histórico: a descrição nova substitui a antiga.
IF OBJECT_ID('dw.DimProduto') IS NULL
CREATE TABLE dw.DimProduto (
    SkProduto INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_DimProduto PRIMARY KEY,
    IdProduto VARCHAR(20)   NOT NULL CONSTRAINT UQ_DimProduto UNIQUE,
    Descricao NVARCHAR(150) NOT NULL,
    Categoria NVARCHAR(50)  NOT NULL
);

-- Uma linha por item de pedido.
IF OBJECT_ID('dw.FatoVenda') IS NULL
CREATE TABLE dw.FatoVenda (
    IdPedido   VARCHAR(20)   NOT NULL,
    NrItem     INT           NOT NULL,
    SkData     INT           NOT NULL CONSTRAINT FK_FatoVenda_Data    REFERENCES dw.DimData,
    SkCliente  INT           NOT NULL CONSTRAINT FK_FatoVenda_Cliente REFERENCES dw.DimCliente,
    SkProduto  INT           NOT NULL CONSTRAINT FK_FatoVenda_Produto REFERENCES dw.DimProduto,
    Status     VARCHAR(20)   NOT NULL,
    Quantidade DECIMAL(12,3) NOT NULL,
    VlBruto    DECIMAL(14,2) NOT NULL,
    VlDesconto DECIMAL(14,2) NOT NULL,
    VlLiquido  AS (VlBruto - VlDesconto) PERSISTED,
    CONSTRAINT PK_FatoVenda PRIMARY KEY (IdPedido, NrItem),
    INDEX IX_FatoVenda_Data (SkData) INCLUDE (SkCliente, SkProduto, Status, VlBruto, VlDesconto)
);
GO

IF OBJECT_ID('etl.MarcaDagua') IS NULL
CREATE TABLE etl.MarcaDagua (
    Origem       VARCHAR(30)  NOT NULL CONSTRAINT PK_MarcaDagua PRIMARY KEY,
    AtualizadoEm DATETIME2(0) NOT NULL
);

IF OBJECT_ID('etl.Carga') IS NULL
CREATE TABLE etl.Carga (
    IdCarga  INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Carga PRIMARY KEY,
    Inicio   DATETIME2(0)  NOT NULL,
    Fim      DATETIME2(0)  NULL,
    Situacao VARCHAR(10)   NOT NULL,  -- rodando, ok, erro
    Pedidos  INT           NULL,
    Itens    INT           NULL,
    Mensagem NVARCHAR(2000) NULL
);

IF OBJECT_ID('etl.ItemRejeitado') IS NULL
CREATE TABLE etl.ItemRejeitado (
    IdPedido    VARCHAR(20)  NOT NULL,
    NrItem      INT          NULL,
    Motivo      VARCHAR(60)  NOT NULL,
    RejeitadoEm DATETIME2(0) NOT NULL CONSTRAINT DF_ItemRejeitado DEFAULT SYSDATETIME()
);
GO

-- Linha "não informado": o fato nunca perde venda por falta de cadastro.
IF NOT EXISTS (SELECT 1 FROM dw.DimCliente WHERE SkCliente = 0)
BEGIN
    SET IDENTITY_INSERT dw.DimCliente ON;
    INSERT dw.DimCliente (SkCliente, IdCliente, Nome, Segmento, Cidade, UF, ValidoDe, ValidoAte, Atual)
    VALUES (0, '', N'Não informado', N'Não informado', N'Não informado', '--', '19000101', '99991231', 1);
    SET IDENTITY_INSERT dw.DimCliente OFF;
END

IF NOT EXISTS (SELECT 1 FROM dw.DimProduto WHERE SkProduto = 0)
BEGIN
    SET IDENTITY_INSERT dw.DimProduto ON;
    INSERT dw.DimProduto (SkProduto, IdProduto, Descricao, Categoria)
    VALUES (0, '', N'Não informado', N'Não informado');
    SET IDENTITY_INSERT dw.DimProduto OFF;
END
GO
