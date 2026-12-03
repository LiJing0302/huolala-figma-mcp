"""仅供本机使用的 Figma 转 HTML 调试页。"""
import asyncio
import json
import logging
import os
import re
import shutil
import sys
import uuid
import zipfile
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlparse

from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, PlainTextResponse
from mdap_u2c.config.path_config import PathConfig
from mdap_u2c.utils import UrlUtils
from ..mcp_instance import McpInstanceManager

_mcp = McpInstanceManager.get_instance().get_mcp()
_log = logging.getLogger(__name__)
_ROOT = Path(PathConfig.get_runtime_dir()) / "debug"
_PAGE = Path(__file__).resolve().parent.parent / "debug" / "index.html"


def _local(request: Request, *, allow_null_origin: bool = False) -> bool:
    host = request.url.hostname
    origin = request.headers.get("origin")
    return (request.client is not None and request.client.host in ("127.0.0.1", "::1", "testclient")
            and host in ("localhost", "127.0.0.1", "::1", "testserver")
            and (not origin or origin == str(request.base_url).rstrip("/")
                 or (allow_null_origin and origin == "null")))


def _deny():
    return PlainTextResponse("调试页仅允许从本机访问", status_code=403)


@_mcp.custom_route('/debug', methods=['GET'])
async def debug_page(request: Request):
    if not _local(request):
        return _deny()
    return FileResponse(_PAGE, headers={"Cache-Control": "no-store"})


