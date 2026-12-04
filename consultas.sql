-- Consultas de demonstração (MySQL). Com o projeto rodando:
--   docker compose exec -T db mysql -utechbox -ptechbox techbox < consultas.sql

-- 1) Pedido com seus itens
SELECT p.id AS pedido, p.situacao, c.nome AS cliente,
       pr.nome AS produto, i.quantidade, i.preco_unitario,
       i.quantidade * i.preco_unitario AS subtotal
FROM pedidos p
JOIN clientes c          ON c.id = p.cliente_id
LEFT JOIN itens_pedido i ON i.pedido_id = p.id
LEFT JOIN produtos pr    ON pr.id = i.produto_id
WHERE p.id = 1;

-- 2) Pedidos de um cliente
SELECT id, situacao, criado_em, confirmado_em, cancelado_em
FROM pedidos WHERE cliente_id = 1
ORDER BY criado_em DESC, id DESC;

-- 3) Quantidade vendida por produto (somente pedidos CONFIRMADOS)
SELECT pr.id, pr.nome,
       COALESCE(SUM(CASE WHEN p.situacao = 'CONFIRMADO' THEN i.quantidade END), 0) AS quantidade_vendida
FROM produtos pr
LEFT JOIN itens_pedido i ON i.produto_id = pr.id
LEFT JOIN pedidos p      ON p.id = i.pedido_id
GROUP BY pr.id, pr.nome
ORDER BY quantidade_vendida DESC, pr.id;

-- 4) Valor total de um pedido
SELECT p.id AS pedido_id, COALESCE(SUM(i.quantidade * i.preco_unitario), 0) AS valor_total
FROM pedidos p
LEFT JOIN itens_pedido i ON i.pedido_id = p.id
WHERE p.id = 1
GROUP BY p.id;

-- 5) Valor total de pedidos confirmados em um período (novembro/2026; fim exclusivo)
SELECT COUNT(DISTINCT p.id) AS pedidos,
       COALESCE(SUM(i.quantidade * i.preco_unitario), 0) AS valor_total
FROM pedidos p
JOIN itens_pedido i ON i.pedido_id = p.id
WHERE p.situacao = 'CONFIRMADO'
  AND p.confirmado_em >= '2026-11-01'
  AND p.confirmado_em <  '2026-12-01';

-- 6) Produtos que nunca participaram de pedidos confirmados
SELECT pr.id, pr.nome
FROM produtos pr
WHERE NOT EXISTS (
    SELECT 1 FROM itens_pedido i
    JOIN pedidos p ON p.id = i.pedido_id
    WHERE i.produto_id = pr.id AND p.situacao = 'CONFIRMADO'
);

-- 7) Confirmação de pedido feita "na mão", como transação (o que a API faz):
-- START TRANSACTION;
--   SELECT * FROM pedidos WHERE id = 4 FOR UPDATE;               -- trava o pedido
--   SELECT pr.id, pr.estoque, i.quantidade
--     FROM itens_pedido i JOIN produtos pr ON pr.id = i.produto_id
--    WHERE i.pedido_id = 4 ORDER BY pr.id FOR UPDATE;             -- trava os produtos
--   UPDATE produtos SET estoque = estoque - 2 WHERE id = 3 AND estoque >= 2;
--   UPDATE pedidos SET situacao = 'CONFIRMADO', confirmado_em = NOW(6) WHERE id = 4;
-- COMMIT;   -- ou ROLLBACK se algum produto não tiver estoque
