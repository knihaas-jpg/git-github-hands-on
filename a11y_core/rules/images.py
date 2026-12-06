from ..findings import Finding
from .base import BaseRule


class ImageAltRule(BaseRule):
    rule_id = "img-alt"
    category = "images"
    _suspicious_values = {
        "image", "photo", "picture", "graphic", "img", "logo", "icon", "banner",
        "image of", "photo of", "picture of", "graphic of",
    }
    _generic_prefixes = (
        "image of ", "photo of ", "picture of ", "graphic of ",
        "image showing ", "photo showing ", "picture showing ", "graphic showing ",
    )

    def run(self, soup):
        findings = []
        for image in soup.find_all("img"):
            role = (image.get("role") or "").casefold().split()
            if "aria-hidden" in image.attrs and image.get("aria-hidden", "").casefold() == "true":
                continue
            if {"presentation", "none"} & set(role):
                continue
            alt = image.get("alt")
            snippet = str(image)[:2000]
            if alt is None:
                findings.append(Finding(
                    "img-alt-missing", self.category, "error", "1.1.1 Non-text Content (A)",
                    "Image is missing alternative text.",
                    snippet,
                    "Add concise alt text describing the image's meaning or purpose.",
                ))
            elif not alt.strip():
                findings.append(Finding(
                    "img-alt-empty", self.category, "review", "1.1.1 Non-text Content (A)",
                    "Empty alternative text needs review.",
                    snippet,
                    "Confirm the image is decorative; otherwise provide meaningful alt text.",
                ))
            elif alt.strip().casefold() in self._suspicious_values or alt.strip().casefold().endswith((".jpg", ".jpeg", ".png", ".gif", ".webp")):
                findings.append(Finding(
                    "img-alt-suspicious", self.category, "warning", "1.1.1 Non-text Content (A)",
                    "Alternative text may be a generic label or filename.",
                    snippet,
                    "Review the alt text and describe the image's purpose instead of its file type or filename.",
                ))
            elif alt.strip().casefold().startswith(self._generic_prefixes):
                findings.append(Finding(
                    "img-alt-generic", self.category, "review", "1.1.1 Non-text Content (A)",
                    "Alternative text may use generic phrasing.",
                    snippet,
                    "Review whether this description communicates the image's specific purpose.",
                ))
        return findings
