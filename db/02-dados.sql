-- Dados de demonstração (carregados antes dos gatilhos de 03-protecao.sql,
-- porque já incluem pedidos fechados).
SET NAMES utf8mb4;

INSERT INTO clientes (nome, email) VALUES
  ('Ana',   'ana@exemplo.com'),
  ('Bruno', 'bruno@exemplo.com');

INSERT INTO produtos (nome, preco, estoque, situacao) VALUES
  ('Teclado', 150.00, 10, 'ATIVO'),
  ('Mouse',    80.00, 10, 'ATIVO'),
  ('Monitor', 900.00,  5, 'ATIVO'),
  ('Webcam',  200.00,  5, 'ATIVO'),     -- nunca pedido
  ('Headset', 250.00,  0, 'INATIVO');   -- só em pedido cancelado

INSERT INTO pedidos (cliente_id, situacao, criado_em, confirmado_em, cancelado_em) VALUES
  (1, 'CONFIRMADO', '2026-11-20 10:00', '2026-11-20 10:05', NULL),
  (1, 'CANCELADO',  '2026-11-21 10:00', NULL, '2026-11-21 11:00'),
  (2, 'CONFIRMADO', '2026-11-25 10:00', '2026-11-25 10:05', NULL),
  (1, 'ABERTO',     '2026-11-28 10:00', NULL, NULL),
  (2, 'CONFIRMADO', '2026-10-31 23:50', '2026-10-31 23:59', NULL),  -- fora de novembro
  (2, 'CONFIRMADO', '2026-11-30 23:50', '2026-12-01 00:00', NULL),  -- 1º/dez: fim exclusivo
  (2, 'ABERTO',     '2026-12-02 10:00', NULL, NULL),                -- sem itens (será cancelado)
  (1, 'ABERTO',     '2026-12-03 10:00', NULL, NULL),                -- com 1 item (testes de regra)
  (2, 'ABERTO',     '2026-12-03 11:00', NULL, NULL);                -- sem itens

INSERT INTO itens_pedido (pedido_id, produto_id, quantidade, preco_unitario) VALUES
  (1, 1, 2, 120.00), (1, 2, 1, 80.00),   -- teclado comprado a 120; hoje custa 150
  (2, 2, 4,  80.00), (2, 5, 1, 250.00),
  (3, 2, 3,  75.00),
  (4, 3, 2, 900.00),
  (5, 3, 1, 850.00),
  (6, 1, 3, 150.00),
  (8, 2, 1,  80.00);
