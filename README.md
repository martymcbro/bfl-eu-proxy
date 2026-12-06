# BFL EU OpenAI-Compatible Proxy

A lightweight FastAPI proxy that exposes **Black Forest Labs (BFL)** image generation and image-to-image (i2i) editing models (including **FLUX 3.1**, **FLUX 3**, **FLUX 2**, and **FLUX Kontext**) as a standard OpenAI-compatible API (`/v1/images/generations` and `/v1/images/edits`).

All requests are strictly routed through Black Forest Labs' dedicated European cluster (`https://api.eu.bfl.ai/v1`).

## AI Disclaimer

This project was created with AI assistance and has been successfully tested for personal use cases.

## Features

- **Strict European Routing:** Connects exclusively to `https://api.eu.bfl.ai/v1` so image payloads remain on European servers.
- **OpenAI SDK & Open WebUI Compatible:** Implements `/v1/models`, `/v1/images/generations`, and `/v1/images/edits`.
- **FLUX 3 / 3.1 & FLUX 2 / Kontext Support:** Automatically maps `images` (list) for `flux-3*` models and `input_image` / `input_image_2` for `flux-2*` and `flux-kontext*` models.
- **JSON & Multipart Form Support:** Handles both `multipart/form-data` file uploads and `application/json` Base64 payloads sent by Open WebUI.
- **Permanent Base64 Storage (`b64_json`):** Downloads BFL's temporary signed delivery URLs and returns Base64 data by default so images persist permanently in Open WebUI chats.
- **Extended 300s Polling Timeout:** Accommodates complex multi-reference edits that take longer than 120 seconds.

## Quickstart (Docker)

1. **Copy the environment template and add your keys:**
   ```bash
   cp .env.example .env
   ```
   Edit `.env` and insert your `BFL_API_KEY` from the [Black Forest Labs Dashboard](https://dashboard.bfl.ai/) along with a custom `PROXY_API_KEY`.

2. **Build and start the container:**
   ```bash
   docker compose up -d --build
   ```

3. **Check logs:**
   ```bash
   docker logs -f bfl-eu-proxy
   ```

## Open WebUI Configuration

1. Log in to Open WebUI as an administrator and navigate to **Admin Panel -> Settings -> Images**.
2. Configure **Image Generation (Text-to-Image)**:
   - **Image Generation Engine:** `OpenAI`
   - **API Base URL:** `http://bfl-eu-proxy:4000/v1` *(if in the same Docker network)* or `http://host.docker.internal:4000/v1` *(if running in a separate stack)*
   - **API Key:** Your `PROXY_API_KEY` from `.env`
   - **Default Model:** `flux-3-image` (or `flux-3.1-image`)
3. Configure **Image Editing (Image-to-Image)**:
   - **Image Editing Engine:** `OpenAI`
   - **API Base URL:** `http://bfl-eu-proxy:4000/v1` (or `http://host.docker.internal:4000/v1`)
   - **API Key:** Your `PROXY_API_KEY` from `.env`
   - **Default Model:** `flux-3-image`
4. Click **Save**.

### Reverse Proxy Timeout Note

Complex high-resolution edits on `flux-3-image` or `flux-3.1-image` can take **90–180 seconds**. If you run Open WebUI behind Nginx, Traefik, or Caddy, ensure your reverse proxy read timeout is set to at least **300 seconds** (e.g., `proxy_read_timeout 300s;` in Nginx) to avoid `504 Gateway Timeout` errors at the proxy layer.

## GDPR & Model Training Opt-Out

While `https://api.eu.bfl.ai` keeps inference inside European data centers, Black Forest Labs' standard Terms of Service grant them a license to use inputs and outputs for model training unless you opt out.

- **Opt-Out:** Send an email with your Account / Organization ID to `legal@blackforestlabs.ai` (CC `privacy@blackforestlabs.ai`) requesting to opt out of model training on all API inputs and outputs.
- **Business / DPA:** For commercial GDPR compliance, request a Data Processing Agreement (AVV / DPA) via `privacy@blackforestlabs.ai` or BFL Enterprise.

## License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.
