"""API TechBox — FastAPI + MySQL (InnoDB).

Cada requisição usa uma conexão e UMA transação: commit no sucesso,
rollback em qualquer erro. Assim nenhuma operação de negócio fica pela metade.
"""
import asyncio
import json
import os
import re
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from urllib.parse import urlparse

import pymysql
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.encoders import ENCODERS_BY_TYPE
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pymysql.cursors import DictCursor
from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, model_validator

app = FastAPI(
    title="TechBox",
    description="Controle de pedidos e estoque — Avaliação Final de Sistemas de Banco de Dados I (Case 02)",
)

# Dinheiro sai como texto ("10.00"), para não perder centavos.
ENCODERS_BY_TYPE[Decimal] = str

# Limita as conexões por processo; as outras requisições esperam a vez.
vagas_leitura = asyncio.Semaphore(10)
vagas_escrita = asyncio.Semaphore(10)

_url = urlparse(os.environ.get("DATABASE_URL", "mysql://techbox:techbox@127.0.0.1:3306/techbox"))
CONFIG_BANCO = dict(
    host=_url.hostname,
    port=_url.port or 3306,
    user=_url.username,
    password=_url.password,
    database=_url.path.lstrip("/"),
    charset="utf8mb4",
    cursorclass=DictCursor,
    autocommit=False,
    connect_timeout=5,
    # Espera no máximo 5 s por uma trava; fuso fixo de Brasília.
    init_command="SET SESSION innodb_lock_wait_timeout = 5, time_zone = '-03:00'",
)


# ---------------------------------------------------------------- conexão
async def vaga(request: Request):
    async with vagas_leitura if request.method == "GET" else vagas_escrita:
        yield


class Banco:
    """Atalho: banco.execute(sql, params) devolve o cursor, como no psycopg."""

    def __init__(self, con):
        self.con = con

    def execute(self, sql, params=None):
        cur = self.con.cursor()
        cur.execute(sql, params)
        return cur


def conexao(_: Annotated[None, Depends(vaga, scope="function")]):
    con = pymysql.connect(**CONFIG_BANCO)
    try:
        yield Banco(con)
        con.commit()
    except BaseException:
        con.rollback()
        raise
    finally:
        con.close()


# scope="function": o commit acontece antes de a resposta ser enviada.
Con = Annotated[Banco, Depends(conexao, scope="function")]


# ---------------------------------------------------------------- erros
@app.exception_handler(RequestValidationError)
def entrada_invalida(request, exc):
    erros = [{"campo": e["loc"], "erro": e["msg"]} for e in exc.errors()]
    return Response(json.dumps({"detail": erros}, ensure_ascii=False), 422,
                    media_type="application/json")


@app.exception_handler(pymysql.MySQLError)
def erro_do_banco(request, exc):
    codigo = exc.args[0] if exc.args else None
    if codigo == 1062:                       # UNIQUE / PRIMARY KEY repetida
        return JSONResponse({"detail": "Registro já existe"}, 409)
    if codigo in (3819, 1644):               # CHECK violado / SIGNAL dos gatilhos
        return JSONResponse({"detail": "Operação viola uma regra do banco"}, 409)
    if codigo in (1451, 1452):               # chave estrangeira
        return JSONResponse({"detail": "Referência inexistente ou em uso"}, 409)
    if codigo in (1205, 1213, 2003, 2006, 2013):  # trava, deadlock, conexão
        return JSONResponse({"detail": "Banco ocupado ou fora do ar; tente de novo"}, 503)
    if codigo in (1264, 1265, 1366, 1406):   # valor fora do tipo
        return JSONResponse({"detail": "Valor inválido"}, 422)
    return JSONResponse({"detail": "Erro no banco de dados"}, 500)


# ---------------------------------------------------------------- validação
def exigir_visivel(valor):
    if not any(c.isprintable() and not c.isspace() for c in valor):
        raise ValueError("precisa ter ao menos um caractere visível")
    return valor


