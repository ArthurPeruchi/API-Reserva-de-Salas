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

## Cadastro de reservas — Semana 18

`POST /api/reservations` cadastra uma reserva para o usuário autenticado. Envie `Authorization: Bearer <access_token>` e um corpo como este, usando uma sala existente e datas futuras com fuso horário.

```json
{
  "room_id": 1,
  "start": "2027-01-15T14:00:00-03:00",
  "end": "2027-01-15T15:00:00-03:00",
  "reason": "Apresentação do projeto"
}
```

O usuário responsável vem do token validado e da consulta ao banco. O schema rejeita `user_id` enviado no corpo. O controller reutiliza `CurrentUser`, `DbSession`, `ReservationIn` e `ReservationOut` do grupo. O caso de uso em `app/usecases/reservation_usecases.py` verifica a existência da sala antes de gravar e confirma a transação. Uma falha de integridade provoca rollback e HTTP 409.

| Resultado | HTTP |
| --- | --- |
| Reserva cadastrada, com id, room_id, user_id, start, end e reason | 201 |
| Token ausente ou inválido | 401 |
| Sala inexistente | 404 |
| Alteração concorrente que impede a inserção por integridade | 409 |
| Campos inválidos, datas sem fuso, início no passado ou fim até o início | 422 |

As validações e a normalização dos horários para UTC reutilizam a entrega da branch `feat/reservation-validation`. Esta implementação parte dessa branch, correspondente ao PR #11. O bloqueio de sobreposição está integrado ao cadastro nesta branch, conforme a regra descrita abaixo.

```powershell
python -m pytest tests/test_reservation_create.py
```

Os testes do cadastro verificam persistência, vínculo com o usuário autenticado, UTC, validação, autenticação, sala inexistente e recuperação após falha de integridade.


## Consulta de reservas do usuário

As reservas do usuário autenticado podem ser consultadas em duas rotas, ambas exigindo o token Bearer descrito em **Login**:

| Rota | Descrição |
| --- | --- |
| `GET /api/reservations/me` | Lista paginada das reservas do usuário |
| `GET /api/reservations/me/{reservation_id}` | Detalhe de uma reserva do usuário |

As rotas não recebem `user_id`: o filtro usa sempre o usuário do token, e um `user_id` enviado na query string é ignorado. Assim, um usuário nunca enxerga as reservas de outro, nem mesmo um administrador, que recebe o mesmo 404 de qualquer outro usuário.

A listagem aceita `page` (a partir de 1) e `size`, cujos limites e valor padrão ficam em `app/schemas/common.py`. As reservas vêm da mais recente para a mais antiga pelo início (`start`), com o maior `id` primeiro em caso de empate, para que a paginação não repita nem pule itens. Uma página além do fim retorna HTTP 200 com `items` vazio, e o `total` permite calcular o número de páginas.

```json
{
  "items": [
    {
      "id": 12,
      "room_id": 3,
      "user_id": 1,
      "start": "2026-12-15T14:00:00Z",
      "end": "2026-12-15T15:00:00Z",
      "reason": "Apresentação do projeto"
    }
  ],
  "total": 1,
  "page": 1,
  "size": 20
}
```

O detalhe retorna HTTP 200 com os mesmos campos de cada item. Se o `id` não existir ou pertencer a outro usuário, a resposta é a mesma, HTTP 404 com "Reserva não encontrada.", para não revelar quais ids existem. Valores inválidos de `page`, `size` ou `reservation_id` (zero, negativo ou texto) retornam HTTP 422, e a ausência de token retorna HTTP 401, no mesmo formato de erro das demais rotas.

A consulta ao banco fica em `app/repositories/reservation_repository.py`, as regras em `app/usecases/reservation_usecases.py` e as rotas em `app/controllers/reservation_controller.py`. O schema `ReservationPage` descreve o envelope da listagem, e `ReservationOut` descreve cada reserva.

Para testar pelo Swagger em `/docs`, faça o login, use o botão **Authorize** e crie uma reserva em `POST /api/reservations` antes de consultar as rotas acima.

```powershell
python -m pytest tests/test_reservations.py
```

## Conflitos de reservas — Semana 18 (Davi)

O cadastro retorna HTTP 409 com `{"status": 409, "message": "A sala já possui uma reserva nesse intervalo."}`
quando há sobreposição com uma reserva existente da mesma sala. A regra vale para qualquer usuário,
inclusive administradores, e não depende do responsável pela reserva existente.

