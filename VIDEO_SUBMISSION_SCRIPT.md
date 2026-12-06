# 1st Month Video Submission Script

Target duration: 8-12 minutes.

## 1. Introduction

"My project is AccessCMS, a Django-backed mini content-management system with an
in-editor accessibility audit tool. It helps editors find and correct common
accessibility issues before publishing web pages."

## 2. Open the Repository and Clone

Show the GitHub repository page. Explain the project structure, then demonstrate:

```powershell
git clone <repository-url>
cd <repository-folder>
code .
```

Explain that the repository contains the Django backend, reusable `a11y_core`
package, browser UI, tests, benchmark, CI workflow, and documentation.

## 3. Set Up Locally

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python manage.py migrate
python manage.py runserver
```

Open `http://127.0.0.1:8000`. Explain that SQLite is used locally and that a new
editor account can be registered from the interface.

## 4. Identify the Issue

"The issue addressed is that editors can publish web pages containing missing
image alternative text, skipped heading levels, unclear links, low text contrast,
and undocumented keyboard-review concerns. These issues can prevent users from
understanding content or navigating the site."

Explain the importance of fixing issues before publication and distinguish
automated findings from checks that require human judgment.

## 5. Explain the Approach

Walk through:

- `a11y_core` for HTML parsing and independent audit rules
- `cms/audit.py` and `cms/services.py` for stored audit behavior
- `cms/models.py` for audit history and findings
- `cms/views.py` for JSON endpoints
- `index.html`, `app.js`, and `styles.css` for the editor interface

Explain that the project uses Django sessions, server-side CSRF protection,
HTML sanitization, public-URL SSRF checks, bounded input, and per-user page access.

## 6. Demonstrate Implementation

Show the audit flow and relevant code. Demonstrate a supported fix and explain
why text fixes require editor-supplied content where meaning cannot be inferred.

In the UI:

1. Register or sign in.
2. Create or edit a page.
3. Add an image without alt text and a vague link.
4. Run or wait for the live audit.
5. Apply an available fix.
6. Run the audit again.
7. Check a low-contrast and an accessible color pair.
8. Complete the keyboard checklist.

## 7. Test the Changes

```powershell
python manage.py test
ruff check .
python -m coverage run manage.py test
python -m coverage report
npm run benchmark:axe
```

Explain that 31 Django tests cover the application and that the reusable audit
core also has a CI coverage threshold of 85%. Show the axe benchmark JSON result
and clarify that it is limited to 30 synthetic fixtures.

## 8. Show the Final Result

Run the app and show:

- Dashboard
- Page editor
- Audit findings
- Applied fix
- Contrast result
- Audit history
- Published public page

## 9. Summarize the Contribution

"My contribution is a working Django CMS prototype that detects, explains,
stores, exports, and where safe helps apply accessibility fixes. It improves
the publishing workflow because accessibility findings are visible while editing,
results are retained for review, and publishing can be gated."