Texto = Annotated[str, Field(max_length=200), AfterValidator(exigir_visivel)]
Email = Annotated[
    str,
    Field(max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"),
    AfterValidator(str.lower),
]


def exigir_formato_de_preco(valor):
    if isinstance(valor, bool) or (
        isinstance(valor, str)
        and not re.fullmatch(r"-?[0-9]+(\.[0-9]+)?([eE][0-9]+)?", valor.strip())
    ):
        raise ValueError("deve ser um número")
    return valor


def exigir_formato_de_id(valor):
    if not re.fullmatch(r"-?[0-9]+", str(valor)):
        raise ValueError("deve ser um número inteiro")
    return valor


def exigir_formato_de_data(valor):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", str(valor)):
        raise ValueError("use o formato AAAA-MM-DD")
    return valor


Id = Annotated[int, BeforeValidator(exigir_formato_de_id)]
Dia = Annotated[date, BeforeValidator(exigir_formato_de_data)]
Preco = Annotated[
    Decimal,
    Field(ge=0, max_digits=12, decimal_places=2),
    BeforeValidator(exigir_formato_de_preco),
]
Inteiro = Annotated[int, Field(strict=True)]
Quantidade = Annotated[Inteiro, Field(gt=0, le=1_000_000)]
Situacao = Literal["ATIVO", "INATIVO"]


class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ClienteNovo(Entrada):
    nome: Texto
    email: Email


class ProdutoNovo(Entrada):
    nome: Texto
    preco: Preco
    estoque: Inteiro = Field(ge=0, le=1_000_000_000)
    situacao: Situacao = "ATIVO"


class ProdutoAlteracao(Entrada):
    nome: Texto | None = None
    preco: Preco | None = None
    situacao: Situacao | None = None
    # Soma ou subtrai, para não sobrescrever vendas simultâneas.
    ajuste_estoque: Inteiro = Field(0, ge=-1_000_000_000, le=1_000_000_000)

    @model_validator(mode="after")
    def conferir_campos(self):
        if not self.model_fields_set:
            raise ValueError("informe ao menos um campo")
        if any(getattr(self, c) is None for c in self.model_fields_set):
            raise ValueError("campo não pode ser nulo")
        return self


class PedidoNovo(Entrada):
    cliente_id: Inteiro


class ItemNovo(Entrada):
    produto_id: Inteiro
    quantidade: Quantidade


# ---------------------------------------------------------------- auxiliares
def ou_404(linha, nome):
    if linha is None:
        raise HTTPException(404, f"{nome} não encontrado")
    return linha


def travar_pedido_aberto(con, pedido_id):
    # FOR UPDATE: duas requisições sobre o mesmo pedido passam uma de cada vez.
    pedido = ou_404(
        con.execute("SELECT * FROM pedidos WHERE id = %s FOR UPDATE", [pedido_id]).fetchone(),
        "Pedido",
    )
    if pedido["situacao"] != "ABERTO":
        raise HTTPException(409, f"Pedido está {pedido['situacao']}")
    return pedido


def ler_pedido(con, pedido_id):
    pedido = ou_404(
        con.execute("SELECT * FROM pedidos WHERE id = %s", [pedido_id]).fetchone(),
        "Pedido",
    )
    pedido["itens"] = con.execute(
        """SELECT i.produto_id, pr.nome AS produto, i.quantidade, i.preco_unitario,
                  i.quantidade * i.preco_unitario AS subtotal
           FROM itens_pedido i JOIN produtos pr ON pr.id = i.produto_id
           WHERE i.pedido_id = %s ORDER BY i.produto_id""",
        [pedido_id],
    ).fetchall()
    pedido["valor_total"] = sum((i["subtotal"] for i in pedido["itens"]), Decimal("0.00"))
    return pedido


def buscar_produto(con, produto_id, travar=False):
    sql = "SELECT * FROM produtos WHERE id = %s" + (" FOR UPDATE" if travar else "")
    return ou_404(con.execute(sql, [produto_id]).fetchone(), "Produto")


# ---------------------------------------------------------------- rotas
@app.get("/saude")
def saude(con: Con):
    con.execute("SELECT 1")
    return {"ok": True}


@app.post("/clientes", status_code=201)
def cadastrar_cliente(dados: ClienteNovo, con: Con):
    cur = con.execute("INSERT INTO clientes (nome, email) VALUES (%s, %s)",
                      [dados.nome, dados.email])
    return con.execute("SELECT * FROM clientes WHERE id = %s", [cur.lastrowid]).fetchone()


@app.get("/clientes")
def listar_clientes(con: Con):
    return con.execute("SELECT * FROM clientes ORDER BY id").fetchall()


@app.post("/produtos", status_code=201)
def cadastrar_produto(dados: ProdutoNovo, con: Con):
    cur = con.execute(
        "INSERT INTO produtos (nome, preco, estoque, situacao) VALUES (%s, %s, %s, %s)",
        [dados.nome, dados.preco, dados.estoque, dados.situacao],
    )
    return buscar_produto(con, cur.lastrowid)


@app.get("/produtos")
def listar_produtos(con: Con):
    return con.execute("SELECT * FROM produtos ORDER BY id").fetchall()


@app.get("/produtos/{produto_id}")
def consultar_produto(produto_id: Id, con: Con):
    return buscar_produto(con, produto_id)


@app.patch("/produtos/{produto_id}")
def alterar_produto(produto_id: Id, dados: ProdutoAlteracao, con: Con):
    buscar_produto(con, produto_id, travar=True)
    # estoque = estoque + ajuste: soma relativa, não sobrescreve vendas concorrentes.
    # Se o resultado ficar negativo, o CHECK ck_produtos_estoque recusa (409).
    con.execute(
        """UPDATE produtos SET nome = COALESCE(%s, nome),
                  preco = COALESCE(%s, preco),
                  situacao = COALESCE(%s, situacao),
                  estoque = estoque + %s
           WHERE id = %s""",
        [dados.nome, dados.preco, dados.situacao, dados.ajuste_estoque, produto_id],
    )
    return buscar_produto(con, produto_id)


@app.post("/pedidos", status_code=201)
def criar_pedido(dados: PedidoNovo, con: Con):
    ou_404(con.execute("SELECT 1 FROM clientes WHERE id = %s", [dados.cliente_id]).fetchone(),
           "Cliente")
    cur = con.execute("INSERT INTO pedidos (cliente_id) VALUES (%s)", [dados.cliente_id])
    return ler_pedido(con, cur.lastrowid)


@app.get("/pedidos/{pedido_id}")
def consultar_pedido(pedido_id: Id, con: Con):
    # REPEATABLE READ (padrão do InnoDB): pedido e itens vêm do mesmo instante.
    return ler_pedido(con, pedido_id)


@app.post("/pedidos/{pedido_id}/itens", status_code=201)
def adicionar_item(pedido_id: Id, dados: ItemNovo, con: Con):
    travar_pedido_aberto(con, pedido_id)
    produto = buscar_produto(con, dados.produto_id)
    if produto["situacao"] != "ATIVO":
        raise HTTPException(409, "Produto inativo")
    # O preço atual é copiado para o item (fica congelado no pedido).
    # PK (pedido_id, produto_id) recusa o mesmo produto duas vezes (409).
    con.execute(
        """INSERT INTO itens_pedido (pedido_id, produto_id, quantidade, preco_unitario)
           VALUES (%s, %s, %s, %s)""",
        [pedido_id, dados.produto_id, dados.quantidade, produto["preco"]],
    )
    return ler_pedido(con, pedido_id)


@app.delete("/pedidos/{pedido_id}/itens/{produto_id}")
def remover_item(pedido_id: Id, produto_id: Id, con: Con):
    travar_pedido_aberto(con, pedido_id)
    cur = con.execute("DELETE FROM itens_pedido WHERE pedido_id = %s AND produto_id = %s",
                      [pedido_id, produto_id])
    if cur.rowcount == 0:
        raise HTTPException(404, "Item não encontrado")
    return ler_pedido(con, pedido_id)


@app.post("/pedidos/{pedido_id}/confirmar")
def confirmar_pedido(pedido_id: Id, con: Con):
    travar_pedido_aberto(con, pedido_id)
    # Trava as linhas dos produtos do pedido, sempre na ordem do id,
    # para que confirmações simultâneas não entrem em deadlock.
    itens = con.execute(
        """SELECT pr.id, pr.nome, pr.estoque, pr.situacao, i.quantidade
           FROM itens_pedido i JOIN produtos pr ON pr.id = i.produto_id
           WHERE i.pedido_id = %s ORDER BY pr.id FOR UPDATE""",
        [pedido_id],
    ).fetchall()
    if not itens:
        raise HTTPException(409, "Pedido sem itens")
    for item in itens:
        if item["situacao"] != "ATIVO":
            raise HTTPException(409, f"Produto inativo: {item['nome']}")
    # Confere TODOS antes de baixar qualquer um; se um falhar, nada é alterado
    # (e o rollback da transação desfaz qualquer coisa já feita).
    faltando = [i["nome"] for i in itens if i["estoque"] < i["quantidade"]]
    if faltando:
        raise HTTPException(409, f"Estoque insuficiente: {', '.join(faltando)}")
    for item in itens:
        # "AND estoque >= %s" é uma segunda barreira, além do CHECK (estoque >= 0).
        cur = con.execute(
            "UPDATE produtos SET estoque = estoque - %s WHERE id = %s AND estoque >= %s",
            [item["quantidade"], item["id"], item["quantidade"]],
        )
        if cur.rowcount != 1:
            raise HTTPException(409, f"Estoque insuficiente: {item['nome']}")
    con.execute(
        "UPDATE pedidos SET situacao = 'CONFIRMADO', confirmado_em = NOW(6) WHERE id = %s",
        [pedido_id],
    )
    return ler_pedido(con, pedido_id)


@app.post("/pedidos/{pedido_id}/cancelar")
def cancelar_pedido(pedido_id: Id, con: Con):
    # Só pedidos ABERTOS podem ser cancelados; como o estoque só é baixado na
    # confirmação, cancelar não precisa devolver estoque.
    travar_pedido_aberto(con, pedido_id)
    con.execute(
        "UPDATE pedidos SET situacao = 'CANCELADO', cancelado_em = NOW(6) WHERE id = %s",
        [pedido_id],
    )
    return ler_pedido(con, pedido_id)


@app.get("/clientes/{cliente_id}/pedidos")
def pedidos_do_cliente(cliente_id: Id, con: Con):
    ou_404(con.execute("SELECT 1 FROM clientes WHERE id = %s", [cliente_id]).fetchone(),
           "Cliente")
    return con.execute(
        """SELECT p.id, p.situacao, p.criado_em, p.confirmado_em, p.cancelado_em,
                  COALESCE(SUM(i.quantidade * i.preco_unitario), 0) AS valor_total
           FROM pedidos p LEFT JOIN itens_pedido i ON i.pedido_id = p.id
           WHERE p.cliente_id = %s
           GROUP BY p.id, p.situacao, p.criado_em, p.confirmado_em, p.cancelado_em
           ORDER BY p.criado_em DESC, p.id DESC""",
        [cliente_id],
    ).fetchall()


# ---------------------------------------------------------------- relatórios
@app.get("/pedidos/{pedido_id}/total")
def total_do_pedido(pedido_id: Id, con: Con):
    ou_404(con.execute("SELECT 1 FROM pedidos WHERE id = %s", [pedido_id]).fetchone(), "Pedido")
    return con.execute(
        """SELECT %s AS pedido_id, COALESCE(SUM(quantidade * preco_unitario), 0) AS valor_total
           FROM itens_pedido WHERE pedido_id = %s""",
        [pedido_id, pedido_id],
    ).fetchone()


@app.get("/relatorios/quantidade-vendida")
def quantidade_vendida(con: Con):
    """Soma só itens de pedidos CONFIRMADOS; produtos sem venda aparecem com 0."""
    return con.execute(
        """SELECT pr.id, pr.nome,
                  CAST(COALESCE(SUM(CASE WHEN p.situacao = 'CONFIRMADO'
                                         THEN i.quantidade END), 0) AS SIGNED) AS quantidade_vendida
           FROM produtos pr
           LEFT JOIN itens_pedido i ON i.produto_id = pr.id
           LEFT JOIN pedidos p ON p.id = i.pedido_id
           GROUP BY pr.id, pr.nome
           ORDER BY quantidade_vendida DESC, pr.id"""
    ).fetchall()


@app.get("/relatorios/total-confirmado")
def total_confirmado(inicio: Dia, fim: Dia, con: Con):
    """Pedidos confirmados de `inicio` (incluso) até `fim` (excluso)."""
    if fim <= inicio:
        raise HTTPException(422, "fim deve ser depois de inicio")
    return con.execute(
        """SELECT %s AS inicio, %s AS fim,
                  COUNT(DISTINCT p.id) AS pedidos,
                  COALESCE(SUM(i.quantidade * i.preco_unitario), 0) AS valor_total
           FROM pedidos p JOIN itens_pedido i ON i.pedido_id = p.id
           WHERE p.situacao = 'CONFIRMADO'
             AND p.confirmado_em >= %s AND p.confirmado_em < %s""",
        [inicio, fim, inicio, fim],
    ).fetchone()


@app.get("/relatorios/nunca-vendidos")
def nunca_vendidos(con: Con):
    return con.execute(
        """SELECT pr.id, pr.nome, pr.situacao FROM produtos pr
           WHERE NOT EXISTS (
               SELECT 1 FROM itens_pedido i JOIN pedidos p ON p.id = i.pedido_id
               WHERE i.produto_id = pr.id AND p.situacao = 'CONFIRMADO')
           ORDER BY pr.id"""
    ).fetchall()
