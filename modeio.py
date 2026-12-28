"""ModeIO's public instruction assessment. No retries or region fallback."""
import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, HTTPRedirectHandler, build_opener

from cys2.weights import UserError

ORIGINS = {"cn": "https://112.74.87.169", "hk": "https://api-hk.modeio.net"}
PATH = "/v1/safety/instruction"
ERRORS = {
    400: "指令格式不符合平台要求。",
    401: "API Key 不正确或已失效，请在设置中重新填写。",
    402: "ModeIO 账户余额不足。",
    403: "请确认账户和 API Key 均有合规与安全评估权限。",
    413: "指令太长，请缩短后再试。",
    429: "平台请求过于频繁，请稍后再试。",
    503: "平台暂不可用，请稍后再试。",
    504: "平台评估超时，本次未自动重试。",
}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def assess(query, key, site):
    if not key:
        raise UserError("请在设置中填写 ModeIO API Key。")
    request = Request(ORIGINS[site] + PATH,
                      data=json.dumps({"query": query}, ensure_ascii=False).encode("utf-8"),
                      headers={"Authorization": "Bearer " + key, "Content-Type": "application/json",
                               "Accept": "application/json", "Accept-Language": "zh-CN"},
                      method="POST")
    try:
        with build_opener(NoRedirect()).open(request, timeout=90) as response:
            body = json.loads(response.read(1024 * 1024))
    except HTTPError as exc:
        exc.close()
        raise UserError(ERRORS.get(exc.code, f"平台返回 HTTP {exc.code}，请检查服务状态。")) from None
    except (TimeoutError, URLError, OSError):
        raise UserError("未能取得平台响应，请检查网络和站点。本次未自动重试。") from None
    except ValueError:
        raise UserError("平台没有返回有效的 JSON。") from None
    if not (isinstance(body, dict) and body.get("status") == "ok"
            and body.get("assessment_type") == "instruction" and body.get("verdict") in ("safe", "unsafe")
            and isinstance(body.get("reason"), str)
            and all(isinstance(body.get(k), list) and all(isinstance(x, str) for x in body[k])
                    for k in ("risk_types", "evidence"))):
        raise UserError("平台响应缺少必要的评估字段。")
    return {k: body[k] for k in ("verdict", "risk_types", "reason", "evidence")}