Há conflito quando as três condições são verdadeiras:

```text
mesma sala
início_existente < fim_novo
fim_existente > início_novo
```

Os intervalos são tratados como `[início, fim)`: o fim não ocupa o início do próximo horário.
Assim, 14h–15h e 15h–16h são permitidos, mas 14h–15h e 14h30–15h30 conflitam.
A regra também cobre reservas iguais, contidas, que envolvem outra reserva e que atravessam a meia-noite.
Salas diferentes podem ter reservas simultâneas. A comparação usa os instantes em UTC por meio
do `UtcDateTime` já implementado pelo grupo; não compara apenas o texto do horário ou seu fuso.

O repositório `app/repositories/reservation_repository.py` executa a consulta de sobreposição
e a inserção em um único `INSERT ... SELECT ... WHERE NOT EXISTS ... RETURNING`.
O caso de uso mantém o controle da transação: confirma quando uma reserva foi inserida,
faz rollback e responde 409 quando o intervalo está ocupado, e preserva o tratamento anterior
dos demais erros de integridade. As validações de datas e o 404 para sala inexistente continuam
na implementação do grupo.

O projeto usa SQLite, que serializa escritas. A operação única evita a janela entre consultar
e inserir no fluxo de cadastro da API. Esse comportamento é testado com duas requisições
simultâneas, sessões independentes e um banco em arquivo, no modo DELETE do SQLite.
Uma migração para outro SGBD exige revisar sua estratégia de concorrência; não há trigger
que bloqueie inserções diretas fora deste fluxo.
Referências: [isolamento do SQLite](https://www.sqlite.org/isolation.html) e
[INSERT a partir de SELECT no SQLAlchemy](https://docs.sqlalchemy.org/en/20/tutorial/data_insert.html#insert-from-select).

Nesta integração, todas as reservas presentes na tabela ocupam seu intervalo. Uma reserva
removida deixa de bloquear o horário. Se o cancelamento do grupo mantiver registros com status
de cancelado, será necessário acrescentar esse filtro à consulta de conflito e aos testes.
A rota e as permissões de cancelamento não fazem parte desta alteração.

```powershell
python -m pytest tests/test_reservation_conflicts.py -v
python -m pytest
```

A suíte de conflitos contém **10 cenários**:

1. Reserva idêntica à existente.
2. Sobreposição no início da reserva existente.
3. Sobreposição no fim da reserva existente.
4. Reserva contida no intervalo existente.
5. Reserva consecutiva, começando quando a anterior termina.
6. Mesmo intervalo em outra sala.
7. Conflito solicitado por outro usuário.
8. Mesmo instante informado com outro fuso horário.
9. Cadastro válido após uma tentativa recusada por conflito.
10. Duas requisições simultâneas: apenas uma reserva é gravada.

Os testes também conferem a resposta HTTP e a persistência no banco. Os quatro primeiros
cenários reutilizam uma função parametrizada; os demais são testes individuais.

## Cancelamento de reservas

`DELETE /api/reservations/{id}` cancela uma reserva e a remove do banco. Envie `Authorization: Bearer <access_token>`. A resposta de sucesso é HTTP 204 sem corpo, como nas demais exclusões.

Somente o usuário dono da reserva ou um administrador pode cancelá-la. Reservas que já começaram não podem ser canceladas, preservando o histórico de uso da sala. O caso de uso `cancel_reservation`, em `app/usecases/reservation_usecases.py`, busca a reserva pelo `app/repositories/reservation_repository.py` e aplica essas regras antes de excluir.

| Resultado | HTTP |
| --- | --- |
| Reserva cancelada | 204 |
| Token ausente ou inválido | 401 |
| Reserva de outro usuário, sem papel de administrador | 403 |
| Reserva inexistente ou já cancelada | 404 |
| Reserva que já começou | 409 |
| Id não numérico | 422 |

```powershell
python -m pytest tests/test_reservation_cancel.py
```

## **Fluxo de trabalho no Git**

- Uma branch por tarefa (`feat/db-migrations`, `feat/seed`, `feat/rooms-crud`, ...).
- Commits pequenos, com mensagem descritiva.
- Pull Request revisado por outro membro antes de ir para a `main`.


