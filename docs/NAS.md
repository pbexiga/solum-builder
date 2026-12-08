# Running on a NAS or home server

Any machine that runs Docker (or Podman) runs Solum Builder: each release is published as an image for x86-64 and ARM64 in one, `ghcr.io/pbexiga/solum-builder`, and Docker picks the one the NAS needs (D-473).

## A. Pull the published image
The NAS needs only `compose.yaml`, not the repository: the image has everything else in it.

SSH in to the NAS (use `sudo` unless your user is in the `docker` group) and make a folder for it, e.g. `/path/to/solum/`, with `compose.yaml` in it:
```sh
mkdir -p /path/to/solum && cd /path/to/solum
curl -fLO https://raw.githubusercontent.com/pbexiga/solum-builder/main/compose.yaml
mkdir data cache
sudo docker compose pull
sudo docker compose run --rm solum-builder solum bench
```
No `curl` on the NAS: download `compose.yaml` on your computer and copy it over an SMB share or `scp`. The bench prints timings as JSON in about 10–30 s, a quick check that the simulator runs there.

To update later: `sudo docker compose pull`, then `sudo docker compose up -d`.

## B. Build on the NAS
For a machine that can't reach GitHub's registry, or to build from the source you have. Copy the whole repo to the NAS (or `git clone` it there), then:
```sh
cd /path/to/solum
sudo docker compose build    # or `docker compose up -d --build` to build and serve in one
sudo docker compose run --rm solum-builder solum bench
```
Needs internet access on the NAS (Debian packages and PyPI); the build takes a few minutes. To update: `git pull`, then the same again.

## Serving the app
```sh
cp .env.example .env    # optional: edit DATA_DIR (a share you back up) and CACHE_DIR (local disk)
sudo docker compose up -d
```
(For A, download `.env.example` beside `compose.yaml` the same way first.) Open `http://<nas-ip>:8000`. `http://<nas-ip>:8000/api/health` should show `"engine": "native"`.

## Memory
Solum Builder is designed to stay within 8 GB (D-031). In use it takes well under 100 MB.
