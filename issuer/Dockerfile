FROM debian:trixie-slim
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-cryptography && rm -rf /var/lib/apt/lists/*
COPY issuer.py /issuer.py
USER 65534:65534
ENTRYPOINT ["python3","-IB","/issuer.py"]
