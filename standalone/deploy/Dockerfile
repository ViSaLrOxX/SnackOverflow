FROM python:3.12-slim
WORKDIR /app
COPY whisperchain ./whisperchain
RUN pip install --no-cache-dir "psycopg[binary]"
ENV WHISPER_DATA=/data
ENV WHISPER_ALLOWED_HOSTS=""
VOLUME /data
EXPOSE 8470
CMD ["python3", "-m", "whisperchain", "serve", "--host", "0.0.0.0", "--port", "8470"]
