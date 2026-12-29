FROM mcr.microsoft.com/devcontainers/python:1-3.12-bookworm

RUN apt-get update \
    && apt-get install --yes --no-install-recommends \
      build-essential cmake pkg-config \
      ffmpeg \
      libcairo2-dev libpango1.0-dev \
      texlive-latex-extra texlive-fonts-recommended texlive-science \
      dvisvgm \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspaces/math-explainer
COPY pyproject.toml README.md ./
COPY src ./src
RUN python -m pip install --no-cache-dir -e ".[dev]"

CMD ["bash"]
