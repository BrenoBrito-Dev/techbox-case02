# TechBox — Controle de Pedidos e Estoque

Avaliação Final Prática — Sistemas de Banco de Dados I (UniCatólica, 2026/2)
**Case 02** · Trio 02: Adriano Arruda Neves Vieira, Breno da Silva Brito, Kaio Hadan

API em **FastAPI** integrada a um único banco **MySQL 8 (InnoDB)**. Ela substitui os
sistemas separados de pedidos e estoque e impede que um produto seja vendido sem
quantidade suficiente, mesmo com várias compras simultâneas.

## Como executar

Pré-requisito: Docker com Docker Compose.

```bash
docker compose up
```

Esse comando sobe o MySQL, cria a estrutura (`db/01-schema.sql`), carrega os dados de
exemplo (`db/02-dados.sql`) e os gatilhos (`db/03-protecao.sql`), e só então inicia a API.

| Serviço | Endereço |
|---|---|
| API | http://localhost:8000 |
| Documentação interativa (Swagger) | http://localhost:8000/docs |
| MySQL | `localhost:3306` · banco `techbox` · usuário `techbox` · senha `techbox` |

Para recomeçar do zero (apagar o banco e recarregar os scripts):

```bash
docker compose down -v && docker compose up --build
```

Consultas SQL de demonstração (com o projeto rodando):

```bash
docker compose exec -T db mysql -utechbox -ptechbox techbox < consultas.sql
```

## Testar no Insomnia

1. Insomnia → **Import** → arquivo `insomnia_techbox.json`.
2. As variáveis ficam no *Base Environment* (`base_url`, `cliente_id`, `produto_id`, `pedido_id`).
3. As pastas estão na ordem de uso: **Cadastros → Pedidos → Consultas e relatórios →
   Regras de negócio**. A última pasta reúne operações que **devem falhar**
   (e-mail duplicado, estoque negativo, produto repetido no pedido, produto inativo,
   pedido sem itens, alteração de pedido já confirmado etc.).

A collection foi pensada para um banco recém-criado (rode `docker compose down -v` antes
para repetir a sequência).

## Rotas

| Método | Rota | Funcionalidade |
|---|---|---|
| POST | `/clientes` | cadastrar cliente |
| GET | `/clientes` | listar clientes |
| POST | `/produtos` | cadastrar produto |
| GET | `/produtos` · `/produtos/{id}` | listar / consultar produto |
| PATCH | `/produtos/{id}` | alterar nome, preço, situação ou ajustar estoque (`ajuste_estoque`) |
| POST | `/pedidos` | criar pedido (`{"cliente_id": 1}`) |
| POST | `/pedidos/{id}/itens` | adicionar produto ao pedido |
| DELETE | `/pedidos/{id}/itens/{produto_id}` | remover produto de pedido aberto |
| POST | `/pedidos/{id}/confirmar` | confirmar pedido (baixa o estoque) |
| POST | `/pedidos/{id}/cancelar` | cancelar pedido aberto |
| GET | `/pedidos/{id}` | consultar pedido com itens |
| GET | `/clientes/{id}/pedidos` | listar pedidos do cliente |
| GET | `/pedidos/{id}/total` | valor total do pedido |
| GET | `/relatorios/quantidade-vendida` | quantidade vendida de cada produto |
| GET | `/relatorios/total-confirmado?inicio=AAAA-MM-DD&fim=AAAA-MM-DD` | valor dos pedidos confirmados no período (`fim` exclusivo) |
| GET | `/relatorios/nunca-vendidos` | produtos que nunca participaram de pedido confirmado |

Respostas de erro: `404` registro inexistente · `409` regra de negócio violada ·
`422` dado inválido · `503` banco ocupado (tente de novo).

## Estrutura do repositório

```
├── docker-compose.yml        API + MySQL juntos
├── api/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── main.py               código da API
├── db/                       executados em ordem na 1ª subida do MySQL
│   ├── 01-schema.sql         tabelas, chaves e restrições
│   ├── 02-dados.sql          dados de exemplo
│   └── 03-protecao.sql       gatilhos (pedido fechado é definitivo)
├── consultas.sql             consultas de demonstração
├── insomnia_techbox.json     collection do Insomnia
└── docs/MODELAGEM.md         modelo ER, modelo relacional e justificativa técnica
```

A modelagem e a justificativa de cada decisão estão em [`docs/MODELAGEM.md`](docs/MODELAGEM.md).
