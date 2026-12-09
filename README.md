# Resume Website

This repository contains the source for my résumé website, built with clean, semantic HTML/CSS and published through GitHub Pages. It also includes tooling to generate an ATS-friendly **PDF** and **Word (DOCX)** résumé, with automated upload to Azure Blob Storage for hosting.

- **Live résumé:** https://resume.refol.us  
- **PDF and Word versions:** use the **download PDF** / **download Word** links in the footer of the live résumé.

> The PDF URL is deliberately not linked here. The PDF contains contact details, and any public link to it (including this README) lets search engines find and index it. See [Keeping the PDF out of search engines](#keeping-the-pdf-out-of-search-engines).

The HTML served on the website (`index.html`) is already ATS‑friendly and designed for reliable parsing by applicant‑tracking systems.

---

## Repository Requirements

Use this section as the single source of truth for local prerequisites.

### Required

- **Git** (for clone/commit workflows and hooks)
- **Node.js** (includes `npm` and usually `npx`)
  - Used for HTML validation (`html-validate`) and Lighthouse CLI
- **Python 3** (for PDF/DOCX/ATS tooling scripts)
- **Python dependencies** from `requirements.txt`

### Optional (feature-specific)

- **Google Chrome/Chromium** for Lighthouse audits (`--chrome-flags="--headless"`)
- **Azure Blob Storage credentials** for upload workflows:
  - `AZURE_STORAGE_CONNECTION_STRING`
  - `AZURE_STORAGE_CONTAINER` (default `$web`)
  - `RESUME_PDF_TOKEN` (optional; secret token added to PDF file names)
  - `RESUME_EMAIL`, `RESUME_PHONE` (contact details added to the PDF only)

### Quick verification

```bash
git --version
node -v
npm -v
npx -v || npm exec --yes html-validate --version
python3 --version
python3 -m pip install -r requirements.txt
```

---

## Resume HTML Structure

The résumé is written using semantic HTML to ensure clarity, accessibility, and ATS compatibility. Each work experience entry follows a consistent structure that includes:

- A role title  
- Company, location, and dates  
- A short company description  
- A list of responsibilities  

Example:

```html
<article class="resume-item" id="tcdi">
  <header>
    <h4 class="resume-position">Technical Applications Engineer</h4>
    <div class="resume-meta">
      <div>
        <span class="resume-company"><a href="https://tcdi.example/" target="_blank" rel="noopener">Technology Concepts &amp; Design, Inc.</a></span>
        | <span class="resume-company-location">Purchase, NY</span>
        | <time class="resume-date-worked" datetime="2022-07">Jul 2022</time> – <time class="resume-date-worked" datetime="2024-08">Aug 2024</time>
      </div>
      <div class="resume-company-description">TCDI is a legal services and cybersecurity solutions company.</div>
    </div>
  </header>
  <div class="resume-responsibilities">
    <ul>
      <li><strong>Developed Ansible scripts</strong> to automate management of network inventories and deployments.</li>
      <li><strong>Maintained monitoring tools</strong> across hybrid environments (Windows, Linux).</li>
      <li><strong>Collaborated with cross-functional teams</strong> to deliver secure infrastructure.</li>
    </ul>
  </div>
</article>
```

### Stylesheets

- **Screen layout:** `assets/css/style.css`  
- **Print layout:** `assets/css/print.css` (browser printing of the page; also used by `htmtopdf.py` when rendering `index.html` without `--pdf-source`)
- **ATS PDF layout:** inline in `scripts/html_to_ats_resume.py` (`ATS_CSS`)

### Download link obfuscation

- **Why:** The footer download links in [index.html](index.html) (`download-resume` for the PDF, `download-resume-docx` for Word) are obfuscated so the direct blob URL doesn't appear in the markup, where crawlers could follow it.
- **How it works:** Each link uses a `data-resume` attribute containing the base64-encoded URL, and a small inline JS decoder (it handles every `a[data-resume]`) decodes it on click and navigates to the file. The code is in `index.html` near the footer and before `</body>`.
- **Updated automatically:** `htmtopdf.py` rewrites both `data-resume` values to point at the current "latest" PDF and DOCX names (which include `RESUME_PDF_TOKEN` when set), keeping the existing base URL. The workflow commits the change.
- **Generate/update encoded value manually:**

```bash
printf %s 'https://url/to/resume.pdf' | base64
```

- **To apply:** put the base64 string into the `data-resume` attribute (e.g. `data-resume="<base64>"`) and ensure the decoder script is present. Example link markup used here:

```html
<a href="#" id="download-resume" data-resume="<base64>">download PDF</a>
| <a href="#" id="download-resume-docx" data-resume="<base64>">download Word</a>
```

- **To revert:** replace the anchor with a direct `href` to the PDF or remove the decoder script.
- **Note:** This is light obfuscation for presentation purposes only — it is not a security mechanism. For stronger concealment or analytics, consider a shortlink, server-side redirect, or signed URL workflow.

---

## PDF & DOCX Generation & Upload

The downloadable PDF and Word files are the **ATS-friendly résumé**: `html_to_ats_resume.py` builds `resume_ats.html` from `index.html`, `html_to_docx.py` converts that to `resume_ats.docx`, and `htmtopdf.py --pdf-source resume_ats.html --docx resume_ats.docx` renders the PDF and uploads both to Azure Blob Storage. No PDF of the styled page is produced. `htmtopdf.py` still updates `index.html` (last-updated date, download link).

- **Renderer:** WeasyPrint (modern CSS → PDF)  
- **Hosting:** Azure Blob Storage static website (`$web` container)
- **DOCX builder:** python-docx (see [ATS-Friendly Word Resume](#ats-friendly-word-resume))
- **Download behavior:** files are uploaded with `Content-Disposition: attachment; filename="Frank_Refol_Resume.pdf"` (or `.docx`), so browsers save the file (with a clean name) instead of opening it inline.
- **robots.txt:** each upload also writes a `robots.txt` (`Disallow: /`) to the root of the static website so crawlers skip the résumé files.
- **Contact details (PDF only):** email and phone are **not** in `index.html`. Both scripts read them from `RESUME_EMAIL` and `RESUME_PHONE`: `html_to_ats_resume.py` writes them into `resume_ats.html` (git-ignored, never deployed), and `htmtopdf.py` without `--pdf-source` adds them to an in-memory copy of `index.html`. The DOCX inherits them from `resume_ats.html`. `index.html` on disk never gets them. If either variable is missing, the PDF and DOCX omit that field.

### File names

| File | Without token | With `RESUME_PDF_TOKEN` |
| ---- | ------------- | ----------------------- |
| Dated | `Frank_Refol_Resume_YYYYMMDD.pdf` | `Frank_Refol_Resume_YYYYMMDD_<token>.pdf` |
| Latest | `Frank_Refol_Resume_latest.pdf` | `Frank_Refol_Resume_latest_<token>.pdf` |

With `--docx`, the Word résumé gets the same names with a `.docx` extension.

### CLI options

| Option             | Description                                                      |
| ------------------ | ---------------------------------------------------------------- |
| `--no-upload`      | Skip Azure upload (local testing)                                |
| `--html <path>`    | Page whose last-updated date and download link are updated (default: `index.html`) |
| `--pdf-source <path>` | HTML to render as the PDF, as-is (e.g. `resume_ats.html`); default renders `--html` with contact details added |
| `--docx <path>`    | Word résumé to publish with the PDF (e.g. `resume_ats.docx`): copied to the dated/latest names, uploaded, and linked from `download-resume-docx` |
| `--out <file>`     | Output filename (default: see [File names](#file-names); token not applied) |
| `--suffix <value>` | Add a filename suffix (e.g., `ats`)                              |

### Environment variables

- `SKIP_UPLOAD=1` — same as `--no-upload`  
- `AZURE_STORAGE_CONNECTION_STRING` — required for uploads  
- `AZURE_STORAGE_CONTAINER` — target container (default `$web`)  
- `RESUME_PDF_TOKEN` — optional secret token added to PDF file names so their URLs can't be guessed  
- `RESUME_EMAIL` — email address shown in the PDF (not on the website)  
- `RESUME_PHONE` — phone number shown in the PDF (not on the website)  

### Recommended local workflow

```powershell
$env:VENV=.venv
python -m venv $env:VENV
& $env:VENV\Scripts\Activate.ps1
pip install -r requirements.txt

python scripts/html_to_ats_resume.py
python scripts/html_to_docx.py
python scripts/htmtopdf.py --pdf-source resume_ats.html --docx resume_ats.docx --no-upload
```

- WeasyPrint needs the GTK runtime on Windows
- `htmtopdf.py` updates `index.html` (last-updated date, download link); revert it if you don't want those changes committed
- Confirm the timestamped PDF and DOCX output  
- Remove `--no-upload` to test Azure upload  

---

## Azure Setup

1. **Retrieve credentials**  
   Azure Portal → Storage Account → Access Keys → Show Keys  
   Container: `$web`

2. **Set environment variables**

**Linux/macOS:**

```bash
export AZURE_STORAGE_CONNECTION_STRING='your_connection_string_here'
export AZURE_STORAGE_CONTAINER='$web'
```

**Windows PowerShell:**

```powershell
$env:AZURE_STORAGE_CONNECTION_STRING='your_connection_string_here'
$env:AZURE_STORAGE_CONTAINER="$web"
```

3. **Generate and upload**

```bash
python3 scripts/html_to_ats_resume.py
python3 scripts/html_to_docx.py
python3 scripts/htmtopdf.py --pdf-source resume_ats.html --docx resume_ats.docx
```

- Produces timestamped and "latest" PDFs and DOCX files of the ATS résumé  
- Updates the footer "last updated" date and the download links in `index.html`  
- Uploads the PDFs, DOCX files and `robots.txt` to Azure Blob Storage  

4. **Make the `$web` container private** (recommended)  
   Azure Portal → Storage Account → Containers → `$web` → Change access level → **Private**.  
   The static website endpoint (`*.web.core.windows.net`) keeps serving files, but the blob endpoint (`*.blob.core.windows.net/$web/...`) stops doing so. That matters because the `robots.txt` above covers only the static website host.

---

## GitHub Actions Workflow

The automated workflow:

- Runs on push to `main` or manual dispatch  
- Builds `resume_ats.html` from `index.html`, and `resume_ats.docx` from that  
- Renders timestamped and “latest” PDFs and DOCX files (the download links point at “latest”)  
- Uploads them, plus `robots.txt`, to Azure Blob Storage  
- Commits the updated `index.html` (last-updated date, download links)  
- Deploys the site to GitHub Pages  

It runs as two jobs: `build` does everything above up to uploading the Pages artifact, and `deploy` (`needs: build`) publishes it. Deploying in a separate job avoids an intermittent `deploy-pages` failure ("No artifacts named github-pages were found") when the artifact is uploaded in the same job. `static.yml`, a manual redeploy without regenerating the résumés, uses the same two-job layout.

Required secrets:

- `AZURE_STORAGE_CONNECTION_STRING`  
- `AZURE_STORAGE_CONTAINER`  
- `RESUME_PDF_TOKEN` (recommended; without it the PDF names are predictable)
- `RESUME_EMAIL` and `RESUME_PHONE` (without them the PDF and DOCX have no email/phone)

Pipeline flow:

```
index.html → html_to_ats_resume.py → resume_ats.html → html_to_docx.py → resume_ats.docx
resume_ats.html + resume_ats.docx → htmtopdf.py --pdf-source --docx
    → timestamped + latest ATS PDFs and DOCX files → Azure Blob Storage
    → updated index.html → commit → GitHub Pages
```

---

## Keeping the PDF out of search engines

These measures cover the DOCX the same way: it shares the PDF's token, host and `robots.txt`.

The PDF contains contact details (email, phone) that aren't on the web page or in this repository; they come from GitHub secrets at build time. So the PDF should not be indexed. Several layers keep it out:

1. **Unguessable names:** `RESUME_PDF_TOKEN` is added to the file names.
2. **No public links:** the site link is base64-obfuscated, and the URL is not linked from this README.
3. **robots.txt on the PDF host:** uploaded to the static website root on every run. (The `robots.txt` in this repo applies only to the GitHub Pages domain, not to Azure.)
4. **Private `$web` container:** closes the blob endpoint, which robots.txt can't cover (see [Azure Setup](#azure-setup)).

`Content-Disposition: attachment` only affects browsers. It does **not** stop indexing.

### Removing a PDF that is already indexed

1. Generate a token (`python -c "import secrets; print(secrets.token_hex(8))"`) and save it as the `RESUME_PDF_TOKEN` repository secret (Settings → Secrets and variables → Actions).
2. Delete the old, predictable blobs **before** pushing, because the pattern would also match the new files:

   ```bash
   az storage blob delete-batch --source '$web' --pattern 'Frank_Refol_Resume_*' \
     --connection-string "$AZURE_STORAGE_CONNECTION_STRING" --dryrun   # drop --dryrun to delete
   ```

3. Push to `main` so the workflow uploads the new PDFs and updates the link.
4. Once the old URL returns 404, submit it to Google's [Remove Outdated Content](https://search.google.com/search-console/remove-outdated-content) tool.

To rotate the token later, change the secret, delete the old tokened blobs, and push.

---

## Evaluating the Resume Page

Use **Google Lighthouse** to audit performance, accessibility, best practices, and SEO.
See [Repository Requirements](#repository-requirements) for prerequisites.

### Running a Local audit

Execute the following in a terminal to start a web server serving up the Resume website.

```bash
python -m http.server 8000
```

In a separate terminal, execute lighthouse.

```bash
npx -y lighthouse http://localhost:8000/index.html \
  --only-categories=performance,accessibility,best-practices,seo \
  --output html \
  --output-path lighthouse-report.html \
  --chrome-flags="--headless"
```

Open `lighthouse-report.html` to review results.

## Pre-Commit Checks

This repository includes a native Git pre-commit hook at `.githooks/pre-commit` that blocks a commit when:

- the staged `index.html` fails `html-validate`, or
- a staged `.py` file has a Python syntax error.

The hook checks the **staged** version of each file (what will actually be committed), not the working tree. It is not enabled until you set `core.hooksPath` (below), once per clone. To skip it once, use `git commit --no-verify` (not recommended).

The GitHub Actions workflow runs the same `html-validate` check on the regenerated `index.html` before committing and deploying it, so errors can't reach the live site even if the hook was skipped.

See [Repository Requirements](#repository-requirements) for prerequisites (Node.js for HTML validation, Python for the syntax check).

Setup:

```bash
git config core.hooksPath .githooks
chmod +x .githooks/pre-commit
```

Windows (PowerShell):

```powershell
git config core.hooksPath .githooks
```

If you use Git Bash on Windows, you can also run:

```bash
chmod +x .githooks/pre-commit
```

Run the HTML validation manually:

```bash
npx --yes html-validate index.html
```

If `npx` is unavailable in your environment, use:

```bash
npm exec --yes html-validate index.html
```

---

## ATS‑Friendly Resume

The downloadable PDF is built from a plain, ATS-friendly version of the résumé so applicant tracking systems parse it reliably.

### What the ATS generator does

The script `scripts/html_to_ats_resume.py` generates a simplified HTML version by:

- Extracting contact info, summary, work experience (title, then company | location | dates, then official title), skills, home lab, and education (email and phone come from `RESUME_EMAIL` / `RESUME_PHONE`, since they aren't in `index.html`)  
- Converting nested layout elements into plain headings, paragraphs, and lists in a single column  
- Adding minimal typography only, with bullets drawn inline so text extraction keeps them beside their items

The workflow renders it to the PDF behind the site's download link; the web page itself still uses `index.html`. `resume_ats.html` contains your contact details, so it is git-ignored and excluded from the GitHub Pages deploy. Don't commit it.

### Manual usage

```bash
python scripts/html_to_ats_resume.py -i index.html -o resume_ats.html
```

- `-i` input HTML (default: `index.html`)  
- `-o` output HTML (default: `resume_ats.html`)  

---

## ATS-Friendly Word Resume

Many applicant tracking systems, SmartRecruiters among them, parse a Word file more reliably than a PDF, and some applications ask for one. `scripts/html_to_docx.py` converts `resume_ats.html` into `resume_ats.docx`, so it carries exactly the same content as the PDF. It follows the conventions these parsers handle best:

- **One column of plain paragraphs:** no tables, text boxes, columns, images, or shapes
- **Contact details in the body**, one per line, never in Word headers/footers (which many parsers skip)
- **Built-in Word styles** for structure: `Heading 1` for sections, `Heading 2` for job titles
- **Import-safe bullets and paragraphs** (applies to the PDF too). SmartRecruiters re-wraps each job's description, joins the wrapped lines with nothing between them, and turns each line's indent into spaces. Earlier versions came through as `*      Automated … in   network` (wide indent) and then `innetworkinventory` (no indent), with separate paragraphs glued together (`EngineerTCDI`). So:
  - Bullets are a typed `•` plus one space, not Word list bullets (which add a tab).
  - Body text has a 6.5pt hanging indent (about one character), so each wrap comes back as exactly one space.
  - In the PDF, hyphenated words never break across lines, so a wrap can't produce `version- controlled`. (The DOCX keeps ordinary hyphens: Word's non-breaking hyphen is not text in the file, and parsers that read the file directly could drop it.)
  - The official title and company description are one paragraph of full sentences.
- **Standard section names:** Professional Summary, Work Experience, Core Skills, Education
- **Plain formatting:** Calibri, black text, US Letter, 0.6"/0.7" margins; section rules are paragraph borders, not drawn lines
- **Full, clickable URLs** for LinkedIn, GitHub, portfolio, and home lab docs
- **Document metadata:** title and author set from the résumé headline

`resume_ats.docx` contains your contact details, so it is git-ignored. Don't commit it.

### Manual usage

```bash
python scripts/html_to_docx.py -i resume_ats.html -o resume_ats.docx
```

- `-i` input HTML (default: `resume_ats.html`)  
- `-o` output DOCX (default: `resume_ats.docx`)  
