# API de Reserva de Salas

API REST para reservar salas, com cadastro e login de usuários, permissões (usuário e administrador) e bloqueio de reservas em conflito.

## **Stack**

FastAPI · SQLAlchemy 2 · Alembic · Pydantic · bcrypt · PyJWT · pytest (TestClient) · SQLite

## **Pré-requisitos**

- [Python](https://www.python.org/downloads/) 3.10 ou superior
- [Git](https://git-scm.com/downloads)

## **Como rodar**

```powershell
# 1. Clonar o repositório e entrar na pasta do projeto
git clone https://github.com/ArthurPeruchi/API-Reserva-de-Salas.git
cd API-Reserva-de-Salas

# 2. Criar e ativar o ambiente virtual
python -m venv .venv
.venv\Scripts\activate        # Linux/macOS: source .venv/bin/activate

# 3. Instalar as dependências
pip install -r requirements.txt

# 4. Configurar as variáveis de ambiente
copy .env.example .env        # Linux/macOS: cp .env.example .env
# Depois edite o arquivo .env, preenchendo DATABASE_URL, ADMIN_EMAIL, ADMIN_PASSWORD e JWT_SECRET

# 5. Aplicar as migrations e cadastrar os dados de desenvolvimento
python -m alembic upgrade head
python -m app.seed

# 6. Subir a API
uvicorn app.main:app --reload
```

Para confirmar que a API subiu, acesse http://127.0.0.1:8000/api/health: a resposta deve ser `{"status": "ok"}`. A documentação interativa (Swagger) fica em http://127.0.0.1:8000/docs. O banco SQLite (`reservas.db`) é criado na pasta de onde a API é executada.

**Problemas comuns no Windows:** se `.venv\Scripts\activate` for bloqueado, rode `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` no PowerShell. Se `pytest.exe` for bloqueado, use `python -m pytest`.

## **Testes**

Com o ambiente virtual ativo, rode a suíte completa na raiz do projeto:

```powershell
python -m pytest
python -m pytest tests/test_login.py   # só um arquivo
python -m pytest -k jwt                # só testes com "jwt" no nome
```

| Arquivo | O que cobre |
| --- | --- |
| `test_database.py` | migrations, e-mail único, chaves estrangeiras e bloqueio de exclusão |
| `test_health.py` | rota `/api/health` |
| `test_security.py` | hash e verificação de senhas com bcrypt |
| `test_seed.py` | seed idempotente, sem duplicatas |
| `test_jwt_service.py` | geração e validação dos tokens JWT |
| `test_register.py` | cadastro de usuários |
| `test_login.py` | login, proteção de rotas e erros 401/403 |
| `test_reservation.py` | cadastro e consulta das reservas do usuário |
| `test_reservation_conflicts.py` | regra de conflito de horário, inclusive concorrência |
| `test_reservation_cancel.py` | cancelamento e permissões |

Os testes não dependem do `.env`: o `tests/conftest.py` define um banco SQLite em memória e um `JWT_SECRET` de teste. O GitHub Actions roda a mesma suíte em todo pull request, e o merge só é liberado com o check **Testes** verde.

## **Arquitetura**

O fluxo de uma requisição segue sempre no mesmo sentido: `controller → usecase → repository → model`.

```
app/
  main.py              # cria o app e registra controllers e handlers de erro
  seed.py              # popula o banco (admin e salas de exemplo)
  core/                # hash e verificação de senhas com bcrypt
  controllers/         # rotas HTTP: recebem a requisição e devolvem a resposta
  usecases/            # regras de negócio (uma função por ação do sistema)
  repositories/        # acesso ao banco (consultas com SQLAlchemy)
  models/              # tabelas do banco (SQLAlchemy)
  schemas/             # modelos Pydantic de entrada e saída
  infrastructure/      # detalhes técnicos: config, banco e tokens JWT
alembic/               # migrations
tests/                 # testes automatizados
```

## **Autenticação**

As rotas públicas são `POST /api/register`, `POST /api/login` e `GET /api/rooms`. Todas as outras exigem `Authorization: Bearer <access_token>`.

- **Cadastro** (`POST /api/register`): corpo com `name` (1 a 150 caracteres), `email` e `password` (1 a 72 bytes em UTF-8). Cria um usuário com papel `user` e retorna 201 com `id`, `name`, `email` e `role`. Só o hash bcrypt é gravado. E-mail repetido retorna 409; campos extras, como `role`, retornam 422.
- **Login** (`POST /api/login`): corpo com `email` e `password`. Retorna 200 com `access_token`, `token_type` (`bearer`) e `expires_in` (segundos). Senha errada e e-mail inexistente retornam a mesma resposta, 401 "E-mail ou senha inválidos.".
- **Token:** JWT assinado com HS256, com as claims `sub` (id do usuário), `role`, `iat` e `exp`. A validade vem de `JWT_EXPIRE_MINUTES` (padrão 60) e o `JWT_SECRET` precisa ter pelo menos 32 bytes. Não há logout nem revogação: o token vale até expirar.
- **Papéis:** `user` e `admin`. O papel é lido do banco a cada requisição, não do token, então uma mudança vale imediatamente.
- **Erros:** token ausente, inválido, expirado ou de usuário removido retorna 401 com o cabeçalho `WWW-Authenticate: Bearer`. Usuário comum em rota de administrador retorna 403.
- `GET /api/auth/me` devolve os dados do usuário autenticado.

Exemplo de login:

```json
{
  "email": "jorge@example.com",
  "password": "SenhaDev123!"
}
```

Para gerar um `JWT_SECRET`: `python -c "import secrets; print(secrets.token_urlsafe(48))"`. No Swagger, clique em **Authorize** e cole apenas o token, sem a palavra `Bearer`.

## **Salas (CRUD)**

| Método | Rota | Acesso | Sucesso |
| --- | --- | --- | --- |
| GET | /api/rooms?page=1&size=10 | público | 200 com a lista paginada |
| GET | /api/rooms/{id} | autenticado | 200 com a sala |
| POST | /api/rooms | admin | 201 com a sala criada |
| PUT | /api/rooms/{id} | admin | 200 com a sala atualizada |
| DELETE | /api/rooms/{id} | admin | 204 sem corpo |

Corpo do POST e do PUT (o PUT exige todos os campos): `{"name": "Sala 101", "capacity": 30, "location": "Bloco A"}`. Erros: 404 se a sala não existe, 409 se o nome já está em uso ou se a sala tem reservas, 422 se o payload é inválido.

## **Reservas**

Todas as rotas exigem o token Bearer.

| Rota | O que faz | Sucesso |
| --- | --- | --- |
| `POST /api/reservations` | Cadastra uma reserva para o usuário autenticado | 201 |
| `GET /api/reservations/me` | Lista paginada das reservas do usuário | 200 |
| `GET /api/reservations/me/{reservation_id}` | Detalhe de uma reserva do usuário | 200 |
| `DELETE /api/reservations/{reservation_id}` | Cancela (remove) uma reserva | 204 |

Exemplo de cadastro, com uma sala existente e datas futuras **com fuso horário**:

```json
{
  "room_id": 1,
  "start": "2027-01-15T14:00:00-03:00",
  "end": "2027-01-15T15:00:00-03:00",
  "reason": "Apresentação do projeto"
}
```

**Regras**

- **Horários:** são gravados e devolvidos em UTC, com `Z` (`17:00:00-03:00` volta como `20:00:00Z`). A conversão para o fuso local é do cliente.
- **Responsável:** vem do token; `user_id` no corpo é rejeitado.
- **Conflito:** há conflito (409) quando a sala já tem uma reserva com `início_existente < fim_novo` e `fim_existente > início_novo`. Os intervalos são `[início, fim)`, então 14h–15h e 15h–16h são permitidos. A regra vale para qualquer usuário, inclusive administradores. A verificação e a inserção acontecem em um único `INSERT ... SELECT ... WHERE NOT EXISTS`, sem janela entre consultar e gravar.
- **Consulta:** as rotas `/me` usam sempre o usuário do token. Reserva inexistente ou de outro usuário (mesmo para administrador) retorna 404 "Reserva não encontrada.". A listagem segue o padrão de paginação e vem do início mais recente para o mais antigo.
- **Cancelamento:** só o dono ou um administrador pode cancelar. O dono só cancela reservas que ainda não começaram (409 se já começou); o administrador cancela qualquer uma, inclusive em andamento ou finalizada, o que também permite excluir salas com histórico. A reserva é removida do banco.

**Erros**

| HTTP | Quando |
| --- | --- |
| 401 | Token ausente ou inválido |
| 403 | Cancelar reserva de outro usuário, sem ser administrador |
| 404 | Sala ou reserva inexistente |
| 409 | Conflito de horário, ou cancelamento de reserva que já começou |
| 422 | Campos inválidos, datas sem fuso, início no passado, fim até o início, `page`/`size`/id inválidos |

Exemplo de resposta da listagem:

```json
{
  "data": [
    {
      "id": 12,
      "room_id": 3,
      "user_id": 1,
      "start": "2026-12-15T14:00:00Z",
      "end": "2026-12-15T15:00:00Z",
      "reason": "Apresentação do projeto"
    }
  ],
  "page": 1,
  "size": 10,
  "total": 1
}
```

## **Padrão de respostas e erros**

Sucesso: listar retorna 200 com o envelope paginado, buscar por id e atualizar retornam o recurso (200), criar retorna 201 com o recurso e excluir retorna 204 sem corpo.

Todo erro segue o mesmo corpo JSON. Erros de validação (422) incluem também a lista `errors`:

```json
{
  "status": 422,
  "message": "Dados inválidos.",
  "errors": [
    { "field": "capacity", "message": "Deve ser maior que 0." }
  ]
}
```

| Código | Quando acontece |
| --- | --- |
| 400 | JSON malformado |
| 401 | Não autenticado ou token inválido |
| 403 | Autenticado, mas sem permissão |
| 404 | Recurso ou rota inexistente |
| 405 | Método HTTP não permitido |
| 409 | Conflito com o estado dos dados (nome de sala repetido, sala com reservas, horário ocupado) |
| 422 | Dados inválidos |
| 500 | Erro interno (o detalhe fica no log, não vai ao cliente) |

**Paginação:** as listagens aceitam `page` (inteiro, mínimo 1, padrão 1) e `size` (de 1 a 100, padrão 10). A resposta traz os itens em `data`, além de `page`, `size` e `total` (total de registros). Uma página além da última devolve `data` vazio com status 200; valores inválidos devolvem 422.

## **Banco de dados e seed**

| Tabela | Campos |
| --- | --- |
| users | id, name, email único, password_hash, role |
| rooms | id, name (único), capacity, location |
| reservations | id, room_id, user_id, start, end, reason |

As chaves estrangeiras usam `ON DELETE RESTRICT`: uma sala ou um usuário com reservas não pode ser excluído. Aplique as migrations antes de subir a API; para alterações futuras, gere a migration e revise o conteúdo antes de aplicar:

```powershell
python -m alembic upgrade head
python -m alembic revision --autogenerate -m "descricao"
```

O seed (`python -m app.seed`, depois das migrations) cria o administrador com `ADMIN_EMAIL` e `ADMIN_PASSWORD` do `.env` (no `.env.example`: `admin@dominio.com` / `AdminDev123!`, apenas para uso local) e quatro salas: Sala 101 (30 lugares), Sala 102 (40), Laboratório de Informática (25) e Sala de Reuniões (10). Ele é idempotente: registros que já existem são preservados, inclusive a senha, então rodar de novo não duplica nada.

## **Fluxo de trabalho no Git**

- Uma branch por tarefa (`feat/db-migrations`, `feat/seed`, `feat/rooms-crud`, ...).
- Commits pequenos, com mensagem descritiva.
- Pull Request revisado por outro membro antes de ir para a `main`.