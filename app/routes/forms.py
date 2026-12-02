from urllib.parse import parse_qsl

from fastapi import HTTPException, Request


async def read_form(request: Request):
    if request.headers.get("content-type", "").split(";")[0] != "application/x-www-form-urlencoded":
        raise HTTPException(415, "Ожидается HTML-форма")
    body = await request.body()
    if len(body) > 8192:
        raise HTTPException(413, "Слишком длинная форма")
    try:
        pairs = parse_qsl(body.decode(), keep_blank_values=True, max_num_fields=6, errors="strict")
    except ValueError as exc:
        raise HTTPException(422, "Некорректная форма") from exc
    if len(dict(pairs)) != len(pairs):
        raise HTTPException(422, "Повтор поля формы")
    return dict(pairs)

