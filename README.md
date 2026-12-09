# API de Reserva de Salas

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

Para confirmar que a API subiu, acesse http://127.0.0.1:8000/api/health: a resposta deve ser `{"status": "ok"}`.

Documentação interativa (Swagger): http://127.0.0.1:8000/docs

O banco de dados SQLite (`reservas.db`) é criado localmente na raiz do projeto, na pasta de onde a API é executada.

### **Problemas comuns no Windows**

- **`.venv\Scripts\activate` bloqueado por política de execução:** rode `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` no PowerShell e tente de novo.
- **`pytest.exe` bloqueado por política de controle de aplicativos:** use `python -m pytest` (veja a seção Testes).

## **Testes**

Com o ambiente virtual ativo, rode a suíte completa na raiz do projeto:

```powershell
python -m pytest
```

Para rodar só um arquivo ou só os testes cujo nome contém uma palavra:

```powershell
python -m pytest tests/test_login.py
python -m pytest -k jwt
```

| Arquivo | O que cobre |
| --- | --- |
| `test_database.py` | migrations, e-mail único, chaves estrangeiras e bloqueio de exclusão |
| `test_health.py` | rota `/api/health` |
| `test_security.py` | hash e verificação de senhas com bcrypt |
| `test_seed.py` | seed idempotente, sem duplicatas |
| `test_jwt_service.py` | geração e validação dos tokens JWT |
| `test_login.py` | login, proteção de rotas e erros 401/403 |
| `test_register.py` | cadastro de usuários |
| `test_reservation.py` | cadastro e consulta das reservas do usuário |
| `test_reservation_conflicts.py` | regra de conflito de horário, inclusive concorrência |
| `test_reservation_cancel.py` | cancelamento e permissões |

Os testes não dependem do `.env`, porque o `tests/conftest.py` define um banco SQLite em memória e um `JWT_SECRET` de teste. O GitHub Actions roda a mesma suíte em todo pull request, e o merge só é liberado com o check **Testes** verde.

## **Arquitetura**

O projeto é organizado em camadas. O fluxo de uma requisição segue sempre no mesmo sentido:

`controller → usecase → repository → model`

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

## **Salas (CRUD)**

| Método | Rota | Acesso | Sucesso |
| --- | --- | --- | --- |
| GET | /api/rooms?page=1&size=10 | público | 200 com a lista paginada (veja Paginação) |
| GET | /api/rooms/{id} | autenticado | 200 com a sala |
| POST | /api/rooms | admin | 201 com a sala criada |
| PUT | /api/rooms/{id} | admin | 200 com a sala atualizada |
| DELETE | /api/rooms/{id} | admin | 204 sem corpo |

Corpo do POST e do PUT: `{"name": "Sala 101", "capacity": 30, "location": "Bloco A"}`. O PUT exige todos os campos.

Erros: 404 se a sala não existe, 409 se o nome já está em uso ou se a sala tem reservas, 422 se o payload é inválido.

## **Autenticação e autorização**

As rotas protegidas exigem o cabeçalho `Authorization: Bearer <token>`. As rotas públicas são `POST /api/register`, `POST /api/login` e `GET /api/rooms`.

| Situação | Resposta |
| --- | --- |
| Sem o cabeçalho, ou com esquema diferente de Bearer | 401 "Não autenticado." |
| Token malformado ou com assinatura inválida | 401 "Token inválido." |
| Token expirado | 401 "Token expirado." |
| Token válido, mas o usuário não existe mais | 401 "Token inválido." |
| Usuário comum em rota de admin | 403 "Acesso restrito a administradores." |

Toda resposta 401 inclui o cabeçalho `WWW-Authenticate: Bearer`. O papel do usuário (`user` ou `admin`) é lido do banco a cada requisição, não do token: se ele mudar, vale imediatamente, e um administrador rebaixado perde o acesso sem esperar o token expirar.

No Swagger (`/docs`), as rotas protegidas mostram um cadeado. Clique em **Authorize** e cole apenas o token, sem a palavra `Bearer`.

## **Padrão de respostas e erros**

### 1. **Formato de sucesso:**

Padrão adotado para as rotas de CRUD:

| Operação | Status | Corpo |
| --- | --- | --- |
| Listar | 200 | Envelope paginado (veja Paginação) |
| Buscar por id | 200 | O recurso |
| Criar | 201 | O recurso criado |
| Atualizar (`PUT`) | 200 | O recurso atualizado, com todos os campos substituídos |
| Excluir | 204 | Sem corpo |

### 2. **Formato de erro:**

Toda resposta de erro segue o mesmo corpo JSON:

```json
{
  "status": 404,
  "message": "Sala não encontrada."
}
```

Erros de validação (422) incluem também a lista `errors`, com o campo e o motivo de cada problema:

