import json
import socket
import time
from unittest.mock import Mock, patch

import requests
from django.contrib.auth.models import User
from django.test import TestCase

from a11y_core.contrast import ContrastInputError, contrast_ratio, evaluate, parse_color
from a11y_core.fetcher import FetchError, validate_url
from a11y_core.findings import Finding as CoreFinding
from a11y_core.fixes import apply_finding_fix
from a11y_core.parser import parse_html
from a11y_core.rules.base import BaseRule
from a11y_core.runner import audit_html

from .audit import analyze_html, fetch_public_html
from .models import AuditRun, ChecklistResponse, CmsPage, ContrastResult, Finding


class AccessibilityAuditTests(TestCase):
    def test_scanner_reports_missing_alt_skipped_heading_and_vague_link(self):
        result = analyze_html(
            '<h1>Page</h1><h3>Section</h3><img src="photo.jpg"><a href="/info">Click here</a>'
        )
        self.assertEqual(result["summary"]["criticalCount"], 1)
        self.assertEqual(result["summary"]["warningCount"], 1)
        self.assertEqual(result["summary"]["infoCount"], 1)
        self.assertEqual(
            {finding["category"] for finding in result["findings"]},
            {"images", "headings", "links"},
        )

    def test_wcag_contrast_and_input_validation(self):
        self.assertEqual(contrast_ratio("#000", "#fff"), 21.0)
        result = analyze_html("<p>Test</p>", foreground="#777777", background="#ffffff")
        self.assertFalse(result["contrast"]["passes"])
        self.assertEqual(result["summary"]["warningCount"], 1)
        with self.assertRaises(ValueError):
            contrast_ratio("red", "#ffffff")

    def test_keyboard_checklist_is_stored_as_manual_review(self):
        result = analyze_html(
            "<h1>Page</h1>",
            checklist={"tab-reach": True, "focus-visible": False},
        )
        self.assertFalse(result["checklist"]["focus-visible"])
        self.assertTrue(any(finding["category"] == "keyboard" for finding in result["findings"]))
        self.assertEqual(len(result["checklist"]), 5)

    def test_rules_cover_empty_and_suspicious_alt_empty_headings_and_named_links(self):
        result = audit_html(
            '<img src="logo.png" alt=""><img src="photo.jpg" alt="photo.jpg">'
            '<h1></h1><a href="/help" aria-label="Help page"></a>'
        )
        findings = {finding.rule_id for finding in result.findings}
        self.assertIn("img-alt-empty", findings)
        self.assertIn("img-alt-suspicious", findings)
        self.assertIn("heading-empty", findings)
        self.assertNotIn("link-empty", findings)
        self.assertEqual(next(item for item in result.findings if item.rule_id == "img-alt-empty").severity, "review")

    def test_heading_outline_and_generic_link_review(self):
        result = audit_html('<h1>Title</h1><h2>Section</h2><h4>Skipped</h4><a href="/x">Read more</a>')
        findings = {finding.rule_id: finding for finding in result.findings}
        self.assertEqual(findings["heading-level-skipped"].severity, "warning")
        self.assertEqual(findings["link-generic"].severity, "review")
        self.assertIn("review", findings["link-generic"].severity)

    def test_scanner_flags_raw_url_duplicate_link_labels_and_generic_alt_phrases(self):
        result = audit_html(
            '<h1>Links</h1><a href="https://example.com">https://example.com</a>'
            '<a href="http://localhost:8000">http://localhost:8000</a>'
            '<a href="/first">More information</a><a href="/second">More information</a>'
            '<img src="dog.jpg" alt="Photo of a golden retriever">'
        )
        findings = [finding.rule_id for finding in result.findings]
        self.assertEqual(findings.count("link-raw-url"), 2)
        self.assertEqual(findings.count("link-duplicate-label"), 2)
        self.assertIn("img-alt-generic", findings)
        decorative_images = audit_html(
            '<img src="shape.svg" role="presentation"><img src="hidden.png" aria-hidden="true">'
        )
        self.assertNotIn("img-alt-missing", [finding.rule_id for finding in decorative_images.findings])

    def test_heading_without_h1_is_a_review_and_html_parser_handles_empty_input(self):
        result = audit_html("<p>Malformed <b>HTML")
        self.assertIn("heading-h1-missing", {finding.rule_id for finding in result.findings})
        self.assertIsInstance(audit_html("").findings, list)

    def test_contrast_known_values_support_hex_and_rgb(self):
        self.assertEqual(contrast_ratio("#000000", "#ffffff"), 21.0)
        self.assertEqual(contrast_ratio("#ffffff", "#ffffff"), 1.0)
        self.assertEqual(contrast_ratio("#767676", "#ffffff"), 4.54)
        self.assertEqual(parse_color("rgb(255, 255, 255)"), (255, 255, 255))
        self.assertEqual(evaluate("#000", "#fff")["passes_large"], True)
        with self.assertRaises(ContrastInputError):
            parse_color("rgb(256, 0, 0)")

    def test_findings_parser_and_base_rule_contract(self):
        finding = CoreFinding("test", "images", "error", "1.1.1", "Message", "<img>", "Fix")
        self.assertEqual(finding.as_dict()["rule_id"], "test")
        self.assertEqual(parse_html("<p>valid</p>").p.text, "valid")
        with self.assertRaises(ValueError):
            parse_html(None)
        with self.assertRaises(NotImplementedError):
            BaseRule().run(None)

    def test_empty_link_fix_adds_a_name_without_removing_decorative_children(self):
        fixed_html = apply_finding_fix(
            '<a href="/download"><span class="icon"></span></a>',
            "link-empty",
            '<a href="/download"><span class="icon"></span></a>',
            replacement_text="Download the guide",
        )
        self.assertIn('aria-label="Download the guide"', fixed_html)
        self.assertIn('<span class="icon"></span>', fixed_html)

    def test_rules_cover_h1_heading_empty_and_link_edge_cases(self):
        result = audit_html(
            '<h1>One</h1><h1>Two</h1><h2></h2><a href="/empty"></a>'
            '<a><span>No href</span></a><a href="/image"><img alt="Logo"></a>'
        )
        findings = {finding.rule_id: finding for finding in result.findings}
        self.assertIn("heading-h1-multiple", findings)
        self.assertIn("heading-empty", findings)
        self.assertIn("link-empty", findings)
        self.assertIn("link-no-destination", findings)
        named_image_link = audit_html('<a href="/image"><img alt="Logo"></a>')
        self.assertNotIn("link-empty", [item.rule_id for item in named_image_link.findings])

    def test_runner_validates_checklist_and_contrast_arguments(self):
        disabled = {key: False for key in ("images", "headings", "links", "contrast", "keyboard")}
        self.assertEqual(audit_html("<img>", enabled_checks=disabled).findings, [])
        with self.assertRaises(ValueError):
            audit_html("<p>Page</p>", foreground="#fff")
        with self.assertRaises(ValueError):
            audit_html("<p>Page</p>", large_text="yes")
        with self.assertRaises(ValueError):
            audit_html("<p>Page</p>", checklist={"unexpected": True})

    def test_url_validation_rejects_bad_schemes_credentials_ports_and_dns(self):
        for url in ("file:///etc/passwd", "http://user:pass@example.com/", "http://example.com:8080/"):
            with self.assertRaises(FetchError):
                validate_url(url)
        with patch("a11y_core.fetcher.socket.getaddrinfo", side_effect=OSError("DNS failed")):
            with self.assertRaisesRegex(FetchError, "could not be resolved"):
                validate_url("https://example.com/")
        with patch(
            "a11y_core.fetcher.socket.getaddrinfo",
            return_value=[(None, None, None, None, ("10.0.0.5", 443))],
        ):
            with self.assertRaisesRegex(FetchError, "private"):
                validate_url("https://example.com/")

    def test_fetcher_success_and_stream_error_handling(self):
        good_response = Mock(
            status_code=200,
            headers={"Content-Type": "text/html"},
            encoding="utf-8",
            is_redirect=False,
            is_permanent_redirect=False,
        )
        good_response.iter_content.return_value = iter([b"<h1>Page</h1>"])
        public_address = [(None, None, None, None, ("93.184.216.34", 443))]
        with patch("a11y_core.fetcher.socket.getaddrinfo", return_value=public_address), patch(
            "a11y_core.fetcher.requests.Session.get", return_value=good_response
        ):
            self.assertEqual(fetch_public_html("https://example.com/"), ("<h1>Page</h1>", "https://example.com/"))

        interrupted_response = Mock(
            status_code=200,
            headers={"Content-Type": "text/html"},
            encoding="utf-8",
            is_redirect=False,
            is_permanent_redirect=False,
        )
        interrupted_response.iter_content.side_effect = requests.ConnectionError("reset")
        with patch("a11y_core.fetcher.socket.getaddrinfo", return_value=public_address), patch(
            "a11y_core.fetcher.requests.Session.get", return_value=interrupted_response
        ), self.assertRaisesRegex(FetchError, "interrupted"):
            fetch_public_html("https://example.com/")

    def test_fetcher_limits_streamed_bytes_and_rejects_bad_content_length(self):
        response = Mock(
            status_code=200,
            headers={"Content-Type": "text/html"},
            encoding="utf-8",
            is_redirect=False,
            is_permanent_redirect=False,
        )
        response.iter_content.return_value = iter([b"123456789"])
        public_address = [(None, None, None, None, ("93.184.216.34", 80))]
        with patch("a11y_core.fetcher.MAX_BYTES", 8), patch(
            "a11y_core.fetcher.socket.getaddrinfo", return_value=public_address
        ), patch("a11y_core.fetcher.requests.Session.get", return_value=response), self.assertRaisesRegex(
            FetchError, "too large"
        ):
            fetch_public_html("http://example.com/")

        response.headers = {"Content-Type": "text/html", "Content-Length": "not-a-number"}
        with patch("a11y_core.fetcher.socket.getaddrinfo", return_value=public_address), patch(
            "a11y_core.fetcher.requests.Session.get", return_value=response
        ), self.assertRaisesRegex(FetchError, "invalid content length"):
            fetch_public_html("http://example.com/")

    def test_audit_performance_for_medium_html(self):
        medium_html = "<h1>Page</h1>" + "".join(
            f'<h2>Section {index}</h2><p>Content for section {index}</p><a href="/{index}">Section {index}</a>'
            for index in range(250)
        )
        for html in ("<h1>Small page</h1><p>Content</p>", medium_html):
            with self.subTest(html_size=len(html)):
                started = time.perf_counter()
                result = audit_html(html)
                elapsed = time.perf_counter() - started
                self.assertEqual(result.summary["violationsCount"], 0)
                self.assertLess(elapsed, 3.0)

    def test_url_scanner_rejects_loopback_addresses(self):
        with self.assertRaises(FetchError):
            fetch_public_html("http://127.0.0.1:8000/")

    def test_fetcher_handles_timeout_http_errors_content_type_and_size(self):
        public_dns = patch(
            "a11y_core.fetcher.socket.getaddrinfo",
            return_value=[(None, None, None, None, ("93.184.216.34", 80))],
        )
        with public_dns, patch("a11y_core.fetcher.requests.Session.get", side_effect=requests.Timeout):
            with self.assertRaises(FetchError):
                fetch_public_html("http://example.com/")

        for status, headers, chunks, expected in [
            (503, {"Content-Type": "text/html"}, [], "HTTP 503"),
            (200, {"Content-Type": "application/json"}, [], "HTML page"),
            (200, {"Content-Type": "text/html", "Content-Length": "2097153"}, [], "too large"),
        ]:
            response = Mock(
                status_code=status,
                headers=headers,
                encoding="utf-8",
                is_redirect=False,
                is_permanent_redirect=False,
            )
            response.iter_content.return_value = iter(chunks)
            with public_dns, patch("a11y_core.fetcher.requests.Session.get", return_value=response):
                with self.assertRaisesRegex(FetchError, expected):
                    fetch_public_html("http://example.com/")

    def test_fetcher_revalidates_redirect_destination(self):
        response = Mock(
            status_code=302,
            headers={"Location": "http://127.0.0.1/admin"},
            is_redirect=True,
            is_permanent_redirect=False,
        )
        with patch(
            "a11y_core.fetcher.socket.getaddrinfo",
            side_effect=[
                [(None, None, None, None, ("93.184.216.34", 80))],
                [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 80))],
            ],
        ), patch("a11y_core.fetcher.requests.Session.get", return_value=response) as get:
            with self.assertRaises(FetchError):
                fetch_public_html("http://example.com/")
        get.assert_called_once()


class CmsApiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="editor@example.com",
            email="editor@example.com",
            password="Secure-test-password-2026!",
        )
        self.client.force_login(self.user)

    def post_json(self, path, body):
        return self.client.post(path, data=json.dumps(body), content_type="application/json")

    def test_registration_creates_account_and_starter_pages(self):
        self.client.logout()
        response = self.post_json("/api/auth/register", {
            "email": "new-editor@example.com",
            "password": "Tidewater-Cloud-Quilt-2026!",
        })
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["user"]["email"], "new-editor@example.com")
        self.assertEqual(CmsPage.objects.filter(owner__email="new-editor@example.com").count(), 2)

    def test_application_shell_is_served_with_csrf_cookie(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("csrftoken", response.cookies)

    def test_page_html_is_sanitized_and_pages_are_owner_scoped(self):
        response = self.post_json("/api/pages/", {
            "title": "Test page",
            "body_html": '<h1>Hello</h1><script>alert(1)</script><img src="x.jpg">',
        })
        self.assertEqual(response.status_code, 201)
        page = response.json()["page"]
        self.assertNotIn("<script>", page["body_html"])
        self.assertEqual(CmsPage.objects.filter(owner=self.user).count(), 1)

        other_user = User.objects.create_user(username="other", password="Another-test-password-2026!")
        other_page = CmsPage.objects.create(owner=other_user, title="Private", body_html="")
        self.assertEqual(self.client.get(f"/api/pages/{other_page.id}/").status_code, 404)

    def test_audit_is_persisted_and_publish_gate_blocks_critical_findings(self):
        page = CmsPage.objects.create(
            owner=self.user,
            title="Needs fixes",
            body_html='<h1>Page</h1><img src="missing-alt.jpg">',
        )
        response = self.post_json("/api/audit", {
            "page_id": page.id,
            "foreground": "#111111",
            "background": "#ffffff",
            "checklist": {
                "tab-reach": True,
                "focus-visible": True,
                "focus-order": True,
                "activate": True,
                "no-trap": True,
            },
        })
        self.assertEqual(response.status_code, 201)
        audit_id = response.json()["audit"]["id"]
        self.assertTrue(AuditRun.objects.filter(id=audit_id, page=page).exists())
        self.assertTrue(Finding.objects.filter(audit_id=audit_id, severity="error").exists())
        self.assertEqual(ChecklistResponse.objects.filter(audit_id=audit_id).count(), 5)
        self.assertTrue(ContrastResult.objects.filter(audit_id=audit_id).exists())
        audit = AuditRun.objects.get(id=audit_id)
        self.assertEqual(audit.source_type, AuditRun.SourceType.HTML)
        self.assertGreaterEqual(audit.duration_ms, 0)
        self.assertEqual(audit.total_issues, 1)
        self.assertIn("<h1>Page</h1>", audit.html_snapshot)
        self.assertTrue(audit.checklist["tab-reach"])
        self.assertTrue(ChecklistResponse.objects.get(audit_id=audit_id, item_key="tab-reach").completed)
        report = self.client.get(f"/api/audits/{audit_id}").json()["audit"]
        self.assertEqual(report["findings"][0]["wcag_reference"], "1.1.1 Non-text Content (A)")
        self.assertTrue(report["findings"][0]["recommendation"])
        publish_response = self.post_json(f"/api/pages/{page.id}/publish", {})
        self.assertEqual(publish_response.status_code, 409)

    def test_live_audit_preview_does_not_persist_an_audit(self):
        response = self.post_json("/api/audit/preview", {
            "html": '<h1>Draft</h1><img src="missing-alt.jpg">',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["summary"]["criticalCount"], 1)
        self.assertEqual(AuditRun.objects.count(), 0)
        self.assertEqual(CmsPage.objects.count(), 0)

    def test_apply_fix_updates_saved_page_and_marks_finding_fixed(self):
        page = CmsPage.objects.create(
            owner=self.user,
            title="Fixable page",
            body_html='<h1>Page</h1><img src="portrait.jpg">',
        )
        audit = self.post_json("/api/audit", {"page_id": page.id}).json()["audit"]
        finding = next(item for item in audit["findings"] if item["rule_id"] == "img-alt-missing")
        response = self.post_json(
            f"/api/findings/{finding['id']}/apply-fix",
            {"replacement_text": "Editor reviewing a printed page"},
        )
        self.assertEqual(response.status_code, 200)
        page.refresh_from_db()
        self.assertIn('alt="Editor reviewing a printed page"', page.body_html)
        self.assertTrue(response.json()["finding"]["fixed"])

    def test_apply_fix_rejects_stale_targets_and_can_correct_skipped_heading(self):
        page = CmsPage.objects.create(
            owner=self.user,
            title="Stale page",
            body_html='<h1>Page</h1><img src="portrait.jpg">',
        )
        audit = self.post_json("/api/audit", {"page_id": page.id}).json()["audit"]
        image_finding = next(item for item in audit["findings"] if item["rule_id"] == "img-alt-missing")
        page.body_html = "<h1>Changed</h1>"
        page.save(update_fields=["body_html"])
        stale = self.post_json(
            f"/api/findings/{image_finding['id']}/apply-fix",
            {"replacement_text": "Portrait"},
        )
        self.assertEqual(stale.status_code, 409)

        page.body_html = "<h1>Page</h1><h4>Section</h4>"
        page.save(update_fields=["body_html"])
        audit = self.post_json("/api/audit", {"page_id": page.id}).json()["audit"]
        heading_finding = next(item for item in audit["findings"] if item["rule_id"] == "heading-level-skipped")
        fixed = self.post_json(f"/api/findings/{heading_finding['id']}/apply-fix", {})
        self.assertEqual(fixed.status_code, 200)
        page.refresh_from_db()
        self.assertIn("<h2>Section</h2>", page.body_html)

    def test_publish_requires_audit_of_current_page_content(self):
        page = CmsPage.objects.create(
            owner=self.user,
            title="Changed after audit",
            body_html="<h1>Page</h1>",
        )
        self.post_json("/api/audit", {"page_id": page.id})
        page.body_html = '<h1>Page</h1><img src="new-image.jpg">'
        page.save(update_fields=["body_html"])
        response = self.post_json(f"/api/pages/{page.id}/publish", {})
        self.assertEqual(response.status_code, 409)
        self.assertIn("Run a fresh audit", response.json()["error"])

    def test_contrast_api_returns_normal_and_large_text_results(self):
        response = self.post_json("/api/contrast", {
            "foreground": "#767676",
            "background": "rgb(255, 255, 255)",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["ratio"], 4.54)
        self.assertTrue(response.json()["passes_normal"])
        self.assertTrue(response.json()["passes_large"])
        invalid = self.post_json("/api/contrast", {"foreground": "red", "background": "#fff"})
        self.assertEqual(invalid.status_code, 400)

    @patch("cms.services.fetch_html", return_value=("<h1>Remote page</h1>", "https://example.com/page"))
    def test_url_audit_records_source_url_and_snapshot(self, fetch_html):
        response = self.post_json("/api/audit", {"url": "https://example.com/page"})
        self.assertEqual(response.status_code, 201)
        page = CmsPage.objects.get(id=response.json()["page"]["id"])
        audit = AuditRun.objects.get(id=response.json()["audit"]["id"])
        self.assertEqual(page.url, "https://example.com/page")
        self.assertEqual(audit.source_type, AuditRun.SourceType.URL)
        self.assertIn("Remote page", audit.html_snapshot)
        fetch_html.assert_called_once_with("https://example.com/page")

    def test_settings_and_csv_export(self):
        settings_response = self.post_json("/api/settings", {
            "minimum_score": 70,
            "block_critical": False,
            "block_low_contrast": True,
            "enabled_checks": {"images": True, "headings": True},
        })
        self.assertEqual(settings_response.status_code, 200)
        self.assertEqual(settings_response.json()["minimum_score"], 70)

        page = CmsPage.objects.create(owner=self.user, title="Clean", body_html="<h1>Clean</h1>")
        audit = self.post_json("/api/audit", {"page_id": page.id}).json()["audit"]
        csv_response = self.client.get(f"/api/audits/{audit['id']}/export.csv")
        self.assertEqual(csv_response.status_code, 200)
        self.assertIn("text/csv", csv_response["Content-Type"])

    def test_published_page_is_public_but_draft_is_not(self):
        page = CmsPage.objects.create(
            owner=self.user,
            title="Public",
            body_html="<h2>Welcome</h2>",
            status=CmsPage.Status.PUBLISHED,
        )
        self.client.logout()
        response = self.client.get(f"/p/{page.id}/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "<h2>Welcome</h2>", html=True)

        page.status = CmsPage.Status.DRAFT
        page.save()
        self.assertEqual(self.client.get(f"/p/{page.id}/").status_code, 404)
