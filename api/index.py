import hmac
import os
import time
from typing import Any, Dict, Optional
from urllib.parse import urlparse

import requests
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ValidationError

ALLOWED_HOSTS = {
    "public.kiotapi.com",
    "publicfnb.kiotapi.com",
    "id.kiotviet.vn",
    "api.fnb.kiotviet.vn",
    "api-integration-booking.kiotviet.vn",
    "api-integration-hotel.kiotviet.vn",
}
ALLOWED_TOKEN_URLS = {
    "https://id.kiotviet.vn/connect/token",
    "https://api.fnb.kiotviet.vn/identity/connect/token",
}
ALLOWED_METHODS = {"GET", "POST", "PUT", "DELETE", "PATCH"}
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUBLIC_DIR = os.path.join(BASE_DIR, "public")

app = FastAPI(title="KiotViet Retail API Postman Proxy", version="1.0.0")


class TokenRequest(BaseModel):
    client_id: str = Field(..., min_length=1)
    client_secret: str = Field(..., min_length=1)
    scopes: str = "PublicApi.Access"
    token_url: str = "https://id.kiotviet.vn/connect/token"


class ProxyRequest(BaseModel):
    method: str = Field(..., min_length=1)
    url: str = Field(..., min_length=1)
    headers: Dict[str, str] = Field(default_factory=dict)
    body: Optional[Any] = None
    body_mode: str = "raw"  # "raw" | "urlencoded" | "none"


class PasswordVerifyRequest(BaseModel):
    password: str = ""


def _get_app_password() -> str:
    return os.getenv("APP_PASSWORD", "").strip()


def _verify_access(x_app_password: Optional[str]) -> None:
    expected = _get_app_password()
    if not expected:
        return
    provided = (x_app_password or "").strip()
    if not hmac.compare_digest(provided, expected):
        raise HTTPException(
            status_code=401,
            detail="Sai hoặc thiếu mật khẩu truy cập nội bộ (APP_PASSWORD).",
        )


def _validate_target_url(raw_url: str) -> str:
    url = raw_url.strip()
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.netloc.lower() not in ALLOWED_HOSTS:
        raise HTTPException(
            status_code=400,
            detail="URL không hợp lệ. Chỉ cho phép gọi tới các domain KiotViet Public API (Retail, FnB, Salon, Hotel).",
        )
    return url


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "passwordRequired": bool(_get_app_password()),
    }


@app.post("/api/verify-password")
def verify_password(payload: PasswordVerifyRequest):
    expected = _get_app_password()
    if not expected:
        return {"ok": True, "passwordRequired": False}
    if not hmac.compare_digest(payload.password.strip(), expected):
        raise HTTPException(status_code=401, detail="Mật khẩu không đúng.")
    return {"ok": True, "passwordRequired": True}


@app.post("/api/token")
def get_token(
    payload: TokenRequest,
    x_app_password: Optional[str] = Header(default=None),
):
    _verify_access(x_app_password)
    token_url = payload.token_url.strip()
    if token_url not in ALLOWED_TOKEN_URLS:
        raise HTTPException(status_code=400, detail="Token URL không hợp lệ.")
    start = time.perf_counter()
    try:
        resp = requests.post(
            token_url,
            data={
                "scopes": payload.scopes,
                "grant_type": "client_credentials",
                "client_id": payload.client_id.strip(),
                "client_secret": payload.client_secret.strip(),
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=25,
        )
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail=f"Không kết nối được tới KiotViet Auth: {exc}")

    elapsed_ms = round((time.perf_counter() - start) * 1000)
    try:
        parsed = resp.json()
    except ValueError:
        parsed = resp.text

    return {
        "statusCode": resp.status_code,
        "elapsedMs": elapsed_ms,
        "body": parsed,
    }


