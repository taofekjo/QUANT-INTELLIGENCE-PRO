# Deployment
This repository is configured as a single Docker web service:
- Node builds the React frontend.
- Python/FastAPI serves API routes and the compiled frontend from one origin.
- Render Blueprint file: `render.yaml`.
- Health endpoint: `/api/health`.

Deploy only after pushing this independent project to a new GitHub repository, then connect that repository to Render and create the Blueprint. Do not point this Blueprint at an unrelated existing project repository.

The container build requires network access to npm and PyPI. This environment could not resolve external package/provider hosts, so the Docker build and live provider checks were not executed here.
