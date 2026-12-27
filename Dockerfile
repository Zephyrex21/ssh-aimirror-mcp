FROM python:3.12-slim
WORKDIR /app
COPY cloud_vm.py rollback.py mirror.py web.py index.html app.js ./
USER 65534:65534
ENV DEMO_CONTAINER=1 MIRROR_HOME=/tmp/mirror
CMD ["python","mirror.py","dashboard"]
