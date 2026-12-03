"""调试历史的持久化与资源访问测试。"""
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from starlette.testclient import TestClient
from mdap_u2c.server.server import create_app
from mdap_u2c.server.controller import debug_controller


class FakeProcess:
    returncode = 0

    async def communicate(self, payload):
        config = json.loads(payload)
        export = Path(config["env"]["MDAP_EXPORT_LOCAL_DIR"])
        export.mkdir(parents=True)
        with zipfile.ZipFile(export / "result.zip", "w") as archive:
            archive.writestr("index.html", '<img src="images/a.png">')
            archive.writestr("images/a.png", b"image")
            archive.writestr("design.png", b"figma-image")
            archive.writestr("dsl.json", json.dumps({"metadata": {"width": 375, "height": 812}}))
        (export.parent / "design-3x.png").write_bytes(b"high-resolution-image")
        return b'DEBUG_RESULT={"zip":"result.zip","comparison_hd":true}\n', b''


async def fake_spawn(*args, **kwargs):
    return FakeProcess()


class DebugHistoryTest(unittest.TestCase):
    def test_sandbox_can_load_exported_fonts_without_opening_other_resources(self):
        job = "a" * 32
        with tempfile.TemporaryDirectory() as temporary, patch.object(debug_controller, "_ROOT", Path(temporary)), \
                TestClient(create_app()) as client:
            output = Path(temporary) / job / "output"
            (output / "fonts").mkdir(parents=True)
            (output / "fonts" / "sample.woff2").write_bytes(b"font data")
            (output / "fonts" / "private.txt").write_text("private")
            (output / "index.html").write_text("<html></html>")
            font_url = f"/debug/files/{job}/fonts/sample.woff2"
            response = client.get(font_url, headers={"origin": "null"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.content, b"font data")
            self.assertEqual(response.headers["access-control-allow-origin"], "null")
            self.assertEqual(response.headers["vary"], "Origin")
            self.assertIn("sandbox", response.headers["content-security-policy"])
            self.assertEqual(client.get(font_url, headers={"origin": "https://evil.example"}).status_code, 403)
            self.assertEqual(client.get(font_url, headers={"origin": "null", "host": "evil.example"}).status_code, 403)
            self.assertEqual(client.get(f"/debug/files/{job}/index.html", headers={"origin": "null"}).status_code, 403)
            self.assertEqual(client.get(f"/debug/files/{job}/fonts/private.txt", headers={"origin": "null"}).status_code, 403)
            self.assertEqual(client.delete(f"/debug/history/{job}", headers={"origin": "null"}).status_code, 403)

    def test_generate_list_open_and_delete(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(debug_controller, "_ROOT", Path(temporary)), \
                patch.object(debug_controller.asyncio, "create_subprocess_exec", fake_spawn), \
                TestClient(create_app()) as client:
            payload = {"url": "https://www.figma.com/design/abc/page?node-id=1-2", "provider": "openai",
                       "model": "vision", "base_url": "https://model.example/v1", "api_key": "secret"}
            response = client.post("/debug/generate", json=payload)
            self.assertEqual(response.status_code, 200, response.text)
            generated = response.json()
            record_path = Path(temporary) / generated["id"] / "history.json"
            self.assertNotIn("secret", record_path.read_text())
            self.assertNotIn("model.example", record_path.read_text())
            items = client.get("/debug/history").json()["items"]
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]["model"], "vision")
            self.assertEqual((generated["width"], generated["height"]), (375, 812))
            self.assertTrue(generated["comparison_hd"])
            self.assertEqual(client.get(generated["design"]).content, b"high-resolution-image")
            opened = client.get("/debug/history/" + generated["id"])
            self.assertEqual(opened.json()["html"], generated["html"])
            self.assertEqual(opened.json()["design"], generated["design"])
            self.assertTrue(opened.json()["comparison_hd"])
            self.assertEqual(opened.json()["width"], 375)
            self.assertEqual(client.get(generated["preview"].replace("index.html", "images/a.png")).content, b"image")
            self.assertEqual(client.delete("/debug/history/" + generated["id"]).status_code, 200)
            self.assertEqual(client.get("/debug/history").json()["items"], [])
            self.assertEqual(client.get(generated["preview"]).status_code, 404)
            self.assertEqual(client.get("/debug/history/" + generated["id"]).status_code, 404)
            self.assertEqual(client.post("/debug/generate", headers={"origin": "http://evil.example"}, json=payload).status_code, 403)

    def test_failed_high_resolution_export_keeps_original_image(self):
        class LowResolutionProcess(FakeProcess):
            async def communicate(self, payload):
                await super().communicate(payload)
                export = Path(json.loads(payload)["env"]["MDAP_EXPORT_LOCAL_DIR"])
                (export.parent / "design-3x.png").unlink()
                return (b'DEBUG_RESULT={"zip":"result.zip","comparison_hd":false,'
                        b'"comparison_error":{"stage":"figma_export","reason":"timeout",'
                        b'"error_type":"HttpConnectionError","url":"secret-url"}}\n'), b''

        async def spawn_low_resolution(*args, **kwargs):
            return LowResolutionProcess()

        with tempfile.TemporaryDirectory() as temporary, patch.object(debug_controller, "_ROOT", Path(temporary)), \
                patch.object(debug_controller.asyncio, "create_subprocess_exec", spawn_low_resolution), \
                TestClient(create_app()) as client:
            with self.assertLogs(debug_controller._log, level="WARNING") as logs:
                response = client.post("/debug/generate", json={"url": "https://www.figma.com/design/abc/page?node-id=1-2"})
            self.assertEqual(response.status_code, 200, response.text)
            result = response.json()
            self.assertIn("figma_export", logs.output[0])
            self.assertIn("timeout", logs.output[0])
            self.assertIn(result["id"], logs.output[0])
            self.assertNotIn("secret-url", logs.output[0])
            self.assertFalse(result["comparison_hd"])
            self.assertEqual(client.get(result["design"]).content, b"figma-image")
            self.assertFalse(client.get("/debug/history/" + result["id"]).json()["comparison_hd"])

    def test_missing_design_is_not_saved_as_success(self):
        class MissingImageProcess:
            returncode = 0

            async def communicate(self, payload):
                export = Path(json.loads(payload)["env"]["MDAP_EXPORT_LOCAL_DIR"])
                export.mkdir(parents=True)
                with zipfile.ZipFile(export / "result.zip", "w") as archive:
                    archive.writestr("index.html", "<html></html>")
                    archive.writestr("dsl.json", json.dumps({"metadata": {"width": 375, "height": 812}}))
                return b'DEBUG_RESULT={"zip":"result.zip"}\n', b''

        async def spawn_missing(*args, **kwargs):
            return MissingImageProcess()

        with tempfile.TemporaryDirectory() as temporary, patch.object(debug_controller, "_ROOT", Path(temporary)), \
                patch.object(debug_controller.asyncio, "create_subprocess_exec", spawn_missing), \
                TestClient(create_app()) as client:
            response = client.post("/debug/generate", json={"url": "https://www.figma.com/design/abc/page?node-id=1-2"})
            self.assertEqual(response.status_code, 500)
            self.assertIn("缺少 Figma 设计图", response.json()["error"])
            self.assertEqual(client.get("/debug/history").json()["items"], [])
            self.assertEqual(list(Path(temporary).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
