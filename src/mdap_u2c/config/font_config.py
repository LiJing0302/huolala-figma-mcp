"""
配置需要导出的字体列表。

字体文件放在 assets/fonts/ 下。只有已配置且存在的字体会被打包进 ZIP；
第三方字体的分发应符合其许可要求。
"""
from pathlib import Path

from mdap_u2c.config.path_config import PathConfig


class FontConfig:
    _FONT_MAP: dict[str, str] = {
        "DOUYINSANSBOLD-GB": "DouyinSansBold.ttf",
        "PingFangSC-Ultralight": "PingFangSC-Ultralight.otf",
        "PingFangSC-Thin": "PingFangSC-Thin.otf",
        "PingFangSC-Light": "PingFangSC-Light.otf",
        "PingFangSC-Regular": "PingFangSC-Regular.otf",
        "PingFangSC-Medium": "PingFangSC-Medium.otf",
        "PingFangSC-Semibold": "PingFangSC-Semibold.otf",
        "SFProDisplay-Light": "SF-Pro-Display-Light.otf",
        "SFProDisplay-Regular": "SF-Pro-Display-Regular.otf",
        "SFProDisplay-Medium": "SF-Pro-Display-Medium.otf",
        "SFProDisplay-Semibold": "SF-Pro-Display-Semibold.otf",
        "SFProDisplay-Bold": "SF-Pro-Display-Bold.otf",
        "SFPro-Semibold": "SF-Pro.ttf",
        "FZFANGJHS--GB1-0": "FZFangJHJW.TTF",
    }
    _FONT_WEIGHTS: dict[str, int] = {
        "DOUYINSANSBOLD-GB": 700,
        "PingFangSC-Ultralight": 100,
        "PingFangSC-Thin": 200,
        "PingFangSC-Light": 300,
        "PingFangSC-Regular": 400,
        "PingFangSC-Medium": 500,
        "PingFangSC-Semibold": 600,
        "SFProDisplay-Light": 300,
        "SFProDisplay-Regular": 400,
        "SFProDisplay-Medium": 500,
        "SFProDisplay-Semibold": 600,
        "SFProDisplay-Bold": 700,
        "SFPro-Semibold": 590,
        "FZFANGJHS--GB1-0": 400,
    }
    _FONT_LICENSES: dict[str, str] = {
        "DouyinSansBold.ttf": "DouyinSans-OFL.txt",
        **{f"PingFangSC-{name}.woff2": "PingFangSC-source-LICENSE.txt"
           for name in ("Ultralight", "Thin", "Light", "Regular", "Medium", "Semibold")},
    }

    @classmethod
    def get_font_weight(cls, font_name):
        return cls._FONT_WEIGHTS.get(font_name)

    @classmethod
    def get_font_license(cls, filename):
        return cls._FONT_LICENSES.get(filename)

    @classmethod
    def get_font_file(cls, font_name):
        # 需要兼容 SFProDisplay 倾斜字体
        if font_name.startswith("SFProDisplay-"):
            font_name = font_name.replace("Italic", "")

        filename = cls._FONT_MAP.get(font_name)
        if not filename:
            return None

        font_path = Path(PathConfig.get_assets_dir()) / "fonts" / filename
        return filename if font_path.is_file() else None
