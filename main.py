import os
import time
import base64
import asyncio
import logging
from typing import Optional
import httpx
from fastapi import FastAPI, Request, HTTPException, Header, Depends

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("bfl-eu-proxy")

app = FastAPI(title="BFL EU Proxy for Open WebUI")

BFL_API_KEY = os.getenv("BFL_API_KEY")
PROXY_API_KEY = os.getenv("PROXY_API_KEY")
BFL_BASE_URL = os.getenv("BFL_EU_BASE_URL", "https://api.eu.bfl.ai/v1").rstrip("/")

AVAILABLE_MODELS = [
    "flux-3.1-image",
    "flux-3-image",
    "flux-3-image-klein",
    "flux-2-pro",
    "flux-2-max",
    "flux-kontext-pro",
    "flux-kontext-max",
]


def verify_auth(authorization: Optional[str] = Header(None)):
    if not PROXY_API_KEY:
        return
    if not authorization or authorization != f"Bearer {PROXY_API_KEY}":
        raise HTTPException(status_code=401, detail="Invalid API Key")


@app.get("/v1/models", dependencies=[Depends(verify_auth)])
async def list_models():
    return {
        "object": "list",
        "data": [
            {
                "id": m,
                "object": "model",
                "created": 1735689600,
                "owned_by": "black-forest-labs-eu",
            }
            for m in AVAILABLE_MODELS
        ],
    }


def strip_data_url_prefix(b64_data: str) -> str:
    if "," in b64_data and b64_data.startswith("data:"):
        return b64_data.split(",", 1)[1]
    return b64_data


def size_to_aspect_ratio(size: Optional[str]) -> Optional[str]:
    mapping = {
        "1024x1024": "1:1",
        "1792x1024": "16:9",
        "1024x1792": "9:16",
        "1344x768": "16:9",
        "768x1344": "9:16",
        "1216x832": "3:2",
        "832x1216": "2:3",
    }
    return mapping.get(size) if size else None


async def poll_bfl_result(client: httpx.AsyncClient, polling_url: str, response_format: str):
    headers = {"x-key": BFL_API_KEY}
    # Timeout set to 300 seconds (5 minutes) as complex edits can take > 120s
    for _ in range(300):
        await asyncio.sleep(1.0)
        res = await client.get(polling_url, headers=headers)
        if res.status_code != 200:
            logger.warning(f"Polling HTTP {res.status_code}: {res.text}")
            continue
        data = res.json()
        status = str(data.get("status", "")).lower()

        if status == "ready":
            sample_url = data.get("result", {}).get("sample")
            logger.info(f"Image generated successfully (duration: {data.get('duration')}s)")
            if response_format == "url":
                return {"created": int(time.time()), "data": [{"url": sample_url}]}
            img_res = await client.get(sample_url)
            b64_str = base64.b64encode(img_res.content).decode("utf-8")
            return {"created": int(time.time()), "data": [{"b64_json": b64_str}]}

        elif status in ("error", "failed", "request moderated", "content moderated"):
            logger.error(f"BFL error status: {data}")
            raise HTTPException(status_code=502, detail=f"BFL Error: {data}")

    raise HTTPException(status_code=504, detail="BFL Polling Timeout after 300 seconds")


@app.post("/v1/images/edits", dependencies=[Depends(verify_auth)])
async def create_image_edit(request: Request):
    content_type = request.headers.get("content-type", "")
    b64_images = []

    if "application/json" in content_type:
        body = await request.json()
        prompt = body.get("prompt")
        model = body.get("model") or "flux-3-image"
        response_format = body.get("response_format") or "b64_json"
        size = body.get("size")
        raw_img = body.get("image")
        if isinstance(raw_img, list):
            b64_images = [strip_data_url_prefix(i) for i in raw_img if isinstance(i, str)]
        elif isinstance(raw_img, str):
            b64_images = [strip_data_url_prefix(raw_img)]
    else:
        form = await request.form()
        prompt = form.get("prompt")
        model = form.get("model") or "flux-3-image"
        response_format = form.get("response_format") or "b64_json"
        size = form.get("size")
        for key, value in form.multi_items():
            if key in ("image", "image[]"):
                if hasattr(value, "read"):
                    raw_bytes = await value.read()
                    b64_images.append(base64.b64encode(raw_bytes).decode("utf-8"))
                elif isinstance(value, str):
                    b64_images.append(strip_data_url_prefix(value))

    model_str = str(model)
    logger.info(f"Edit-Request | Model: {model_str} | Images: {len(b64_images)} | Content-Type: {content_type}")

    if not prompt:
        raise HTTPException(status_code=400, detail="Missing prompt")
    if not b64_images:
        raise HTTPException(status_code=400, detail="No image found in request")

    payload = {"prompt": str(prompt)}
    aspect_ratio = size_to_aspect_ratio(str(size) if size else None)
    if aspect_ratio:
        payload["aspect_ratio"] = aspect_ratio

    # FLUX 3 & 3.1 expect 'images' (list), while FLUX 2 & Kontext expect 'input_image', 'input_image_2', ...
    if "flux-3" in model_str:
        payload["images"] = b64_images
    else:
        for idx, b64_img in enumerate(b64_images):
            bfl_key = "input_image" if idx == 0 else f"input_image_{idx + 1}"
            payload[bfl_key] = b64_img

    async with httpx.AsyncClient(timeout=120.0) as client:
        target_url = f"{BFL_BASE_URL}/{model_str}"
        init_res = await client.post(
            target_url,
            headers={"x-key": BFL_API_KEY, "Content-Type": "application/json"},
            json=payload,
        )
        if init_res.status_code != 200:
            logger.error(f"BFL Error ({init_res.status_code}) on {target_url}: {init_res.text}")
            raise HTTPException(status_code=init_res.status_code, detail=init_res.text)

        polling_url = init_res.json().get("polling_url")
        if not polling_url:
            raise HTTPException(status_code=502, detail="No polling_url received from BFL")

        return await poll_bfl_result(client, polling_url, str(response_format))


@app.post("/v1/images/generations", dependencies=[Depends(verify_auth)])
async def create_image_generation(request: Request):
    body = await request.json()
    prompt = body.get("prompt")
    model = body.get("model") or "flux-3-image"
    response_format = body.get("response_format") or "b64_json"
    size = body.get("size")

    model_str = str(model)
    logger.info(f"Generate-Request | Model: {model_str}")

    payload = {"prompt": str(prompt)}
    aspect_ratio = size_to_aspect_ratio(str(size) if size else None)
    if aspect_ratio:
        payload["aspect_ratio"] = aspect_ratio

    async with httpx.AsyncClient(timeout=120.0) as client:
        target_url = f"{BFL_BASE_URL}/{model_str}"
        init_res = await client.post(
            target_url,
            headers={"x-key": BFL_API_KEY, "Content-Type": "application/json"},
            json=payload,
        )
        if init_res.status_code != 200:
            logger.error(f"BFL Error ({init_res.status_code}) on {target_url}: {init_res.text}")
            raise HTTPException(status_code=init_res.status_code, detail=init_res.text)

        polling_url = init_res.json().get("polling_url")
        if not polling_url:
            raise HTTPException(status_code=502, detail="No polling_url received from BFL")

        return await poll_bfl_result(client, polling_url, str(response_format))
