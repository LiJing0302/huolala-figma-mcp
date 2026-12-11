import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, MagicMock

from PIL import Image
from mdap_u2c.figma.client_figma import FigmaClient
from mdap_u2c.server.debug.worker import export_comparison_image


class DebugDesignImageTest(unittest.TestCase):
    def test_single_node_has_longer_export_timeout_than_batch(self):
        client = object.__new__(FigmaClient)
        client.client = MagicMock()
        client.client.get.return_value.json.return_value = {'images': {'1:2': 'image'}}
        self.assertEqual(client._request_images('file', {'ids': '1:2'}), {'1:2': 'image'})
        self.assertEqual(client.client.get.call_args.kwargs['timeout'], 60)
        with patch('mdap_u2c.figma.client_figma.HttpUtils') as make_client:
            make_client.return_value.get.return_value.json.return_value = {'images': {}}
            client._request_images('file', {'ids': '1:2,3:4'})
            self.assertEqual(make_client.call_args.kwargs['retry_times'], 0)
            self.assertEqual(make_client.return_value.get.call_args.kwargs['timeout'], 15)

    def test_figma_client_can_propagate_errors_without_changing_default(self):
        client = object.__new__(FigmaClient)
        client.client = SimpleNamespace(get=lambda *args, **kwargs: (_ for _ in ()).throw(TimeoutError("timed out")))
        with self.assertLogs("mdap_u2c.figma.client_figma", level="ERROR"):
            self.assertEqual(client.export_images("file", ["1:2"], scale=3), {})
            with self.assertRaises(TimeoutError):
                client.export_images("file", ["1:2"], scale=3, raise_errors=True)

    def test_requests_three_times_image_and_keeps_pixel_dimensions(self):
        metadata = SimpleNamespace(file_key="file", node_id="1:2", width=100, height=200)
        with tempfile.TemporaryDirectory() as directory, \
             patch("mdap_u2c.figma.client_figma.FigmaClient.get_instance") as get_client, \
             patch("mdap_u2c.utils.download_file.get_image_by_url", return_value=Image.new("RGB", (300, 600))):
            client = get_client.return_value
            client.export_images.return_value = {"1:2": "https://example.test/design.png"}
            path = Path(directory) / "design-3x.png"
            self.assertTrue(export_comparison_image(metadata, path))
            client.export_images.assert_called_once_with(file_key="file", node_ids=["1:2"], scale=3, raise_errors=True)
            with Image.open(path) as image:
                self.assertEqual(image.size, (300, 600))

    def test_smaller_image_is_not_misreported_as_three_times(self):
        metadata = SimpleNamespace(file_key="file", node_id="1:2", width=100, height=200)
        with tempfile.TemporaryDirectory() as directory, \
             patch("mdap_u2c.figma.client_figma.FigmaClient.get_instance") as get_client, \
             patch("mdap_u2c.utils.download_file.get_image_by_url", return_value=Image.new("RGB", (100, 200))):
            get_client.return_value.export_images.return_value = {"1:2": "https://example.test/design.png"}
            path = Path(directory) / "design-3x.png"
            diagnostic = {}
            self.assertFalse(export_comparison_image(metadata, path, diagnostic))
            self.assertFalse(path.exists())
            self.assertEqual(diagnostic["stage"], "image_dimensions")
            self.assertEqual(diagnostic["reason"], "size_too_small")
            self.assertEqual(diagnostic["actual"], [100, 200])
            self.assertEqual(diagnostic["expected"], [300, 600])

    def test_export_timeout_records_stage_without_exception_details(self):
        metadata = SimpleNamespace(file_key="file", node_id="1:2", width=100, height=200)
        with tempfile.TemporaryDirectory() as directory, \
             patch("mdap_u2c.figma.client_figma.FigmaClient.get_instance") as get_client:
            get_client.return_value.export_images.side_effect = ConnectionError("Read timed out https://example.test/?secret=value")
            diagnostic = {}
            self.assertFalse(export_comparison_image(metadata, Path(directory) / "image.png", diagnostic))
            self.assertEqual(diagnostic, {"stage": "figma_export", "reason": "timeout", "error_type": "ConnectionError"})

    def test_download_failure_records_stage(self):
        metadata = SimpleNamespace(file_key="file", node_id="1:2", width=100, height=200)
        with tempfile.TemporaryDirectory() as directory, \
             patch("mdap_u2c.figma.client_figma.FigmaClient.get_instance") as get_client, \
             patch("mdap_u2c.utils.download_file.get_image_by_url", side_effect=OSError("download failed")):
            get_client.return_value.export_images.return_value = {"1:2": "https://example.test/design.png"}
            diagnostic = {}
            self.assertFalse(export_comparison_image(metadata, Path(directory) / "image.png", diagnostic))
            self.assertEqual(diagnostic["stage"], "image_download")
            self.assertEqual(diagnostic["error_type"], "OSError")


if __name__ == "__main__":
    unittest.main()
