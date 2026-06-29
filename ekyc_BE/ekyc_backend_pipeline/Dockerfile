FROM python:3.11-slim

# Install locale tools and native libs needed by OpenCV/ML dependencies.
# libegl1 is required by MediaPipe Tasks API C shared library.
RUN apt-get update && apt-get install -y locales libglib2.0-0 libgl1 libsm6 libxext6 libxrender1 libxcb1 libegl1 \
    && echo "en_US.UTF-8 UTF-8" > /etc/locale.gen \
    && locale-gen en_US.UTF-8 \
    && rm -rf /var/lib/apt/lists/*

# Set environment variables for UTF-8
ENV LANG=en_US.UTF-8 \
    LC_ALL=en_US.UTF-8 \
    PYTHONIOENCODING=utf-8

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["uvicorn", "main2:app", "--host", "0.0.0.0", "--port", "9010"]