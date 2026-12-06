FROM python:3.12-slim
WORKDIR /source
COPY panel/ panel/
COPY static/style.css static/theme.js static/
USER 65534:65534
CMD ["python", "-B", "-m", "panel", "--preview"]
