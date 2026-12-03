import tempfile
import unittest
from pathlib import Path

from mdap_u2c.config.font_config import FontConfig
from mdap_u2c.enums.dsl_enum import ComponentType
from mdap_u2c.models.dsl_model import (DSL, FigmaInfo, Metadata, Style, TextComponent, TextComponentProps,
                                       ContainerComponent, ContainerComponentProps)
from mdap_u2c.services.dsl_to_web_code_service import DslToWebCodeService
from mdap_u2c.services.export_service import ExportService


class ExportFontsTest(unittest.TestCase):
    def test_export_retains_text_sizing_mode_after_figma_cleanup(self):
        text = TextComponent(id="t", style=Style(white_space="nowrap"),
                             props=TextComponentProps(text="one  two   "),
                             figma=FigmaInfo(node_id="1:1", text_auto_resize="WIDTH_AND_HEIGHT"))
        metadata = Metadata(url="", node_id="1:1", width=100, height=100, name="test",
                            image_url="", file_key="file", image_scale=1, extra_dict={})
        dsl = DSL(metadata=metadata, components=[text])
        ExportService(image_scale=[1])._traversal_component(dsl)
        self.assertIsNone(text.figma)
        self.assertEqual(text.text_auto_resize, "WIDTH_AND_HEIGHT")
        html = DslToWebCodeService(dsl).to_web_code()
        self.assertIn('<span style="white-space: nowrap">   </span>', html)

    def test_rich_text_fonts_without_figma_metadata_are_bundled(self):
        fragment = TextComponent(id="fragment", style=Style(font_family="SFProDisplay-Semibold", font_weight=600),
                                 props=TextComponentProps(text="560"))
        rich = ContainerComponent(id="rich", type=ComponentType.CONTAINER_RICH.value,
                                  style=Style(font_family="PingFangSC-Regular"),
                                  props=ContainerComponentProps(), children=[fragment])
        metadata = Metadata(url="", node_id="1:1", width=100, height=100, name="test",
                            image_url="", file_key="file", image_scale=1, extra_dict={})
        dsl = DSL(metadata=metadata, components=[rich])
        exporter = ExportService(image_scale=[1])
        exporter._traversal_component(dsl)
        self.assertEqual(exporter._export_font_map["SFProDisplay-Semibold"], "SF-Pro-Display-Semibold.otf")
        self.assertEqual(exporter._export_font_map["PingFangSC-Regular"], "PingFangSC-Regular.otf")
        html = DslToWebCodeService(dsl, exporter._export_font_map).to_web_code()
        self.assertIn('font-family: "SFProDisplay-Semibold"', html)
        with tempfile.TemporaryDirectory() as directory:
            exporter._copy_font_files(directory)
            self.assertTrue((Path(directory) / "fonts/SF-Pro-Display-Semibold.otf").is_file())

    def test_douyin_font_is_registered_and_bundled_with_license(self):
        text = TextComponent(id="text", style=Style(font_family="DOUYINSANSBOLD-GB", font_weight=700),
                             props=TextComponentProps(text="限时"),
                             figma=FigmaInfo(node_id="1:1", font_post_script_name="DOUYINSANSBOLD-GB"))
        metadata = Metadata(url="", node_id="1:1", width=100, height=100, name="test",
                            image_url="", file_key="file", image_scale=1, extra_dict={})
        dsl = DSL(metadata=metadata, components=[text])
        exporter = ExportService(image_scale=[1])
        exporter._check_text_node(text)
        self.assertEqual(exporter._export_font_map, {"DOUYINSANSBOLD-GB": "DouyinSansBold.ttf"})
        with tempfile.TemporaryDirectory() as directory:
            exporter._copy_font_files(directory)
            self.assertGreater((Path(directory) / "fonts/DouyinSansBold.ttf").stat().st_size, 100000)
            self.assertIn("SIL OPEN FONT LICENSE", (Path(directory) / "fonts/DouyinSans-OFL.txt").read_text())
        html = DslToWebCodeService(dsl, exporter._export_font_map).to_web_code()
        self.assertIn('font-family: "DOUYINSANSBOLD-GB"', html)
        self.assertIn('src: url("./fonts/DouyinSansBold.ttf")', html)
        self.assertIn('font-weight: 700', html)

    def test_unconfigured_font_keeps_existing_behavior(self):
        self.assertIsNone(FontConfig.get_font_file("unconfigured-font"))
        self.assertIsNone(FontConfig.get_font_weight("unconfigured-font"))

    def test_fangzheng_font_is_exported(self):
        name = "FZFANGJHS--GB1-0"
        text = TextComponent(id=name, style=Style(font_family=name, font_weight=400),
                             props=TextComponentProps(text="方正"),
                             figma=FigmaInfo(node_id=name, font_post_script_name=name))
        exporter = ExportService(image_scale=[1])
        exporter._check_text_node(text)
        self.assertEqual(exporter._export_font_map, {name: "FZFangJHJW.TTF"})
        self.assertEqual(FontConfig.get_font_weight(name), 400)
        metadata = Metadata(url="", node_id="1:1", width=100, height=100, name="test",
                            image_url="", file_key="file", image_scale=1, extra_dict={})
        html = DslToWebCodeService(DSL(metadata=metadata, components=[text]), exporter._export_font_map).to_web_code()
        self.assertIn('font-family: "FZFANGJHS--GB1-0";\n          src: url("./fonts/FZFangJHJW.TTF");\n          font-weight: 400;', html)
        with tempfile.TemporaryDirectory() as directory:
            exporter._copy_font_files(directory)
            self.assertGreater((Path(directory) / 'fonts/FZFangJHJW.TTF').stat().st_size, 100000)

    def test_sf_pro_semibold_variable_font_is_exported(self):
        name = "SFPro-Semibold"
        text = TextComponent(id=name, style=Style(font_family=name, font_weight=590),
                             props=TextComponentProps(text="123"),
                             figma=FigmaInfo(node_id=name, font_post_script_name=name))
        exporter = ExportService(image_scale=[1])
        exporter._check_text_node(text)
        self.assertEqual(exporter._export_font_map, {name: "SF-Pro.ttf"})
        self.assertEqual(FontConfig.get_font_weight(name), 590)
        metadata = Metadata(url="", node_id="1:1", width=100, height=100, name="test",
                            image_url="", file_key="file", image_scale=1, extra_dict={})
        html = DslToWebCodeService(DSL(metadata=metadata, components=[text]), exporter._export_font_map).to_web_code()
        self.assertIn('font-family: "SFPro-Semibold";\n          src: url("./fonts/SF-Pro.ttf");\n          font-weight: 590;', html)
        with tempfile.TemporaryDirectory() as directory:
            exporter._copy_font_files(directory)
            self.assertGreater((Path(directory) / 'fonts/SF-Pro.ttf').stat().st_size, 100000)

    def test_sf_pro_display_weights_are_copied_and_declared(self):
        weights = {"Light": 300, "Regular": 400, "Medium": 500,
                   "Semibold": 600, "Bold": 700}
        exporter = ExportService(image_scale=[1])
        components = []
        for suffix, weight in weights.items():
            name = f"SFProDisplay-{suffix}"
            filename = f"SF-Pro-Display-{suffix}.otf"
            self.assertEqual(FontConfig.get_font_file(name), filename)
            self.assertEqual(FontConfig.get_font_weight(name), weight)
            text = TextComponent(id=name, style=Style(font_family=name, font_weight=weight),
                                 props=TextComponentProps(text="123"),
                                 figma=FigmaInfo(node_id=name, font_post_script_name=name))
            exporter._check_text_node(text)
            components.append(text)
        metadata = Metadata(url="", node_id="1:1", width=100, height=100, name="test",
                            image_url="", file_key="file", image_scale=1, extra_dict={})
        html = DslToWebCodeService(DSL(metadata=metadata, components=components), exporter._export_font_map).to_web_code()
        with tempfile.TemporaryDirectory() as directory:
            exporter._copy_font_files(directory)
            for suffix, weight in weights.items():
                name = f"SFProDisplay-{suffix}"
                filename = f"SF-Pro-Display-{suffix}.otf"
                path = Path(directory) / "fonts" / filename
                self.assertGreater(path.stat().st_size, 100000)
                self.assertEqual(path.read_bytes()[:4], b"OTTO")
                self.assertIn(f'font-family: "{name}";\n          src: url("./fonts/{filename}");\n          font-weight: {weight};', html)

    def test_all_pingfang_weights_export_with_matching_css(self):
        weights = {"Ultralight": 100, "Thin": 200, "Light": 300,
                   "Regular": 400, "Medium": 500, "Semibold": 600}
        exporter = ExportService(image_scale=[1])
        components = []
        for suffix, weight in weights.items():
            name = f"PingFangSC-{suffix}"
            text = TextComponent(id=name, style=Style(font_family=name, font_weight=weight),
                                 props=TextComponentProps(text="测试"),
                                 figma=FigmaInfo(node_id=name, font_post_script_name=name))
            exporter._check_text_node(text)
            components.append(text)
            filename = f"{name}.otf"
            self.assertEqual(FontConfig.get_font_file(name), filename)
            self.assertEqual(FontConfig.get_font_weight(name), weight)
        metadata = Metadata(url="", node_id="1:1", width=100, height=100, name="test",
                            image_url="", file_key="file", image_scale=1, extra_dict={})
        html = DslToWebCodeService(DSL(metadata=metadata, components=components), exporter._export_font_map).to_web_code()
        with tempfile.TemporaryDirectory() as directory:
            exporter._copy_font_files(directory)
            for suffix, weight in weights.items():
                name = f"PingFangSC-{suffix}"
                filename = f"{name}.otf"
                path = Path(directory) / "fonts" / filename
                self.assertGreater(path.stat().st_size, 100000)
                self.assertEqual(path.read_bytes()[:4], b"OTTO")
                self.assertIn(f'font-family: "{name}";\n          src: url("./fonts/{filename}");\n          font-weight: {weight};', html)
            self.assertFalse((Path(directory) / "fonts/PingFangSC-source-LICENSE.txt").exists())


if __name__ == "__main__":
    unittest.main()
