# Modelagem e justificativa técnica — TechBox

Fluxo seguido: **problema de negócio → modelo ER → modelo relacional → restrições do banco →
operações SQL → comportamento da API.**

## 1. Modelo Entidade-Relacionamento

```mermaid
erDiagram
    CLIENTE ||--o{ PEDIDO : "realiza"
    PEDIDO  ||--|{ ITEM_PEDIDO : "contém"
    PRODUTO ||--o{ ITEM_PEDIDO : "aparece em"

    CLIENTE {
        int id PK
        string nome
        string email UK
    }
    PRODUTO {
        int id PK
        string nome
        decimal preco "preço atual"
        int estoque "quantidade disponível"
        enum situacao "ATIVO | INATIVO"
    }
    PEDIDO {
        int id PK
        int cliente_id FK
        enum situacao "ABERTO | CONFIRMADO | CANCELADO"
        datetime criado_em
        datetime confirmado_em
        datetime cancelado_em
    }
    ITEM_PEDIDO {
        int pedido_id PK, FK
        int produto_id PK, FK
        int quantidade
        decimal preco_unitario "preço no momento da compra"
    }
```

Cardinalidades (lidas das regras do caso):

| Relacionamento | Cardinalidade | Regra que a justifica |
|---|---|---|
| Cliente — Pedido | 1 : N | "Um pedido pertence a exatamente um cliente"; um cliente pode ter vários pedidos (ou nenhum). |
| Pedido — Produto | N : N, via **ITEM_PEDIDO** | Um pedido tem um ou mais produtos e um produto pode estar em vários pedidos. O relacionamento tem atributos próprios (quantidade e preço no momento da compra), por isso vira entidade associativa. |

## 2. Modelo relacional

```
CLIENTES     (id PK, nome NN, email NN UQ)
PRODUTOS     (id PK, nome NN, preco NN ≥ 0, estoque NN ≥ 0, situacao NN ∈ {ATIVO, INATIVO})
PEDIDOS      (id PK, cliente_id NN FK→CLIENTES, situacao NN ∈ {ABERTO, CONFIRMADO, CANCELADO},
              criado_em NN, confirmado_em, cancelado_em)
ITENS_PEDIDO (pedido_id FK→PEDIDOS, produto_id FK→PRODUTOS, quantidade NN > 0,
              preco_unitario NN ≥ 0, PK(pedido_id, produto_id))
```

## 3. Justificativa das decisões

### Tabelas
- **clientes** — o caso exige que o cliente esteja cadastrado *antes* do pedido; precisa existir para a FK `pedidos.cliente_id` ter a quem apontar.
- **produtos** — guarda o que identifica o item (`nome`), o **preço atual**, a **quantidade disponível** (`estoque`) e a **situação**, exatamente os quatro dados que o caso pede.
- **pedidos** — o cabeçalho da venda: de quem é e em que situação está.
- **itens_pedido** — resolve o N:N entre pedidos e produtos e guarda o que pertence ao par (quantidade e preço praticado).

### Campos e tipos
- `preco`, `preco_unitario`: **DECIMAL(12,2)**, nunca FLOAT — valores monetários não podem sofrer erro de arredondamento binário.
- `estoque`, `quantidade`: **INT**; unidades vendidas são inteiras.
- `situacao`: **ENUM** — o SGBD só aceita os valores do domínio do caso (`ATIVO/INATIVO`, `ABERTO/CONFIRMADO/CANCELADO`).
- `criado_em`, `confirmado_em`, `cancelado_em`: **DATETIME(6)**. `confirmado_em` é a data usada no relatório "valor total de pedidos confirmados em determinado período" — o período é o da confirmação, não o da criação.
- `preco_unitario` em `itens_pedido`: **cópia** do preço do produto no momento em que o item entra no pedido. É isso que garante a regra "alterações posteriores no preço atual não podem modificar pedidos já registrados". Não é redundância indevida: é um dado histórico diferente do preço atual.
- O **valor total** do pedido **não é armazenado**; é calculado com `SUM(quantidade * preco_unitario)`. Guardar o total criaria um dado derivado que poderia divergir dos itens.

