# AccessCMS

AccessCMS is a small Django-backed CMS prototype with accessibility auditing in the editor workflow.

## Features

- Editor registration and sign-in using Django sessions
- Page create, edit, search, delete, publish, and public preview APIs
- Public, sanitized published pages at `/p/<page-id>/`
- Audits for missing, empty, suspicious, and generic image alt text; heading hierarchy; empty, generic, raw-URL, and duplicate-label links; contrast; and a manual keyboard checklist
- Debounced audit feedback while editing; the unsaved preview runs after a short pause and does not create an audit record
- Apply-to-page controls for supported image, link, and heading findings; text fixes require editor-supplied wording and stale targets are rejected
- A reusable, Django-independent `a11y_core` package for parsing, rules, findings, contrast, fetching, and the audit runner
- WCAG AA contrast calculator
- Stored HTML snapshots, audit duration/source, findings, contrast results, normalized keyboard responses, and page-wise audit history
- CSV audit export and publish gating
- HTML sanitization, CSRF protection, per-user page access, bounded audit input, and public-URL checks that reject local/private addresses

Automated checks are aids, not an accessibility certification. Empty alt text, heading outlines, generic links, and all keyboard checklist answers are reported for human review where context matters. The keyboard checklist records manual review and is not an automated result.

The scanner implements missing/empty/suspicious/generic alt checks, heading skips/empty/missing or multiple H1 checks, empty/generic/raw-URL/duplicate-label link checks, color contrast, and the fixed five-item keyboard checklist. The contrast checker accepts `#RGB`, `#RRGGBB`, and `rgb(r, g, b)`. Duplicate link labels are reported when the same visible label points to different destinations. Images explicitly hidden from assistive technology or marked presentational are not reported as missing alt text.

## Run locally

From this directory:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python manage.py migrate
python manage.py runserver
```

Open http://127.0.0.1:8000. Register an account to create the sample pages.

The app uses SQLite at `db.sqlite3`. Set a new `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=false`, and `DJANGO_ALLOWED_HOSTS` before any non-local deployment. The local development secret is not suitable for deployment.

## Design document mapping

The proposed `AuditedPage` and `AuditSession` roles are implemented by the CMS-oriented `CmsPage` and `AuditRun` models. Audit runs store their source type, sanitized HTML snapshot, elapsed time, total findings, and normalized `Finding`, `ContrastResult`, and `ChecklistResponse` rows.

The browser UI is a single-page app, so the design's page flows use JSON endpoints rather than separate Django-rendered audit pages:

| Design flow | Implemented endpoint |
|---|---|
| Dashboard | `GET /api/dashboard` |
| New URL or HTML audit | `POST /api/audit` |
| Live editor preview (not persisted) | `POST /api/audit/preview` |
| Apply a supported finding fix | `POST /api/findings/<id>/apply-fix` |
| Audit report | `GET /api/audits/<id>` |
| Page audit history | `GET /api/pages/<page-id>/audits` |
| Standalone contrast check | `POST /api/contrast` |
| CSV report | `GET /api/audits/<id>/export.csv` |

## Tests, coverage, and lint

```powershell
python manage.py test
python -m coverage run manage.py test
python -m coverage report
ruff check .
```

CI runs the Django tests, checks the reusable audit core against an 85% coverage threshold, and runs Ruff on pushes and pull requests.

## axe-core comparison

The reproducible benchmark uses 30 deterministic synthetic page fixtures. It compares only the directly overlapping missing-image-alt and unnamed-link checks; heuristic checks such as generic alt/link text are not equivalent to axe-core violations.

```powershell
npm ci
npx playwright install chromium
npm run benchmark:axe
```

The runner starts Django, registers and removes a temporary editor account, runs both scanners against every fixture, and writes [axe-comparison-results.json](./benchmarks/axe-comparison-results.json). The checked-in run reported 1.00 precision, recall, and agreement for both mapped checks (30 cases each). These are fixture-set results, not estimates of accuracy on production websites. CI runs the benchmark and uploads its JSON result as an artifact.

## Limitations

The tool does not certify WCAG conformance. It cannot determine whether alt text is meaningful or whether a link is clear in context. Automated heading and generic-link findings are potential issues. Apply-to-page fixes require human-supplied replacement text when meaning cannot be inferred; the editor should rerun the audit after any content change. Keyboard usability requires manual testing with a keyboard and, where appropriate, assistive technology. URL audits fetch public HTML only and do not execute JavaScript-rendered content. The axe-core benchmark is limited to 30 synthetic pages and two mapped rule pairs; broader real-site validation remains necessary.

## References

- [WCAG 2.2](https://www.w3.org/TR/WCAG22/)
- [WAI Images Tutorial](https://www.w3.org/WAI/tutorials/images/)
- [WAI Headings Tutorial](https://www.w3.org/WAI/tutorials/page-structure/headings/)
- [Link Purpose in Context](https://www.w3.org/WAI/WCAG22/Understanding/link-purpose-in-context.html)
- [Contrast (Minimum)](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html)
- [Keyboard Interface Practices](https://www.w3.org/WAI/ARIA/apg/practices/keyboard-interface/)
- [Django documentation](https://docs.djangoproject.com/)
- [Wagtail documentation](https://docs.wagtail.org/)
