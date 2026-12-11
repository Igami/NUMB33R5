FROM mcr.microsoft.com/devcontainers/python:3.13

# rsvg-convert (Banderolen SVG -> PDF), Schriften wie in der alten ODS-Vorlage,
# Pango für WeasyPrint (Brauprotokoll HTML -> PDF)
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      librsvg2-bin fonts-liberation fonts-dejavu fonts-symbola \
      libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 \
 && rm -rf /var/lib/apt/lists/*