### Chaves e restrições
| Restrição | Regra que garante / problema que evita |
|---|---|
| `PRIMARY KEY (pedido_id, produto_id)` em itens | "Um mesmo produto não deve aparecer repetidamente dentro do mesmo pedido como itens independentes". Duas linhas iguais são recusadas pelo próprio banco (erro 1062 → HTTP 409). |
| `FOREIGN KEY pedidos.cliente_id` + `NOT NULL` | Pedido pertence a **exatamente um** cliente existente; impede pedido órfão. |
| `FOREIGN KEY` de itens para pedidos e produtos | Impede item apontando para pedido ou produto inexistente. |
| `UNIQUE (email)` | Evita o mesmo cliente cadastrado duas vezes (a collation `_ci` ignora maiúsculas). |
| `CHECK (estoque >= 0)` | "O estoque jamais poderá se tornar negativo" — vale mesmo para um `UPDATE` feito fora da API. |
| `CHECK (quantidade > 0)`, `CHECK (preco >= 0)` | Impedem itens sem sentido (quantidade zero/negativa, preço negativo). |
| `CHECK ((situacao='CONFIRMADO') = (confirmado_em IS NOT NULL))` e o equivalente para cancelado | Impedem estados incoerentes, como pedido "CONFIRMADO" sem data ou pedido aberto com data de cancelamento. |
| Gatilhos `itens_protegidos_*` | Itens de pedido CONFIRMADO ou CANCELADO não podem ser incluídos, alterados ou removidos (o CHECK do MySQL não consegue olhar outra tabela, por isso gatilho). |
| Gatilhos `pedido_protegido_*` | Pedido fechado é definitivo: não volta a ABERTO nem é apagado. |
| Índices `ix_itens_produto`, `ix_pedidos_cliente`, `ix_pedidos_situacao_data` | Evitam varredura completa nas consultas mais usadas: itens por produto (relatórios), pedidos por cliente, pedidos confirmados por período. |

## 4. Transação, concorrência e consistência na confirmação

A confirmação é a operação crítica do caso: precisa conferir e baixar o estoque de **todos**
os produtos do pedido e mudar a situação do pedido — várias alterações que formam uma única
operação de negócio. A API executa tudo em **uma transação InnoDB**:

```sql
START TRANSACTION;
SELECT * FROM pedidos WHERE id = ? FOR UPDATE;                 -- 1. trava o pedido
SELECT pr.id, pr.estoque, i.quantidade
  FROM itens_pedido i JOIN produtos pr ON pr.id = i.produto_id
 WHERE i.pedido_id = ? ORDER BY pr.id FOR UPDATE;              -- 2. trava os produtos
-- 3. se algum produto não tiver estoque suficiente → ROLLBACK (nada muda)
UPDATE produtos SET estoque = estoque - ? WHERE id = ? AND estoque >= ?;  -- 4. baixa
UPDATE pedidos SET situacao = 'CONFIRMADO', confirmado_em = NOW(6) WHERE id = ?;
COMMIT;
```

- **Atomicidade** — se qualquer produto não tiver estoque, a API responde 409 e a transação
  sofre `ROLLBACK`: nenhum estoque é reduzido. Não existe "parte baixou, parte não".
- **Concorrência** — `SELECT ... FOR UPDATE` trava as linhas dos produtos. Se dois clientes
  confirmam pedidos com o mesmo produto ao mesmo tempo, o segundo espera o primeiro terminar
  e então lê o estoque **já atualizado**. Assim, nunca se vende mais do que existe.
- **Sem deadlock** — os produtos são travados sempre em ordem crescente de `id`, então duas
  confirmações nunca ficam esperando uma pela outra em ciclo.
- **Três barreiras para o estoque negativo** — a conferência da API, o `AND estoque >= ?`
  no `UPDATE` e o `CHECK (estoque >= 0)` no banco.
- **Ajuste manual de estoque** (`PATCH ajuste_estoque`) é relativo (`estoque = estoque + n`),
  para não sobrescrever uma venda que aconteça no mesmo instante.
- **Cancelar** só é permitido em pedido ABERTO. Como o estoque só é baixado na confirmação,
  cancelar não precisa devolver estoque.
- Cada requisição usa sua própria conexão com `autocommit` desligado: commit no sucesso,
  rollback em qualquer erro. `innodb_lock_wait_timeout = 5` evita requisições presas
  indefinidamente (respondem 503).

**Teste realizado:** 20 pedidos de 1 unidade confirmados simultaneamente contra um produto
com estoque 5 → exatamente 5 confirmados, 15 recusados com 409 e estoque final 0.

## 5. Consultas exigidas pelo caso

| Consulta | Técnica |
|---|---|
| Quantidade vendida de cada produto | `LEFT JOIN` produtos→itens→pedidos + `SUM(CASE WHEN situacao='CONFIRMADO' ...)`; produtos sem venda aparecem com 0. |
| Valor total de um pedido | `SUM(quantidade * preco_unitario)` dos itens do pedido. |
| Valor total confirmado no período | filtro `situacao='CONFIRMADO' AND confirmado_em >= inicio AND confirmado_em < fim` (intervalo semiaberto: não perde o último dia nem conta duas vezes a meia-noite). |
| Produtos nunca vendidos | `NOT EXISTS` de item em pedido confirmado. |