```json
{
  "status": 422,
  "message": "Dados inválidos.",
  "errors": [
    { "field": "name", "message": "Deve ter no mínimo 1 caractere(s)." },
    { "field": "capacity", "message": "Deve ser maior que 0." }
  ]
}
```

### 3. **Códigos de status:**

| Código | Quando acontece |
| --- | --- |
| 400 | JSON malformado no corpo da requisição |
| 401 | Não autenticado ou token inválido |
| 403 | Autenticado, mas sem permissão para a ação |
| 404 | Recurso ou rota inexistente |
| 405 | Método HTTP não permitido na rota |
| 409 | Conflito com o estado atual dos dados, como excluir uma sala que possui reservas |
| 422 | Dados inválidos (campo ausente, tipo errado, valor fora do limite) |
| 500 | Erro interno; o detalhe fica no log e não é enviado ao cliente |

### 4. **Paginação:**

As listagens aceitam os parâmetros de query abaixo:

| Parâmetro | Regra | Padrão |
| --- | --- | --- |
| `page` | inteiro, mínimo 1 | 1 |
| `size` | inteiro de 1 a 100 | 10 |

Exemplo: `GET /api/rooms?page=2&size=5`

A resposta traz os itens em `data` e o total de registros no banco em `total`:

```json
{
  "data": [],
  "page": 2,
  "size": 5,
  "total": 3
}
```

Uma página além da última devolve `data` vazio com status 200. Valores inválidos, como `page=0` ou `size=101`, devolvem 422.

## **Banco de dados e migrations**

O banco usa SQLAlchemy 2 e três tabelas.

| Tabela | Campos |
| --- | --- |
| users | id, name, email único, password_hash, role |
| rooms | id, name, capacity, location |
| reservations | id, room_id, user_id, start, end, reason |

Cada reserva pertence a um usuário e uma sala. User.reservations e Room.reservations permitem consultar as reservas relacionadas. O seed grava o hash bcrypt em password_hash. O papel aceita user e admin, com user como padrão.

Depois de configurar o .env, aplique a migration antes de subir a API.

```powershell
python -m alembic upgrade head
python -m alembic current
```

A configuração usa get_settings().database_url e ativa PRAGMA foreign_keys=ON em cada conexão SQLite. Engines criados por create_database_engine também recebem essa configuração. Para bancos em memória, StaticPool compartilha a conexão entre as sessões e threads dos testes.

As chaves estrangeiras usam ON DELETE RESTRICT. A exclusão de sala ou usuário com reservas é bloqueada pelo banco. As relationships usam passive_deletes="all" para preservar esse comportamento mesmo com reservas carregadas na sessão.

Para conferir upgrade e downgrade em um banco novo, use um nome de arquivo que ainda não exista.

```powershell
$env:DATABASE_URL = "sqlite:///./verificacao_membro2.db"
python -m alembic upgrade head
python -m alembic check
python -m alembic downgrade base
python -m alembic upgrade head
Remove-Item Env:DATABASE_URL
```

downgrade base remove as tabelas e todos os seus dados. Os testes de tests/test_database.py usam um banco temporário para verificar o ciclo das migrations, e-mail único, chaves estrangeiras e bloqueio de exclusão com a coleção carregada e descarregada.

Para alterações futuras, gere uma migration e revise o conteúdo antes de aplicar.

```powershell
python -m alembic revision --autogenerate -m "descricao"
python -m alembic upgrade head
```

## **Seed (dados iniciais)**

Copie `.env.example` para `.env` e execute na raiz do projeto, após aplicar as migrations:

```powershell
python -m app.seed
```

Credenciais de desenvolvimento fornecidas no `.env.example` (use apenas localmente):

| Variável | Valor |
| --- | --- |
| ADMIN_EMAIL | admin@dominio.com |
| ADMIN_PASSWORD | AdminDev123! |

