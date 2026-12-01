# Python Base Image (matches CI test image)
FROM amanskywalker/python-pipenv:3.14

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=prod

# Set working directory
WORKDIR /app

# Install dependencies first (cache efficient)
COPY Pipfile Pipfile.lock /app/
RUN pipenv install --system --deploy --ignore-pipfile

# Copy the application code
COPY . /app/

# Expose app port
EXPOSE 8000

# Start Uvicorn (no migrations here — run via alembic)
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
