.PHONY: env up down logs trigger psql status

env:
	@printf "AIRFLOW_UID=%s\nAIRFLOW_WWW_USER_USERNAME=admin\nAIRFLOW_WWW_USER_PASSWORD=admin\nWAREHOUSE_PORT=5433\nAIRFLOW_PORT=8080\n" "50000" > .env
	@mkdir -p logs plugins
	@echo "Wrote .env with AIRFLOW_UID=50000"

up: env
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f airflow-scheduler airflow-webserver

status:
	docker compose ps

trigger:
	docker compose exec airflow-scheduler airflow dags trigger cbu_currency_pipeline

psql:
	docker compose exec postgres psql -U warehouse -d warehouse
