from html import parser
import os
import sys
import base64
import posixpath
import copy
import shutil
import argparse
import datetime
from typing import Optional

from azure.storage.blob import BlobServiceClient, ContentSettings
from weasyprint import HTML
from bs4 import BeautifulSoup
from bs4.dammit import EntitySubstitution
from bs4.formatter import HTMLFormatter


def is_github_actions() -> bool:
    return os.environ.get("GITHUB_ACTIONS", "").lower() == "true"


def should_skip_upload(cli_no_upload: bool) -> bool:
    return cli_no_upload or (os.environ.get('SKIP_UPLOAD', '').lower() in ('1', 'true', 'yes'))


def read_html(path: str) -> str:
    with open(path, 'r', encoding='utf-8') as f:
        return f.read()


# Like BeautifulSoup's default ("minimal") output, but void elements are written HTML-style
# (<meta ...>) instead of XHTML-style (<meta .../>), which html-validate rejects (void-style).
HTML5_FORMATTER = HTMLFormatter(entity_substitution=EntitySubstitution.substitute_xml,
                                void_element_close_prefix=None)


def serialize_html(soup: BeautifulSoup) -> str:
    return soup.decode(formatter=HTML5_FORMATTER)


def write_html(path: str, html: str) -> None:
    with open(path, 'w', encoding='utf-8') as f:
        f.write(html)


def parse_html(html: str) -> BeautifulSoup:
    # html5lib parser is HTML5-aware and robust for modern markup
    return BeautifulSoup(html, 'html5lib')


def update_last_updated(soup: BeautifulSoup, now: datetime.datetime) -> bool:
    footer = soup.find(id='footer')
    if not footer:
        return False
    p = footer.find('div', class_='last-updated')
    if not p:
        return False
    new_text = f"Last updated: {now.strftime('%B %d, %Y')}"
    p.string = new_text
    return True


def update_download_link(soup: BeautifulSoup, blob_name: str, link_id: str = 'download-resume') -> bool:
    """Point the obfuscated download link link_id at blob_name, keeping its base URL."""
    link = soup.find(id=link_id)
    if not link or not link.get('data-resume'):
        return False
    current = base64.b64decode(link['data-resume']).decode('utf-8')
    new_url = posixpath.join(posixpath.dirname(current), blob_name)
    if new_url == current:
        return False
    link['data-resume'] = base64.b64encode(new_url.encode('utf-8')).decode('ascii')
    return True


def contact_from_env() -> dict:
    """Private contact details for the PDF, kept out of the public index.html."""
    return {
        'email': os.environ.get('RESUME_EMAIL', '').strip(),
        'phone': os.environ.get('RESUME_PHONE', '').strip(),
    }


def inject_contact(soup: BeautifulSoup, contact: dict) -> BeautifulSoup:
    """Return a copy of soup with email/phone added to the contact block."""
    pdf_soup = copy.copy(soup)
    address = pdf_soup.find('address', class_='contact-info')
    if not address:
        return pdf_soup
    for cls in ('email', 'phone'):
        if contact.get(cls) and not address.find(class_=cls):
            div = pdf_soup.new_tag('div', attrs={'class': cls})
            div.string = contact[cls]
            address.append(div)
    return pdf_soup


def generate_pdf(html_path: str, pdf_path: str, html_string: Optional[str] = None) -> None:
    if html_string is None:
        HTML(html_path).write_pdf(pdf_path)
    else:
        # base_url keeps relative links (assets/css/print.css) resolving as they would from the file
        base_url = os.path.dirname(os.path.abspath(html_path)) + os.sep
        HTML(string=html_string, base_url=base_url).write_pdf(pdf_path)


# Served at the root of the Azure static website so crawlers skip the PDFs.
AZURE_ROBOTS_TXT = "User-agent: *\nDisallow: /\n"


PDF_CONTENT_TYPE = 'application/pdf'
DOCX_CONTENT_TYPE = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'


def download_content_settings(content_type: str, download_name: str) -> ContentSettings:
    # Make browsers save the file (with a clean name) instead of opening it inline.
    return ContentSettings(content_type=content_type,
                           content_disposition=f'attachment; filename="{download_name}"')


def upload_to_azure(connection_string: str, container_name: str, files: list) -> None:
    """Upload robots.txt plus each (local_path, blob_name, content_type, download_name) in files."""
    blob_service_client = BlobServiceClient.from_connection_string(connection_string)
    container_client = blob_service_client.get_container_client(container_name)
    # robots.txt must live on the same host as the resumes for crawlers to honor it
    container_client.upload_blob(name='robots.txt', data=AZURE_ROBOTS_TXT.encode('utf-8'), overwrite=True,
                                 content_settings=ContentSettings(content_type='text/plain'))
    for local_path, blob_name, content_type, download_name in files:
        with open(local_path, 'rb') as data:
            container_client.upload_blob(name=blob_name, data=data, overwrite=True,
                                         content_settings=download_content_settings(content_type, download_name))
        print(f"Uploaded {local_path} as {blob_name} to container {container_name}")


def write_github_outputs(outputs: dict) -> None:
    gha_out = os.environ.get('GITHUB_OUTPUT')
    if gha_out:
        with open(gha_out, 'a') as gh:
            for key, value in outputs.items():
                gh.write(f"{key}={value}\n")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description='Generate resume PDF and optionally upload to Azure blob',add_help=True)

    parser.add_argument(
        '--no-upload', 
        action='store_true', 
        help='Skip uploading the PDF to Azure')
    parser.add_argument(
        '--html', 
        default='index.html', 
        help='HTML file to convert')
    parser.add_argument(
        '--pdf-source',
        default=None,
        help='HTML file to render as the PDF, used as-is (e.g. resume_ats.html). '
             'Default: render --html with contact details injected')
    parser.add_argument(
        '--docx',
        default=None,
        help='Word resume to publish next to the PDF (e.g. resume_ats.docx, from html_to_docx.py)')
    parser.add_argument(
        '--out', default=None,
        help='Output PDF filename (optional)')
    parser.add_argument(
        '--suffix', 
        default='Resume', 
        help="Suffix for generated filename (default: 'Resume')")
   
    return parser.parse_args(argv)

