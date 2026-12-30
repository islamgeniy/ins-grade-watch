FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
        chromium-headless-shell ca-certificates libatomic1 \
    && apt-get clean && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 watcher
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY --chown=watcher:watcher watch.py grades.py mini_app.py monitor.py telegram_bot.py portal.py settings.py transcript.py views.py ./
# Railway mounts volumes as root. Only the state subdirectory belongs to the worker.
ENV HOME=/home/watcher
RUN ln -s /data/state /home/watcher/.ins-grade-watch
ENTRYPOINT ["sh", "-c", "install -d -m 700 -o watcher -g watcher /data/state && exec setpriv --reuid=watcher --regid=watcher --init-groups --no-new-privs python watch.py \"$@\"", "watcher"]
CMD ["run"]
