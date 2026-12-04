"""Offline PDF regression checks: python scripts/test_pdf_export.py.

Uses the existing application dependencies; no model or Gemini API required.
"""
import io
import sys
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from services.pdf_export import generate_inspection_pdf, _report_parts, _confidence, _fit_image


class PDFExportTests(unittest.TestCase):
    def test_duplicate_handling(self):
        parts, model, limits = _report_parts(
            "Inspection ID: MG-1\nInspection ID: edited\n\n"
            "AI-GENERATED NARRATIVE (review before approving report)\n"
            "Review & follow up.\n\nMODEL IDENTIFICATION\ncheckpoint: YOLO26n\n\n"
            "MODEL LIMITATIONS\n- Example limitation",
            "Gemini AI narrative (human review required)",
            {"Inspection ID: MG-1"}, ["Example limitation"],
        )
        self.assertNotIn("Inspection ID: MG-1", parts)
        self.assertIn("Inspection ID: edited", parts)
        self.assertIn("Review & follow up.", parts)
        self.assertEqual(model, ["checkpoint: YOLO26n"])
        self.assertEqual(limits, ["Example limitation"])

    def test_confidence(self):
        self.assertEqual(_confidence(.84), "84%")
        self.assertEqual(_confidence(None), "Not available")
        self.assertEqual(_confidence(float("nan")), "Not available")

    def test_pdf_cases(self):
        for count, size, detections in [
            (1, (800, 450), 3), (4, (800, 450), 3),
            (3, (350, 1200), 3), (1, (800, 450), 135),
            (1, (800, 450), 0), (0, (800, 450), 0),
        ]:
            with self.subTest(count=count, size=size, detections=detections):
                buffer = io.BytesIO()
                Image.new("RGB", size, "#286A89").save(buffer, format="PNG")
                png = buffer.getvalue()
                fitted = _fit_image(png)
                self.assertAlmostEqual(fitted.drawWidth / fitted.drawHeight, size[0] / size[1])
                records = [
                    {"class_name": "net", "confidence": .84, "status": "Confirmed"},
                    {"class_name": "rope", "confidence": .72, "status": "Rejected"},
                    {"class_name": "rope", "confidence": None, "status": "Pending"},
                ] * (detections // 3)
                images = [
                    {"name": f"image {i} & <sample>.png", "original_png": png,
                     "annotated_png": png, "detections": records}
                    for i in range(count)
                ]
                total = count * detections // 3
                pdf = generate_inspection_pdf(
                    "MG-1", "2026-12-04", count, 0, total, 0, total, total,
                    "Approved", "Review & follow up.", "Custom report", images,
                    ["Example limitation"],
                )
                self.assertIsInstance(pdf, bytes)
                self.assertTrue(pdf.startswith(b"%PDF-"))
                self.assertTrue(pdf.rstrip().endswith(b"%%EOF"))


if __name__ == "__main__":
    unittest.main()
