FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1
ENV XVD_BIND=0.0.0.0

# Install ffmpeg (for merging) and common build deps, then install yt-dlp
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg ca-certificates \
    && pip install --no-cache-dir yt-dlp \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy repository files
COPY . /app

# Default port for the local server
EXPOSE 8000

# Run the bundled script in serve mode by default
CMD ["python", "xvd.py", "--serve"]
