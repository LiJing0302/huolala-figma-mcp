"""在独立进程中执行一次转换，隔离模型配置和导出目录。"""
import asyncio
import json
import logging
import os
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse


def export_comparison_image(metadata, destination: Path, diagnostic: dict | None = None) -> bool:
    """另存 3 倍设计图，不改变布局分析所用的 1 倍图片。"""
    from mdap_u2c.figma.client_figma import FigmaClient
    from mdap_u2c.utils.download_file import get_image_by_url

    diagnostic = diagnostic if diagnostic is not None else {}
    stage = "figma_export"
    try:
        images = FigmaClient.get_instance().export_images(
            file_key=metadata.file_key, node_ids=[metadata.node_id], scale=3, raise_errors=True
        )
        image_url = images.get(metadata.node_id)
        if not image_url:
            diagnostic["reason"] = "no_image_url"
            raise ValueError("Figma 未返回高清图地址")
        stage = "image_download"
        image = get_image_by_url(image_url)
        image.load()
        stage = "image_dimensions"
        if (image.width < round(metadata.width * 3) - 1
                or image.height < round(metadata.height * 3) - 1):
            diagnostic.update(reason="size_too_small", actual=[image.width, image.height],
                              expected=[round(metadata.width * 3), round(metadata.height * 3)])
            raise ValueError(f"高清图尺寸不足: {image.width}x{image.height}")
        stage = "image_save"
        image.save(destination, format="PNG")
        return True
    except Exception as exc:
        diagnostic.update(stage=stage, error_type=type(exc).__name__)
        if "reason" not in diagnostic:
            diagnostic["reason"] = "timeout" if "timed out" in str(exc).lower() or "timeout" in type(exc).__name__.lower() else "error"
        status = getattr(exc, "status_code", None) or getattr(getattr(exc, "response", None), "status_code", None)
        if isinstance(status, int):
            diagnostic["status_code"] = status
        logging.getLogger(__name__).warning("3 倍设计图导出失败，使用原图: %s", diagnostic)
        destination.unlink(missing_ok=True)
        return False


def main():
    config = json.load(sys.stdin)
    os.environ.update(config["env"])
    from mdap_u2c.services.ui2code_service import UI2CodeService

    url, metadata = asyncio.run(UI2CodeService(url=config["url"], target_platform="h5", preserve_homebar=True, preserve_statusbar=True).run())
    comparison_path = Path(config["env"]["MDAP_EXPORT_LOCAL_DIR"]).parent / "design-3x.png"
    diagnostic = {}
    comparison_hd = export_comparison_image(metadata, comparison_path, diagnostic)
    name = Path(unquote(urlparse(url).path)).name
    print("DEBUG_RESULT=" + json.dumps({"zip": name, "comparison_hd": comparison_hd, "comparison_error": diagnostic}))


if __name__ == "__main__":
    main()
