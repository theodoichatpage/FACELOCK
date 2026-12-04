import unittest

from PIL import Image

from strict import protect_and_verify, qa_report, read_image, validate_masks, write_png
from workflow import make_workflow


class StrictTest(unittest.TestCase):
    def setUp(self):
        self.original = Image.new("RGB", (4, 4), (10, 60, 120))
        self.stitched = Image.new("RGB", (4, 4), (10, 61, 120))
        self.protected = Image.new("L", (4, 4))
        self.protected.paste(255, (0, 0, 2, 2))
        self.edit = Image.new("L", (4, 4))
        self.edit.paste(255, (0, 2, 4, 4))

    def test_compares_the_saved_png(self):
        data, report = protect_and_verify(self.original, self.stitched, self.protected, self.edit)
        self.assertEqual(report["protected_pixels"], 4)
        self.assertEqual(report["protected_pixels_changed"], 0)
        self.assertEqual(report["protected_max_channel_delta"], 0)
        self.assertEqual(report["edited_pixels_changed"], 8)
        self.assertEqual(qa_report(self.original, data, self.protected, self.edit), report)

    def test_detects_single_channel_difference(self):
        data = write_png(self.stitched)
        report = qa_report(self.original, data, self.protected, self.edit)
        self.assertEqual(report["protected_pixels_changed"], 4)
        self.assertEqual(report["protected_max_channel_delta"], 1)

    def test_rejects_overlapping_masks(self):
        with self.assertRaises(ValueError):
            validate_masks(self.original, self.protected, self.protected)

    def test_rejects_bad_mask_on_input(self):
        mask = self.edit.copy()
        mask.putpixel((0, 0), 127)
        with self.assertRaises(ValueError):
            read_image(write_png(mask), mask=True)

    def test_rejects_noop(self):
        with self.assertRaises(ValueError):
            protect_and_verify(self.original, self.original, self.protected, self.edit)

    def test_connects_upstream_nodes(self):
        graph = make_workflow("source.png", "edit.png", "model.safetensors", "blue uniform", 42)
        self.assertEqual(graph["3"]["class_type"], "InpaintCropImproved")
        self.assertEqual(graph["10"]["class_type"], "InpaintStitchImproved")
        self.assertEqual(graph["10"]["inputs"]["stitcher"], ["3", 0])
        self.assertEqual(graph["11"]["inputs"]["images"], ["10", 0])


if __name__ == "__main__":
    unittest.main()
