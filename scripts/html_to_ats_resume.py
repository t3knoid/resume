import argparse
from bs4 import BeautifulSoup, NavigableString
import os
import re

DEFAULT_INPUT = "index.html"
DEFAULT_OUTPUT = "resume_ats.html"

ATS_CSS = """
@page { size: Letter; margin: 0.6in 0.7in; }
body { font-family: Arial, Helvetica, sans-serif; font-size: 10.5pt; line-height: 1.3; color: #000; }
h1 { font-size: 18pt; margin: 0 0 2pt; }
h2 { font-size: 12pt; text-transform: uppercase; border-bottom: 1px solid #000; margin: 12pt 0 4pt; }
h3 { font-size: 11pt; margin: 8pt 0 0; }
/* Hanging indent of about one character on body text. SmartRecruiters re-wraps the text, joins
   the wrapped lines with nothing between them, and turns a line's indent into spaces. With
   no indent, words at each wrap merge ("innetwork"); a wide one leaves gaps ("in   network").
   About one character of indent gives one space, and lines bullet text up after the bullet. */
p, li { padding-left: 6.5pt; text-indent: -6.5pt; }
p { margin: 0 0 2pt; }
ul { margin: 2pt 0 4pt; padding-left: 0; list-style: none; }
/* Inline bullet (not a list marker) so text extraction keeps it beside its item;
   one ordinary space after it, not non-breaking spaces that importers widen */
li { margin-bottom: 2pt; }
li::before { content: "\\2022\\0020"; }
/* Hyphenated words never break across lines: with the indent above, a wrap after a hyphen
   would come back from SmartRecruiters as "version- controlled" */
.nw { white-space: nowrap; }
a { color: #000; text-decoration: none; }
"""

def clean_text(text):
    return re.sub(r"\s+", " ", text.strip())


def as_sentence(text):
    """End text with sentence punctuation, so importers that join paragraphs keep them apart."""
    return text if not text or text[-1] in ".!?" else text + "."


# Full state names for the ATS resume: SmartRecruiters fills the city from "Purchase, NY"
# but drops a two-letter state code. index.html keeps the short form.
US_STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois",
    "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon",
    "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia",
    "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}


def expand_state(location):
    """'Purchase, NY' -> 'Purchase, New York'; anything else is returned unchanged."""
    city, sep, state = location.rpartition(", ")
    return f"{city}, {US_STATES[state]}" if sep and state in US_STATES else location


HYPHENATED = re.compile(r"\S*\w-\w\S*")


def fill(soup, tag, text):
    """Set tag's text, wrapping hyphenated words in a no-wrap span (see .nw in ATS_CSS)."""
    pos = 0
    for m in HYPHENATED.finditer(text):
        if m.start() > pos:
            tag.append(NavigableString(text[pos:m.start()]))
        span = soup.new_tag("span", attrs={"class": "nw"})
        span.string = m.group()
        tag.append(span)
        pos = m.end()
    if pos < len(text):
        tag.append(NavigableString(text[pos:]))


def extract_list_items(section):
    items = []
    for li in section.find_all("li"):
        items.append(clean_text(li.get_text()))
    return items


