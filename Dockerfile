FROM python:3.14-slim


WORKDIR /app

# install dependencies first so code changes don't redo this layer
RUN pip install uv
COPY pyproject.toml ./
RUN uv pip install --system --no-cache -r pyproject.toml

COPY stripe_source.py run.py ./

# add env var, TESTING ONLY!!

# secrets come in as env vars at runtime, never baked into the image
CMD ["python", "run.py", "--test"]