def main(argv: Optional[list] = None) -> int:
    args = parse_args(argv)

    now = datetime.datetime.now()
    date_string = now.strftime('%Y%m%d')
    html_file = args.html
    suffix = args.suffix or 'Resume'

    # build filename: Frank_Refol_{suffix}_{date_string}.pdf
    def ensure_pdf_extension(name: str) -> str:
        base, ext = os.path.splitext(name)
        return name if ext.lower() == '.pdf' else f"{name}.pdf"

    # A secret token in the blob names keeps the PDF URLs unguessable.
    # Set RESUME_PDF_TOKEN (a GitHub secret) to enable it.
    token = os.environ.get('RESUME_PDF_TOKEN', '').strip()
    token_part = f"_{token}" if token else ''
    download_name = f"Frank_Refol_{suffix}.pdf"

    if args.out:
        # ensure user-provided name has .pdf extension
        resume_pdf_file = ensure_pdf_extension(args.out)
        base = os.path.splitext(os.path.basename(resume_pdf_file))[0]
        latest_pdf_file = f"{base}_latest.pdf"
    else:
        resume_pdf_file = f"Frank_Refol_{suffix}_{date_string}{token_part}.pdf"
        # Use the configured suffix for the "latest" filename as well
        latest_pdf_file = f"Frank_Refol_{suffix}_latest{token_part}.pdf"

    latest_blob_name = os.path.basename(latest_pdf_file)
    upload_latest = True

    # The Word resume gets the same names as the PDF, with a .docx extension
    def as_docx(name: str) -> str:
        return os.path.splitext(name)[0] + '.docx'

    resume_docx_file = as_docx(resume_pdf_file) if args.docx else None
    latest_docx_file = as_docx(latest_pdf_file) if args.docx else None
    docx_download_name = as_docx(download_name)

    try:
        html = read_html(html_file)
        soup = parse_html(html)
        changed = update_last_updated(soup, now)
        if changed:
            print(f'Updated last-updated date in {html_file}')
        else:
            print('No footer/last-updated tag found or updated.')
        if update_download_link(soup, latest_blob_name):
            changed = True
            print(f'Pointed download link at {latest_blob_name}')
        if args.docx and update_download_link(soup, os.path.basename(latest_docx_file), 'download-resume-docx'):
            changed = True
            print(f'Pointed Word download link at {os.path.basename(latest_docx_file)}')
        if changed:
            write_html(html_file, serialize_html(soup))
        # Contact details go only into the PDF; index.html is never written with them.
        contact = contact_from_env()
        missing = [k for k, v in contact.items() if not v]
        if missing:
            print(f"Warning: RESUME_{'/RESUME_'.join(m.upper() for m in missing)} not set; PDF will omit it.")
        if args.pdf_source:
            # A separately generated page (the ATS resume) already carries its contact details
            pdf_path_source = args.pdf_source
            pdf_html = read_html(pdf_path_source)
        else:
            pdf_path_source = html_file
            pdf_html = str(inject_contact(soup, contact))
    except Exception as e:
        print(f'Error updating HTML: {e}')
        return 1

    try:
        generate_pdf(pdf_path_source, resume_pdf_file, pdf_html)
        print(f'Generated PDF: {resume_pdf_file}')
        # Also generate the "latest" PDF the download link points at
        if upload_latest and latest_pdf_file:
            generate_pdf(pdf_path_source, latest_pdf_file, pdf_html)
            print(f'Generated latest PDF: {latest_pdf_file}')
    except Exception as e:
        print(f'Error generating PDF: {e}')
        return 1

    if args.docx:
        try:
            shutil.copyfile(args.docx, resume_docx_file)
            shutil.copyfile(args.docx, latest_docx_file)
            print(f'Prepared DOCX: {resume_docx_file}, {latest_docx_file}')
        except Exception as e:
            print(f'Error preparing DOCX: {e}')
            return 1

    no_upload = should_skip_upload(args.no_upload)
    if no_upload:
        print('Skipping upload (no-upload requested).')
        return 0

    conn = os.environ.get('AZURE_STORAGE_CONNECTION_STRING')
    container = os.environ.get('AZURE_STORAGE_CONTAINER')
    if not conn or not container:
        print('AZURE_STORAGE_CONNECTION_STRING or AZURE_STORAGE_CONTAINER not set; skipping upload.')
        return 0

    files = [(resume_pdf_file, os.path.basename(resume_pdf_file), PDF_CONTENT_TYPE, download_name)]
    outputs = {'dated_pdf': resume_pdf_file}
    if upload_latest:
        files.append((latest_pdf_file, latest_blob_name, PDF_CONTENT_TYPE, download_name))
        outputs['latest_pdf'] = latest_blob_name
    if args.docx:
        files.append((resume_docx_file, os.path.basename(resume_docx_file), DOCX_CONTENT_TYPE, docx_download_name))
        files.append((latest_docx_file, os.path.basename(latest_docx_file), DOCX_CONTENT_TYPE, docx_download_name))
        outputs['dated_docx'] = resume_docx_file
        outputs['latest_docx'] = os.path.basename(latest_docx_file)

    try:
        upload_to_azure(conn, container, files)
        if is_github_actions():
            write_github_outputs(outputs)
        return 0
    except Exception as e:
        print(f'Error uploading resume files: {e}')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())