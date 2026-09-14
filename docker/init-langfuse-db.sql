-- Run once against the postgres service to create the Langfuse database:
--   docker compose -f docker/docker-compose.yml exec postgres psql -U lawrag -c "CREATE DATABASE langfuse;"
CREATE DATABASE langfuse;
