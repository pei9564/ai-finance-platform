from fastapi.responses import JSONResponse


def no_cache_json(payload) -> JSONResponse:
    return JSONResponse(content=payload, headers={"Cache-Control": "no-cache"})
