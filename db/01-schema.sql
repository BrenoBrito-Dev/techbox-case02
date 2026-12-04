-- TechBox — estrutura do banco (MySQL 8 / InnoDB)
-- InnoDB é obrigatório: é o motor que oferece transações (COMMIT/ROLLBACK),
-- travas por linha (SELECT ... FOR UPDATE) e chaves estrangeiras.

SET NAMES utf8mb4;

CREATE TABLE IF NOT EXISTS clientes (
    id    INT UNSIGNED NOT NULL AUTO_INCREMENT,
    nome  VARCHAR(200) NOT NULL,
    email VARCHAR(200) NOT NULL,
    CONSTRAINT pk_clientes PRIMARY KEY (id),
    -- Um e-mail identifica um único cliente (collation *_ci: ignora maiúsculas).
    CONSTRAINT uq_clientes_email UNIQUE (email),
    CONSTRAINT ck_clientes_nome  CHECK (TRIM(nome)  <> ''),
    CONSTRAINT ck_clientes_email CHECK (email LIKE '%_@_%._%')
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS produtos (
    id       INT UNSIGNED NOT NULL AUTO_INCREMENT,
    nome     VARCHAR(200) NOT NULL,
    -- DECIMAL e não FLOAT: dinheiro não pode ter erro de arredondamento.
    preco    DECIMAL(12,2) NOT NULL,
    estoque  INT NOT NULL,
    situacao ENUM('ATIVO', 'INATIVO') NOT NULL DEFAULT 'ATIVO',
    CONSTRAINT pk_produtos PRIMARY KEY (id),
    CONSTRAINT ck_produtos_nome    CHECK (TRIM(nome) <> ''),
    CONSTRAINT ck_produtos_preco   CHECK (preco >= 0),
    -- Regra "o estoque jamais poderá se tornar negativo", garantida pelo SGBD.
    CONSTRAINT ck_produtos_estoque CHECK (estoque >= 0)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS pedidos (
    id            INT UNSIGNED NOT NULL AUTO_INCREMENT,
    cliente_id    INT UNSIGNED NOT NULL,          -- exatamente um cliente
    situacao      ENUM('ABERTO', 'CONFIRMADO', 'CANCELADO') NOT NULL DEFAULT 'ABERTO',
    criado_em     DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    confirmado_em DATETIME(6) NULL,
    cancelado_em  DATETIME(6) NULL,
    CONSTRAINT pk_pedidos PRIMARY KEY (id),
    CONSTRAINT fk_pedidos_cliente FOREIGN KEY (cliente_id) REFERENCES clientes (id),
    -- A data de confirmação/cancelamento existe se, e somente se, a situação condiz.
    CONSTRAINT ck_pedidos_confirmado CHECK ((situacao = 'CONFIRMADO') = (confirmado_em IS NOT NULL)),
    CONSTRAINT ck_pedidos_cancelado  CHECK ((situacao = 'CANCELADO')  = (cancelado_em  IS NOT NULL)),
    INDEX ix_pedidos_cliente (cliente_id, criado_em),
    INDEX ix_pedidos_situacao_data (situacao, confirmado_em)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci;

-- Entidade associativa do relacionamento N:N entre pedidos e produtos.
CREATE TABLE IF NOT EXISTS itens_pedido (
    pedido_id      INT UNSIGNED NOT NULL,
    produto_id     INT UNSIGNED NOT NULL,
    quantidade     INT NOT NULL,
    -- Preço copiado do produto no momento da compra: mudar o preço atual
    -- do produto não altera pedidos já registrados.
    preco_unitario DECIMAL(12,2) NOT NULL,
    -- PK composta: o mesmo produto não aparece duas vezes no mesmo pedido.
    CONSTRAINT pk_itens_pedido PRIMARY KEY (pedido_id, produto_id),
    CONSTRAINT fk_itens_pedido  FOREIGN KEY (pedido_id)  REFERENCES pedidos (id),
    CONSTRAINT fk_itens_produto FOREIGN KEY (produto_id) REFERENCES produtos (id),
    CONSTRAINT ck_itens_quantidade CHECK (quantidade > 0),
    CONSTRAINT ck_itens_preco      CHECK (preco_unitario >= 0),
    INDEX ix_itens_produto (produto_id)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci;
