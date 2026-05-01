# Нагрузочное тестирование

Дата прогонов: `2026-05-01`

## Основной прогон

- Инструмент: `locust 2.37.3`
- Команда:

```bash
.venv/bin/locust -f locustfile.py --host http://127.0.0.1:8000 --headless -u 20 -r 5 -t 30s --csv=load_tests/results/locust_compose --only-summary
```

- Целевая среда:
  - `docker-compose`
  - `FastAPI + PostgreSQL + Redis + Celery worker`
  - Python `3.13.11`
- Профиль нагрузки:
  - `20` одновременных пользователей
  - разгон `5` пользователей в секунду
  - длительность `30` секунд
  - микс запросов:
    - `POST /api/v1/devices/{id}/metrics`
    - `GET /api/v1/devices/{id}/analysis`
    - `GET /api/v1/users/{id}/analysis`

### Результаты основного прогона

| Endpoint | Requests | Failures | Avg, ms | Median, ms | Max, ms | RPS |
|---|---:|---:|---:|---:|---:|---:|
| `POST /api/v1/users` | 20 | 0 | 26.94 | 25 | 40.49 | 0.69 |
| `POST /api/v1/devices` | 20 | 0 | 15.78 | 17 | 21.18 | 0.69 |
| `POST /api/v1/devices/[id]/metrics` | 1197 | 0 | 8.56 | 8 | 30.21 | 41.20 |
| `GET /api/v1/devices/[id]/analysis` | 402 | 0 | 6.52 | 6 | 22.02 | 13.84 |
| `GET /api/v1/users/[id]/analysis` | 193 | 0 | 7.46 | 7 | 19.44 | 6.64 |
| `Aggregated` | 1832 | 0 | 8.28 | 7 | 40.49 | 63.05 |

### Перцентили основного прогона

- `p95` aggregated: `15 ms`
- `p99` aggregated: `24 ms`
- `p99.9` aggregated: `36 ms`

## Артефакты

- Основной compose-based прогон:
  - [results/locust_compose_stats.csv](results/locust_compose_stats.csv)
  - [results/locust_compose_stats_history.csv](results/locust_compose_stats_history.csv)
  - [results/locust_compose_failures.csv](results/locust_compose_failures.csv)
  - [results/locust_compose_exceptions.csv](results/locust_compose_exceptions.csv)