@_mcp.custom_route('/debug/generate', methods=['POST'])
async def debug_generate(request: Request):
    if not _local(request):
        return _deny()
    try:
        data = await request.json()
        if not isinstance(data, dict):
            raise ValueError("请求格式无效")
        url = data.get("url", "").strip()
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.hostname not in ("figma.com", "www.figma.com"):
            raise ValueError("请输入 https://www.figma.com 的设计链接")
        UrlUtils.get_figma_param_by_url_throw_error(url)
        provider = data.get("provider", "none")
        if provider not in ("none", "openai"):
            raise ValueError("不支持的模型类型")
        env = {"MDAP_VLM_PROVIDER": provider, "MDAP_EXPORT_HTTP_PORT": "0"}
        if provider == "openai":
            base_url = data.get("base_url", "").strip().rstrip("/")
            model = data.get("model", "").strip()
            api_key = data.get("api_key", "").strip()
            if urlparse(base_url).scheme not in ("http", "https") or not urlparse(base_url).hostname or not model or not api_key:
                raise ValueError("启用 AI 时请填写有效的 API 地址、模型名称和 API Key")
            env.update(MDAP_VLM_BASE_URL=base_url, MDAP_VLM_MODEL=model, MDAP_VLM_API_KEY=api_key,
                       MDAP_VLM_JSON_MODE="true" if data.get("json_mode", True) else "false")
        job = uuid.uuid4().hex
        job_dir = _ROOT / job
        job_dir.mkdir(parents=True)
        env["MDAP_EXPORT_LOCAL_DIR"] = str(job_dir / "exports")
        env["MDAP_U2C_SQLITE_CACHE"] = str(job_dir / "cache.sqlite3")
        process = await asyncio.create_subprocess_exec(
            sys.executable, "-m", "mdap_u2c.server.debug.worker", stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        try:
            stdout, stderr = await asyncio.wait_for(process.communicate(json.dumps({"url": url, "env": env}).encode()), timeout=900)
        except asyncio.TimeoutError:
            process.kill()
            await process.communicate()
            raise RuntimeError("生成超时，请检查 Figma 和模型服务连接")
        if process.returncode:
            _log.error("调试生成失败: %s", stderr.decode(errors="replace")[-4000:])
            raise RuntimeError("生成失败，请检查服务日志中的详细错误")
        result_lines = [line for line in stdout.decode(errors="replace").splitlines() if line.startswith("DEBUG_RESULT=")]
        if not result_lines:
            raise RuntimeError("生成失败：未收到导出结果")
        worker_result = json.loads(result_lines[-1].partition("=")[2])
        zip_name = worker_result["zip"]
        archive = job_dir / "exports" / Path(zip_name).name
        output = job_dir / "output"
        output.mkdir()
        with zipfile.ZipFile(archive) as z:
            for member in z.infolist():
                if not (output / member.filename).resolve().is_relative_to(output.resolve()):
                    raise ValueError("导出包中包含非法路径")
            z.extractall(output)
        comparison_hd = worker_result.get("comparison_hd") is True and (job_dir / "design-3x.png").is_file()
        if comparison_hd:
            (job_dir / "design-3x.png").replace(output / "design.png")
        else:
            diagnostic = worker_result.get("comparison_error")
            diagnostic = diagnostic if isinstance(diagnostic, dict) else {}
            # 只记录已知的结构化诊断字段，不转发子进程输出或临时图片 URL。
            stage = diagnostic.get("stage")
            reason = diagnostic.get("reason")
            allowed_stages = {"figma_export", "image_download", "image_dimensions", "image_save"}
            allowed_reasons = {"no_image_url", "size_too_small", "timeout", "error"}
            fields = {"stage": stage if stage in allowed_stages else "unknown",
                      "reason": reason if reason in allowed_reasons else "unknown"}
            error_type = diagnostic.get("error_type")
            if isinstance(error_type, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,79}", error_type):
                fields["error_type"] = error_type
            for key in ("actual", "expected"):
                value = diagnostic.get(key)
                if isinstance(value, list) and len(value) == 2 and all(type(n) is int and n >= 0 for n in value):
                    fields[key] = value
            status = diagnostic.get("status_code")
            if type(status) is int and 100 <= status <= 599:
                fields["status_code"] = status
            _log.warning("3 倍设计图导出失败，已回退原图: job=%s diagnostic=%s", job, fields)
        html = (output / "index.html").read_text(encoding="utf-8")
        comparison = _comparison_data(job)
        if not comparison["design"] or not comparison["width"] or not comparison["height"]:
            raise RuntimeError("生成的导出包缺少 Figma 设计图或画板尺寸，请检查 Figma 图片导出是否成功")
        record = {"id": job, "url": url, "created_at": datetime.now(timezone.utc).isoformat(),
                  "provider": provider, "model": model if provider == "openai" else "",
                  "ai_result": (output / "vlm_result.json").exists(),
                  "comparison_hd": comparison_hd}
        # 元数据只在完整导出后写入，不保存 API Key 或 API 地址。
        (job_dir / "history.json").write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
        return JSONResponse({**record, **comparison, "html": html, "preview": f"/debug/files/{job}/index.html"})
    except (TypeError, ValueError, AttributeError, json.JSONDecodeError) as exc:
        return JSONResponse({"error": str(exc) or "请求格式无效"}, status_code=400)
    except Exception as exc:
        _log.exception("调试页生成失败")
        if 'job_dir' in locals():
            shutil.rmtree(job_dir, ignore_errors=True)
        return JSONResponse({"error": str(exc)}, status_code=500)


def _comparison_data(job: str):
    """从导出的 DSL 读取 Figma 坐标尺寸，设计图可能以不同倍数导出。"""
    output = _ROOT / job / "output"
    width = height = None
    try:
        metadata = json.loads((output / "dsl.json").read_text(encoding="utf-8"))["metadata"]
        width, height = metadata.get("width"), metadata.get("height")
        if isinstance(width, bool) or not isinstance(width, (float, int)) or not 0 < width <= 100000:
            width = None
        if isinstance(height, bool) or not isinstance(height, (float, int)) or not 0 < height <= 100000:
            height = None
    except (OSError, ValueError, KeyError, TypeError):
        pass
    design = f"/debug/files/{job}/design.png" if (output / "design.png").is_file() else None
    return {"design": design, "width": width, "height": height}


def _history_record(job: str):
    if not re.fullmatch(r"[0-9a-f]{32}", job):
        return None
    job_dir = _ROOT / job
    try:
        record = json.loads((job_dir / "history.json").read_text(encoding="utf-8"))
        if not isinstance(record, dict) or record.get("id") != job or not (job_dir / "output" / "index.html").is_file():
            return None
        # 仅返回明确允许的字段，避免泄漏历史文件中的其他数据。
        return {key: record.get(key) for key in ("id", "url", "created_at", "provider", "model", "ai_result", "comparison_hd")}
    except (OSError, ValueError):
        return None


@_mcp.custom_route('/debug/history', methods=['GET'])
async def debug_history(request: Request):
    if not _local(request):
        return _deny()
    records = []
    if _ROOT.is_dir():
        for directory in _ROOT.iterdir():
            if directory.is_dir():
                record = _history_record(directory.name)
                if record:
                    records.append(record)
    records.sort(key=lambda item: item.get("created_at") or "", reverse=True)
    return JSONResponse({"items": records}, headers={"Cache-Control": "no-store"})


@_mcp.custom_route('/debug/history/{job}', methods=['GET', 'DELETE'])
async def debug_history_item(request: Request):
    if not _local(request):
        return _deny()
    job = request.path_params["job"]
    record = _history_record(job)
    if not record:
        return JSONResponse({"error": "历史记录不存在或生成文件已被删除"}, status_code=404)
    if request.method == "DELETE":
        shutil.rmtree(_ROOT / job)
        return JSONResponse({"ok": True})
    try:
        html = (_ROOT / job / "output" / "index.html").read_text(encoding="utf-8")
    except OSError:
        return JSONResponse({"error": "生成文件已被删除"}, status_code=404)
    return JSONResponse({**record, **_comparison_data(job), "html": html, "preview": f"/debug/files/{job}/index.html"},
                        headers={"Cache-Control": "no-store"})


@_mcp.custom_route('/debug/files/{job}/{path:path}', methods=['GET'])
async def debug_file(request: Request):
    job = request.path_params['job']
    if not re.fullmatch(r'[0-9a-f]{32}', job):
        return PlainTextResponse("Not found", status_code=404)
    root = (_ROOT / job / "output").resolve()
    path = (root / request.path_params['path']).resolve()
    # sandbox 预览拥有不透明来源，字体请求会带 Origin: null。
    # 仅允许导出包字体目录里的字体以此来源读取，其他接口仍保持原有来源限制。
    is_font = path.is_relative_to(root / "fonts") and path.suffix.lower() in {".ttf", ".otf", ".woff", ".woff2"}
    if not _local(request, allow_null_origin=is_font):
        return _deny()
    if not path.is_relative_to(root) or not path.is_file():
        return PlainTextResponse("Not found", status_code=404)
    headers = {"Content-Security-Policy": "sandbox; default-src 'none'; img-src 'self' data: https:; style-src 'unsafe-inline' 'self'; font-src 'self' data:", "X-Content-Type-Options": "nosniff"}
    if is_font:
        headers.update({"Access-Control-Allow-Origin": "null", "Vary": "Origin"})
    return FileResponse(path, headers=headers)