def parse_args():
    parser = argparse.ArgumentParser(description="Generate ATS-friendly resume HTML.", add_help=True)
    parser.add_argument(
        "-i",
        "--input",
        default=DEFAULT_INPUT,
        help=f"Input HTML file (default: {DEFAULT_INPUT})",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=DEFAULT_OUTPUT,
        help=f"Output HTML file (default: {DEFAULT_OUTPUT})",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    INPUT_FILE = args.input
    OUTPUT_FILE = args.output

    with open(INPUT_FILE, "r", encoding="utf-8") as f:
        soup = BeautifulSoup(f, "html.parser")

    ats = BeautifulSoup("<!DOCTYPE html><html><head></head><body></body></html>", "html.parser")

    name = soup.select_one(".name")
    title_role = soup.select_one(".title")

    # ----- HEAD -----
    head = ats.head
    head.append(ats.new_tag("meta", charset="utf-8"))
    title = ats.new_tag("title")
    # Document title comes from the page headline so it never goes stale
    # (ASCII separator: the title becomes PDF metadata, where some readers mangle an en dash)
    title.string = f"{clean_text(name.get_text())} | {clean_text(title_role.get_text())}"
    head.append(title)
    head.append(ats.new_tag("meta", attrs={"name": "author", "content": clean_text(name.get_text())}))
    # Minimal typography only: single column, no layout, so parsers read it in order
    style = ats.new_tag("style")
    style.string = ATS_CSS
    head.append(style)

    # ----- BODY -----
    body = ats.body

    # ----- HEADER / CONTACT -----
    header = ats.new_tag("header")
    # Contact details aren't in the public index.html; take them from the environment.
    email = os.environ.get("RESUME_EMAIL", "").strip()
    phone = os.environ.get("RESUME_PHONE", "").strip()
    links = soup.select(".contact-info .url a")

    h1 = ats.new_tag("h1")
    h1.string = clean_text(name.get_text())
    header.append(h1)

    p = ats.new_tag("p")

    # Add role
    p.append(NavigableString(clean_text(title_role.get_text())))
    p.append(ats.new_tag("br"))

    # Add email/phone when provided
    if email:
        p.append(NavigableString(f"Email: {email}"))
        p.append(ats.new_tag("br"))
    if phone:
        p.append(NavigableString(f"Phone: {phone}"))
        p.append(ats.new_tag("br"))

    # Add each profile link (LinkedIn, GitHub, portfolio) as a full, clickable URL
    for i, link in enumerate(links):
        if i:
            p.append(NavigableString(" | "))
        a_tag = ats.new_tag("a", href=link['href'])
        a_tag.string = link['href']
        p.append(a_tag)
    header.append(p)
    body.append(header)

    # ----- PROFESSIONAL SUMMARY -----
    summary_section = soup.select_one("#resume-summary .summary")
    if summary_section:
        sec = ats.new_tag("section")
        h2 = ats.new_tag("h2")
        h2.string = "Professional Summary"
        sec.append(h2)

        p = ats.new_tag("p")
        fill(ats, p, clean_text(summary_section.get_text()))
        sec.append(p)
        body.append(sec)

    # ----- WORK EXPERIENCE -----
    work_section = ats.new_tag("section")
    h2 = ats.new_tag("h2")
    h2.string = "Work Experience"
    work_section.append(h2)

    for item in soup.select(".resume-item"):
        position = item.select_one(".resume-position")
        dates = item.select(".resume-date-worked")
        company = item.select_one(".resume-company")
        location = item.select_one(".resume-company-location")
        desc = item.select_one(".resume-company-description")
        responsibilities = item.select_one(".resume-responsibilities")

        if not position:
            continue

        h3 = ats.new_tag("h3")
        h3.string = clean_text(position.get_text())
        work_section.append(h3)

        # Title, then company/location/dates: the order ATS parsers expect
        p = ats.new_tag("p")
        meta = []
        if company:
            meta.append(clean_text(company.get_text()))
        if location:
            meta.append(expand_state(clean_text(location.get_text())))
        if dates:
            # Start and end dates, e.g. "Jul 2022 – Aug 2024"
            meta.append(" – ".join(clean_text(d.get_text()) for d in dates))
        p.string = " | ".join(meta)
        work_section.append(p)

        # Official title and company description share one paragraph, each a full sentence:
        # SmartRecruiters joins separate paragraphs with no space ("EngineerTCDI is ...")
        official = item.select_one(".resume-official-title")
        about = [as_sentence(clean_text(el.get_text())) for el in (official, desc) if el]
        if about:
            d = ats.new_tag("p")
            fill(ats, d, " ".join(about))
            work_section.append(d)

        if responsibilities:
            ul = ats.new_tag("ul")
            for li in extract_list_items(responsibilities):
                li_tag = ats.new_tag("li")
                fill(ats, li_tag, li)
                ul.append(li_tag)
            work_section.append(ul)

    body.append(work_section)

    # ----- CORE SKILLS -----
    skills_section = soup.select_one("#core-skills")
    if skills_section:
        sec = ats.new_tag("section")
        h2 = ats.new_tag("h2")
        h2.string = "Core Skills"
        sec.append(h2)

        ul = ats.new_tag("ul")
        for li in extract_list_items(skills_section):
            li_tag = ats.new_tag("li")
            fill(ats, li_tag, li)
            ul.append(li_tag)
        sec.append(ul)
        body.append(sec)

    # ----- HOME LAB -----
    homelab_section = soup.select_one("#homelab")
    if homelab_section:
        sec = ats.new_tag("section")
        h2 = ats.new_tag("h2")
        h2.string = clean_text(homelab_section.h2.get_text())
        sec.append(h2)

        doc_link = homelab_section.select_one(".section-link a")
        if doc_link:
            p = ats.new_tag("p")
            p.append(NavigableString("Documentation: "))
            a_tag = ats.new_tag("a", href=doc_link['href'])
            a_tag.string = doc_link['href']
            p.append(a_tag)
            sec.append(p)

        ul = ats.new_tag("ul")
        for li in extract_list_items(homelab_section):
            li_tag = ats.new_tag("li")
            fill(ats, li_tag, li)
            ul.append(li_tag)
        sec.append(ul)
        body.append(sec)

    # ----- EDUCATION -----
    education_section = soup.select_one("#education")
    if education_section:
        sec = ats.new_tag("section")
        h2 = ats.new_tag("h2")
        h2.string = "Education"
        sec.append(h2)

        # Only the entries, not the section's own "Education" heading
        for entry in education_section.find_all("p"):
            degree = entry.select_one(".resume-degree")
            major = entry.select_one(".resume-major")
            school = entry.select_one(".resume-school")
            if degree and school:
                # "Degree, Major" then the school on its own line. SmartRecruiters reads
                # "Bachelor of Science in Computer Engineering" as one Major, leaving Degree blank.
                lines = [", ".join(clean_text(el.get_text()) for el in (degree, major) if el),
                         clean_text(school.get_text())]
            else:
                lines = [clean_text(entry.get_text())]
            for line in lines:
                p = ats.new_tag("p")
                p.string = line
                sec.append(p)
        body.append(sec)

    # ----- WRITE OUTPUT -----
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        # Not prettify(): it pads text with whitespace that ends up in the PDF title metadata
        f.write(str(ats))

    print(f"ATS-friendly resume generated: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