@app.post("/api/proxy")
def proxy_request(
    payload: ProxyRequest,
    x_app_password: Optional[str] = Header(default=None),
):
    _verify_access(x_app_password)
    method = payload.method.strip().upper()
    if method not in ALLOWED_METHODS:
        raise HTTPException(status_code=400, detail=f"Method không hỗ trợ: {method}")

    target_url = _validate_target_url(payload.url)

    # Filter out hop-by-hop headers
    blocked_headers = {"host", "content-length", "connection", "accept-encoding"}
    clean_headers = {
        str(k): str(v)
        for k, v in payload.headers.items()
        if str(k).lower() not in blocked_headers and str(v) != ""
    }

    req_kwargs: Dict[str, Any] = {
        "method": method,
        "url": target_url,
        "headers": clean_headers,
        "timeout": 30,
    }

    if method != "GET" and payload.body_mode != "none" and payload.body is not None:
        if payload.body_mode == "urlencoded":
            req_kwargs["data"] = payload.body
        elif isinstance(payload.body, (dict, list)):
            req_kwargs["json"] = payload.body
        else:
            raw_text = str(payload.body).strip()
            if raw_text:
                req_kwargs["data"] = raw_text.encode("utf-8")
                if not any(k.lower() == "content-type" for k in clean_headers):
                    clean_headers["Content-Type"] = "application/json"

    start = time.perf_counter()
    try:
        resp = requests.request(**req_kwargs)
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail=f"Lỗi kết nối tới KiotViet API: {exc}")

    elapsed_ms = round((time.perf_counter() - start) * 1000)

    is_json = False
    try:
        body_out: Any = resp.json()
        is_json = True
    except ValueError:
        body_out = resp.text

    resp_headers = {
        k: v
        for k, v in resp.headers.items()
        if k.lower() in {"content-type", "date", "x-ratelimit-limit", "x-ratelimit-remaining"}
    }

    return {
        "statusCode": resp.status_code,
        "elapsedMs": elapsed_ms,
        "isJson": is_json,
        "headers": resp_headers,
        "body": body_out,
        "sizeBytes": len(resp.content or b""),
    }


@app.get("/api/index")
@app.get("/api/index.py")
def dispatch_get(fn: str = Query(default="health")):
    if fn == "health":
        return health()
    raise HTTPException(status_code=404, detail=f"Unknown fn: {fn}")


@app.post("/api/index")
@app.post("/api/index.py")
async def dispatch_post(
    request: Request,
    fn: str = Query(default=""),
    x_app_password: Optional[str] = Header(default=None),
):
    try:
        raw = await request.json()
    except Exception:
        raw = {}

    try:
        if fn == "verify-password":
            return verify_password(PasswordVerifyRequest(**raw))
        if fn == "token":
            return get_token(TokenRequest(**raw), x_app_password=x_app_password)
        if fn == "proxy":
            return proxy_request(ProxyRequest(**raw), x_app_password=x_app_password)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors())

    raise HTTPException(status_code=404, detail=f"Unknown fn: {fn}")


@app.post("/")
async def dispatch_post_root(
    request: Request,
    fn: str = Query(default=""),
    x_app_password: Optional[str] = Header(default=None),
):
    return await dispatch_post(request=request, fn=fn, x_app_password=x_app_password)


@app.get("/")
def serve_index(fn: Optional[str] = Query(default=None)):
    if fn:
        return dispatch_get(fn)
    index_path = os.path.join(PUBLIC_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"message": "KiotViet Retail API Postman Proxy is running."}


@app.get("/collection.json")
def serve_collection():
    col_path = os.path.join(PUBLIC_DIR, "collection.json")
    if os.path.exists(col_path):
        return FileResponse(col_path, media_type="application/json")
    raise HTTPException(status_code=404, detail="collection.json not found")


@app.get("/collection_fnb.json")
def serve_collection_fnb():
    col_path = os.path.join(PUBLIC_DIR, "collection_fnb.json")
    if os.path.exists(col_path):
        return FileResponse(col_path, media_type="application/json")
    raise HTTPException(status_code=404, detail="collection_fnb.json not found")


@app.get("/collection_salon.json")
def serve_collection_salon():
    col_path = os.path.join(PUBLIC_DIR, "collection_salon.json")
    if os.path.exists(col_path):
        return FileResponse(col_path, media_type="application/json")
    raise HTTPException(status_code=404, detail="collection_salon.json not found")


@app.get("/collection_hotel.json")
def serve_collection_hotel():
    col_path = os.path.join(PUBLIC_DIR, "collection_hotel.json")
    if os.path.exists(col_path):
        return FileResponse(col_path, media_type="application/json")
    raise HTTPException(status_code=404, detail="collection_hotel.json not found")
