.PHONY: dev backend frontend test lint build

dev:
	@echo "Starting FastAPI backend (:8000) and Next.js frontend (:3000)..."
	@sh -c 'trap "kill 0" EXIT; (cd backend && uvicorn app.main:app --reload --port 8000) & (cd frontend && npm run dev) & wait'

backend:
	cd backend && uvicorn app.main:app --reload --port 8000

frontend:
	cd frontend && npm run dev

test:
	cd backend && pytest -v

lint:
	cd frontend && npx tsc --noEmit && npm run lint

build:
	cd frontend && npm run build