O seed lê `ADMIN_EMAIL`, `ADMIN_PASSWORD` e `DATABASE_URL` do `.env`; variáveis do ambiente têm precedência. As credenciais são obrigatórias. O administrador é criado com nome `Administrador` e papel `admin`. A senha é gravada somente como hash bcrypt em `users.password_hash`, usando `app/core/security.py`, sem passlib. Senhas novas devem ter de 1 a 72 bytes em UTF-8; senhas maiores são rejeitadas sem truncamento. Consulte a [documentação do bcrypt](https://github.com/pyca/bcrypt).

São cadastradas quatro salas: Sala 101 (30 lugares), Sala 102 (40), Laboratório de Informática (25) e Sala de Reuniões (10), cada uma com sua localização.

Antes de inserir, o seed consulta o usuário pelo e-mail e cada sala pelo nome. Registros existentes são preservados, incluindo senha, papel, capacidade e localização. Alterar a senha no `.env` não troca a senha de um usuário já cadastrado. Todas as inserções são realizadas em uma única transação.

A migration `0002` adiciona um índice `UNIQUE` em `rooms.name`, impedindo nomes repetidos também em inserções feitas fora do seed. Se já houver nomes duplicados, eles precisam ser corrigidos antes de aplicar a migration; nenhum registro é excluído automaticamente. Em caso de `IntegrityError`, o comando do seed faz rollback e repete as consultas e inserções, preservando os registros gravados por outra execução. As tentativas são limitadas a seis; erros persistentes são propagados sem confirmar dados parciais.

Em um banco vazio, a primeira execução informa `1 administrador(es) e 4 sala(s) criados`. A segunda informa `0 administrador(es) e 0 sala(s) criados`. Se faltar uma sala, somente ela será inserida novamente.

## **Cadastro de usuários**

O cadastro está disponível em `POST /api/register`, com os campos `name`, `email` e `password`. A rota é pública e cria o usuário com papel `user`.

```json
{
  "name": "Jorge",
  "email": "jorge@example.com",
  "password": "SenhaDev123!"
}
```

O sucesso retorna HTTP 201 com `id`, `name`, `email` e `role`. O nome tem os espaços das extremidades removidos e deve conter entre 1 e 150 caracteres. O e-mail é validado e salvo em letras minúsculas. O cadastro verifica e-mails existentes sem distinguir maiúsculas e minúsculas, incluindo registros antigos. A senha aceita de 1 a 72 bytes em UTF-8, seguindo a função bcrypt já existente em `app/core/security.py`. Campos adicionais, como `role`, são rejeitados.

O banco recebe somente o hash da senha. O schema `UserRead` limita os campos devolvidos na resposta. E-mail repetido retorna HTTP 409 e dados inválidos retornam HTTP 422, com os campos `status`, `message` e, na validação, `errors`. O tratamento de erros reutiliza `app/exceptions.py` e `app/controllers/error_handlers.py` do grupo.

A consulta e a inserção ficam em `app/repositories/user_repository.py`. O controller fica em `app/controllers/auth_controller.py` e o fluxo do cadastro em `app/usecases/auth_usecases.py`, incluindo o rollback e o tratamento da restrição UNIQUE caso outro cadastro com o mesmo e-mail seja confirmado após a consulta inicial.

## **Tokens JWT**

O serviço `app/infrastructure/jwt_service.py` gera e valida os tokens de acesso com PyJWT, usando HS256. Ele não conhece HTTP: quem expõe as rotas (login e autenticação) decide a resposta.

| Variável | Padrão | Descrição |
| --- | --- | --- |
| JWT_SECRET | (obrigatória para usar tokens) | Chave de assinatura com pelo menos 32 bytes |
| JWT_EXPIRE_MINUTES | 60 | Validade do token, de 1 a 1440 minutos |

Gere um segredo próprio, nunca o reaproveite entre ambientes:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

| Função | Retorno | Erros |
| --- | --- | --- |
| `create_access_token(user_id, role)` | token em texto | `ValueError` para id não positivo ou papel fora de `user`/`admin` |
| `decode_access_token(token)` | `TokenPayload(user_id, role, expires_at)` | `InvalidTokenError` com `message` "Token expirado." ou "Token inválido." |

O token carrega `sub` (id do usuário, em texto), `role`, `iat` e `exp`. A validação exige essas quatro claims, aceita somente HS256 (tokens com `alg: none` ou outro algoritmo são recusados) e confere que `sub` é um inteiro positivo e `role` um papel conhecido. Sem `JWT_SECRET`, ou com menos de 32 bytes, as duas funções lançam `JWTConfigError`, que é um erro de configuração do servidor (500), e não do cliente.

## **Login de usuários**

O login está disponível em `POST /api/login`, com os campos `email` e `password`. A rota é pública e devolve um token JWT, gerado pelo serviço descrito em **Tokens JWT**.

```json
{
  "email": "jorge@example.com",
  "password": "SenhaDev123!"
}
```

O sucesso retorna HTTP 200 com `access_token`, `token_type` (`bearer`) e `expires_in`, a validade em segundos. O e-mail é comparado sem distinguir maiúsculas e minúsculas. Senhas acima de 72 bytes em UTF-8 nunca coincidem com um hash bcrypt, então retornam HTTP 401.

Senha incorreta e e-mail inexistente retornam a mesma resposta, HTTP 401 com "E-mail ou senha inválidos.", e o bcrypt roda nos dois casos, para que nem a mensagem nem o tempo de resposta revelem quais e-mails estão cadastrados. Dados inválidos retornam HTTP 422 e JSON malformado retorna HTTP 400, no mesmo formato de erro do cadastro.

Nas rotas protegidas, envie `Authorization: Bearer <access_token>`. A dependência `get_current_user`, em `app/controllers/dependencies.py`, valida o token e carrega o usuário no banco a cada requisição, então o `role` vem sempre do banco e uma mudança de papel vale imediatamente. `require_admin` reutiliza essa validação e exige o papel `admin`. Token ausente, inválido, expirado ou de um usuário removido retorna HTTP 401 com `WWW-Authenticate: Bearer`, e papel insuficiente retorna HTTP 403. `GET /api/auth/me` devolve `id`, `name`, `email` e `role` do usuário autenticado.

Não há logout nem revogação: o token vale até expirar. A autenticação fica em `app/usecases/auth_usecases.py` e as rotas em `app/controllers/auth_controller.py`.

## **Reservas**

Todas as rotas de reservas exigem `Authorization: Bearer <access_token>` (veja **Login de usuários**). O código fica em `app/controllers/reservation_controller.py`, `app/usecases/reservation_usecases.py` e `app/repositories/reservation_repository.py`.

| Rota | O que faz | Sucesso |
| --- | --- | --- |
| `POST /api/reservations` | Cadastra uma reserva para o usuário autenticado | 201 |
| `GET /api/reservations/me` | Lista paginada das reservas do usuário | 200 |
| `GET /api/reservations/me/{reservation_id}` | Detalhe de uma reserva do usuário | 200 |
| `DELETE /api/reservations/{reservation_id}` | Cancela (remove) uma reserva | 204 |

### Cadastro

Envie uma sala existente e datas futuras **com fuso horário**:

```json
{
  "room_id": 1,
  "start": "2027-01-15T14:00:00-03:00",
  "end": "2027-01-15T15:00:00-03:00",
  "reason": "Apresentação do projeto"
}
```

O responsável vem do token; o schema rejeita `user_id` no corpo. Os horários são gravados em UTC e devolvidos em UTC, com `Z` (por exemplo, `17:00:00-03:00` volta como `20:00:00Z`). A conversão para o fuso local é responsabilidade do cliente.

| Resultado | HTTP |
| --- | --- |
| Reserva cadastrada (`id`, `room_id`, `user_id`, `start`, `end`, `reason`) | 201 |
| Token ausente ou inválido | 401 |
| Sala inexistente | 404 |
| Sala já reservada no intervalo, ou falha de integridade | 409 |
| Campos inválidos, datas sem fuso, início no passado ou fim até o início | 422 |

### Conflitos de horário

O cadastro retorna 409 (`"A sala já possui uma reserva nesse intervalo."`) quando há sobreposição na mesma sala, para qualquer usuário, inclusive administradores. Há conflito quando:

```text
mesma sala  E  início_existente < fim_novo  E  fim_existente > início_novo
```

Os intervalos são `[início, fim)`: 14h–15h e 15h–16h são permitidos; 14h–15h e 14h30–15h30 conflitam. Salas diferentes podem ter reservas simultâneas, e a comparação usa os instantes em UTC, não o texto do horário.

A consulta de sobreposição e a inserção acontecem em um único `INSERT ... SELECT ... WHERE NOT EXISTS ... RETURNING`, sem janela entre verificar e gravar. O caso de uso confirma a transação quando a reserva é inserida e faz rollback com 409 quando o intervalo está ocupado. O SQLite serializa as escritas; uma migração para outro SGBD exige revisar essa estratégia de concorrência.

### Consulta do usuário

As rotas `/me` não recebem `user_id`: o filtro usa sempre o usuário do token. O detalhe de uma reserva inexistente ou de outro usuário (inclusive para administradores) retorna o mesmo 404, `"Reserva não encontrada."`, para não revelar quais ids existem.

A listagem usa o envelope padrão de paginação (veja **Padrão de respostas e erros**), com `page` a partir de 1 e `size` de 1 a 100 (padrão 10). A ordem é do início mais recente para o mais antigo, com o maior `id` primeiro em caso de empate. Uma página além do fim retorna 200 com `data` vazio.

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

Valores inválidos de `page`, `size` ou `reservation_id` retornam 422.

### Cancelamento

Somente o dono da reserva ou um administrador pode cancelá-la, e uma reserva que já começou não pode ser cancelada, para preservar o histórico de uso da sala. A reserva é removida do banco, então o horário volta a ficar livre.

| Resultado | HTTP |
| --- | --- |
| Reserva cancelada (sem corpo) | 204 |
| Token ausente ou inválido | 401 |
| Reserva de outro usuário, sem papel de administrador | 403 |
| Reserva inexistente ou já cancelada | 404 |
| Reserva que já começou | 409 |
| Id não numérico | 422 |

## **Fluxo de trabalho no Git**

- Uma branch por tarefa (`feat/db-migrations`, `feat/seed`, `feat/rooms-crud`, ...).
- Commits pequenos, com mensagem descritiva.
- Pull Request revisado por outro membro antes de ir para a `main`.