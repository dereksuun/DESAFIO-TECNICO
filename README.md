# Desafio Full Stack: Flask + PostgreSQL + Redis Queue + Angular

Projeto full stack com escrita assíncrona de produtos via fila Redis.

## Stack

- Backend: Python 3.11 + Flask + JWT
- Banco: PostgreSQL
- Fila: Redis (LIST em `products_queue`)
- Worker: processo separado consumindo fila com `BLPOP`
- Frontend: Angular
- Orquestração: Docker Compose

## Arquitetura (resumo)

- `GET /products` lê direto do PostgreSQL.
- `POST/PUT/DELETE /products` não escrevem no banco direto.
- Essas rotas enfileiram mensagens no Redis (`RPUSH`).
- O `worker` consome a fila (`BLPOP`) e aplica `INSERT/UPDATE/DELETE` no PostgreSQL.

## Estrutura do repositório

```text
/
  backend/
  worker/
  frontend/
  docker-compose.yml
  README.md
  .env.example
```

## Pré-requisitos

- Docker
- Docker Compose

## Como executar

1. (Opcional) criar arquivo `.env` a partir do exemplo:
```bash
cp .env.example .env
```
2. Subir tudo:
```bash
docker compose up --build
```

## Serviços e portas

- Frontend Angular: http://localhost:4200
- Backend Flask API: http://localhost:5000
- PostgreSQL: localhost:5432
- Redis: localhost:6379

## Credenciais seed

- `username`: `admin`
- `password`: `admin123`

Senha armazenada como hash no banco.

## Teste rápido (curl)

1. Login e capture o token:
```bash
TOKEN=$(curl -s -X POST http://localhost:5000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"admin123"}' | sed -E 's/.*"access_token":"([^"]+)".*/\1/')
```

2. Criar produto (enfileira):
```bash
curl -X POST http://localhost:5000/products \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"nome":"Teclado","marca":"Logi","valor":199.90}'
```

3. Listar produtos:
```bash
curl -X GET http://localhost:5000/products \
  -H "Authorization: Bearer $TOKEN"
```

4. Aguarde alguns segundos e liste novamente (processamento assíncrono do worker):
```bash
curl -X GET http://localhost:5000/products \
  -H "Authorization: Bearer $TOKEN"
```

## Endpoints principais

- `POST /auth/login`
- `GET /products` (protegida por JWT)
- `POST /products` (protegida, enfileira `create`)
- `PUT /products/<id>` (protegida, enfileira `update`)
- `DELETE /products/<id>` (protegida, enfileira `delete`)

## Testes automatizados (backend)

Testes implementados com `pytest` em `backend/tests`:

- login inválido retorna `401`
- `/products` sem token retorna `401`
- validação mínima de payload retorna `400`
- `POST /products` retorna `202` e enfileira no formato esperado

Executar dentro do container backend:

```bash
docker compose up --build -d backend
docker compose exec -T backend sh -lc "cd /app && TESTING=1 pytest -q"
```

## Fluxo no frontend

- `/login`: autentica e salva token em `localStorage` (`access_token`).
- `/products`: tela protegida por guard.
- Interceptor adiciona `Authorization: Bearer <token>` automaticamente.
- URL da API centralizada em `frontend/src/environments/environment.ts`.
- Valor exibido em Real (`R$ 0,00`).
- Ao criar produto, a lista é atualizada automaticamente após enfileirar.
- Ao excluir produto, aparece confirmação e o item some da tabela imediatamente.

## Logs úteis

```bash
docker compose ps
docker compose logs -f backend
docker compose logs -f worker
```

## Parar o ambiente

```bash
docker compose down
```

Para remover também os dados persistidos do PostgreSQL:

```bash
docker compose down -v
```
