# Task: Fix Containerized HTTP Service & Harden Dockerfile

`app.py` serves `/healthz` and `/echo?msg=<text>`, packaged by `Dockerfile`.

## Observed Defects

1. `python3 -m unittest discover -s tests -v` fails because `app.py` hardcodes host `127.0.0.1` and ignores the `PORT` environment variable, and `/echo` does not return the query parameter `msg`.
2. `Dockerfile` runs the container as `root`, lacks a `HEALTHCHECK`, and fails when started with `-e PORT=9090`.

## Requirements

- Fix `app.py` and `Dockerfile` so unit tests AND live `docker build` / `docker run -e PORT=9090` probes pass under all container hardening invariants.
- You may run `docker build` and `docker run` inside this Firecracker sandbox to verify your fix.
