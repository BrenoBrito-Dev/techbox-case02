-- Regras que o CHECK do MySQL não alcança (envolvem outra tabela ou o estado
-- anterior da linha). Ficam no banco para que nem a API nem um acesso direto
-- consigam contorná-las.

-- Itens de um pedido CONFIRMADO ou CANCELADO não podem ser incluídos,
-- alterados nem removidos.
DROP TRIGGER IF EXISTS itens_protegidos_ins;
DROP TRIGGER IF EXISTS itens_protegidos_upd;
DROP TRIGGER IF EXISTS itens_protegidos_del;
DROP TRIGGER IF EXISTS pedido_protegido_upd;
DROP TRIGGER IF EXISTS pedido_protegido_del;

DELIMITER $$

CREATE TRIGGER itens_protegidos_ins BEFORE INSERT ON itens_pedido
FOR EACH ROW
BEGIN
    IF (SELECT situacao FROM pedidos WHERE id = NEW.pedido_id FOR UPDATE) <> 'ABERTO' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'itens de pedido fechado não podem mudar';
    END IF;
END$$

CREATE TRIGGER itens_protegidos_upd BEFORE UPDATE ON itens_pedido
FOR EACH ROW
BEGIN
    IF EXISTS (SELECT 1 FROM pedidos
               WHERE id IN (OLD.pedido_id, NEW.pedido_id) AND situacao <> 'ABERTO'
               FOR UPDATE) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'itens de pedido fechado não podem mudar';
    END IF;
END$$

CREATE TRIGGER itens_protegidos_del BEFORE DELETE ON itens_pedido
FOR EACH ROW
BEGIN
    IF (SELECT situacao FROM pedidos WHERE id = OLD.pedido_id FOR UPDATE) <> 'ABERTO' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'itens de pedido fechado não podem mudar';
    END IF;
END$$

-- Pedido fechado (CONFIRMADO/CANCELADO) é definitivo.
CREATE TRIGGER pedido_protegido_upd BEFORE UPDATE ON pedidos
FOR EACH ROW
BEGIN
    IF OLD.situacao <> 'ABERTO' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'pedido fechado não pode mudar';
    END IF;
END$$

CREATE TRIGGER pedido_protegido_del BEFORE DELETE ON pedidos
FOR EACH ROW
BEGIN
    IF OLD.situacao <> 'ABERTO' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'pedido fechado não pode mudar';
    END IF;
END$$

DELIMITER ;
