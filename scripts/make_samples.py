"""Generate the FICTIONAL sample résumés in samples/ as DOCX and PDF.

All people, emails, phone numbers, employers and schools are invented:
emails use example.com, phones use the 555-01xx fictional range, schools are
"Example University" / "Sample Polytechnic", employers are stock fictional
company names (Northwind, Contoso, Fabrikam, Globex, Initech).

Run:  .venv\\Scripts\\python scripts\\make_samples.py
"""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.shared import Pt
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

OUT = Path(__file__).resolve().parent.parent / "samples"

# Each résumé is a list of (kind, text). kinds: name, contact, heading, line, bullet, para
ALEX_RIVERA = [
    ("name", "Alex Rivera"),
    ("contact", "alex.rivera@example.com | (555) 010-0142 | Toronto, ON | alexrivera.example.com"),
    ("heading", "SUMMARY"),
    ("para", "Data analyst with 6 years of experience turning messy operational data into dashboards and "
             "forecasts that drive decisions. Skilled in SQL, Python and Power BI."),
    ("heading", "EXPERIENCE"),
    ("line", "Senior Data Analyst — Northwind Analytics"),
    ("line", "Toronto, ON | Jan 2021 – Present"),
    ("bullet", "Built a demand-forecasting model in Python (scikit-learn) that reduced forecast error by 18% "
               "across 40 product lines."),
    ("bullet", "Automated 12 weekly Excel reports into a Power BI dashboard, saving the finance team about "
               "15 hours per week."),
    ("bullet", "Led a team of 3 analysts to migrate 200+ SQL queries from SQL Server to Snowflake with zero "
               "reporting downtime."),
    ("bullet", "Designed an A/B testing framework used for 25 pricing experiments, lifting average order value by 4.2%."),
    ("line", "Data Analyst — Contoso Retail"),
    ("line", "Toronto, ON | Jun 2018 – Dec 2020"),
    ("bullet", "Developed ETL pipelines in Airflow that processed 2 million transactions per day with 99.9% "
               "on-time delivery."),
    ("bullet", "Created customer segmentation using k-means clustering, increasing email campaign conversion by 11%."),
    ("bullet", "Partnered with 5 regional managers to define KPIs and reduced ad-hoc report requests by 30%."),
    ("line", "Junior Data Analyst — Fabrikam Logistics"),
    ("line", "Mississauga, ON | Jul 2016 – May 2018"),
    ("bullet", "Cleaned and reconciled shipment data for 1,200 daily orders, cutting billing disputes by 22%."),
    ("bullet", "Presented monthly operations metrics to leadership using Tableau."),
    ("heading", "EDUCATION"),
    ("line", "B.Sc. in Statistics — Example University"),
    ("line", "Sep 2012 – Apr 2016"),
    ("heading", "SKILLS"),
    ("line", "Languages: Python, SQL, R"),
    ("line", "Tools: Power BI, Tableau, Excel, Airflow, Git"),
    ("line", "Data: pandas, NumPy, scikit-learn, Snowflake, SQL Server, PostgreSQL"),
    ("line", "Methods: Statistics, Forecasting, A/B Testing, Data Visualization, ETL"),
    ("heading", "PROJECTS"),
    ("line", "Transit Ridership Forecast (personal project)"),
    ("bullet", "Built a time-series model on 5 years of open transit data with a mean absolute percentage error of 7%."),
    ("heading", "CERTIFICATIONS"),
    ("line", "Power BI Data Analyst certification (2022)"),
]

JORDAN_LEE = [
    ("name", "Jordan Lee"),
    ("contact", "jordan.lee@example.com · 555-0199 · Vancouver, BC"),
    ("heading", "About Me"),
    ("para", "I am a hard-working developer who loves to code. My goal is to join a company where I can grow."),
    ("heading", "Work Experience"),
    ("line", "Web Developer, Initech Solutions  03/2021 - Present"),
    ("bullet", "Responsible for maintaining the company website using Javascript and React."),
    ("bullet", "Helped the team with bug fixes and code reviews."),
    ("bullet", "Worked on a REST API in Node.JS for the customer portal that I designed together with the backend "
               "team and the product managers, and which was later extended to support mobile clients and several "
               "internal dashboards used across departments."),
    ("line", "Junior Developer — Globex Corporation"),
    ("line", "Jan 2018 – Jun 2019"),
    ("bullet", "Assisted senior developers with testing."),
    ("bullet", "Wrote scripts in Pyhton to automate data entry."),
    ("bullet", "Used Github for version control."),
    ("heading", "Skills"),
    ("line", "Javascript, React, Node.JS, Pyhton, HTML, CSS, Github, SQL"),
    ("heading", "Projects"),
    ("line", "Personal Blog"),
    ("bullet", "Built a personal blog with Django and deployed it on Heroku."),
]

SAM_PATEL = [
    ("name", "Sam Patel"),
    ("contact", "sam.patel@example.com | +1 555 010 0177 | Calgary, AB | sampatel.example.com"),
    ("heading", "Professional Summary"),
    ("para", "Machine learning engineer with 5 years building and deploying NLP and forecasting models on AWS. "
             "Comfortable owning the full lifecycle from data pipelines to monitoring."),
    ("heading", "Professional Experience"),
    ("line", "Globex Corp | Machine Learning Engineer | 2022 – Present"),
    ("bullet", "Deployed 6 NLP models to production on AWS SageMaker with Docker and Kubernetes, serving 3 million "
               "requests per month."),
    ("bullet", "Reduced model inference latency by 45% by quantizing PyTorch models and adding Redis caching."),
    ("bullet", "Mentored 2 junior engineers and introduced pytest-based model tests, raising test coverage from "
               "35% to 80%."),
    ("bullet", "Collaborated with product managers on roadmap planning."),
    ("line", "Initech | Data Scientist | 2019 – 2021"),
    ("bullet", "Built a churn prediction model with XGBoost that identified 1,500 at-risk accounts and helped "
               "retain $1.2M in annual revenue."),
    ("bullet", "Developed forecasting pipelines in Spark and Airflow, processing 500 GB of data daily."),
    ("bullet", "Utilized Tableau to share insights with stakeholders."),
    ("heading", "Education"),
    ("line", "M.Sc. Computer Science — Sample Polytechnic | 2017 – 2019"),
    ("line", "B.Eng. Software Engineering — Example University | 2013 – 2017"),
    ("heading", "Technical Skills"),
    ("line", "Python, PyTorch, Tensorflow, scikit-learn, NLP, Spark, Airflow, AWS, Docker, Kubernetes, Redis, "
             "PostgreSQL, Git, CI/CD"),
    ("heading", "Projects"),
    ("line", "Open-source text classifier"),
    ("bullet", "Released a text classification library with 300+ GitHub stars and 20 contributors."),
    ("heading", "Certifications"),
    ("line", "AWS Certified Machine Learning – Specialty (2023)"),
]

RESUMES = {"alex_rivera": ALEX_RIVERA, "jordan_lee": JORDAN_LEE, "sam_patel": SAM_PATEL}
# Jordan's DOCX uses typed "- " bullets instead of Word list styles, to exercise that path.
PLAIN_DASH_BULLETS = {"jordan_lee"}


def write_docx(key: str, blocks: list[tuple[str, str]], path: Path) -> None:
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10.5)
    for kind, text in blocks:
        if kind == "name":
            run = doc.add_paragraph().add_run(text)
            run.bold = True
            run.font.size = Pt(18)
        elif kind == "heading":
            run = doc.add_paragraph().add_run(text)
            run.bold = True
            run.font.size = Pt(12)
        elif kind == "bullet":
            if key in PLAIN_DASH_BULLETS:
                doc.add_paragraph(f"- {text}")
            else:
                doc.add_paragraph(text, style="List Bullet")
        else:
            doc.add_paragraph(text)
    doc.core_properties.author = "Fictional sample"
    doc.core_properties.title = f"Fictional sample résumé ({key})"
    doc.save(path)


def _fonts() -> tuple[str, str]:
    """Embed a TrueType font when one is available so the PDF text layer has a
    Unicode map (bullets and dashes extract cleanly). Falls back to Helvetica,
    which still parses thanks to the (cid:N) / U+FFFD handling in extract.py."""
    candidates = [("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
                  ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                   "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")]
    for regular, bold in candidates:
        if Path(regular).exists() and Path(bold).exists():
            pdfmetrics.registerFont(TTFont("SampleSans", regular))
            pdfmetrics.registerFont(TTFont("SampleSans-Bold", bold))
            return "SampleSans", "SampleSans-Bold"
    return "Helvetica", "Helvetica-Bold"


def write_pdf(key: str, blocks: list[tuple[str, str]], path: Path) -> None:
    regular, bold = _fonts()
    styles = {
        "name": ParagraphStyle("name", fontName=bold, fontSize=18, leading=22, spaceAfter=2),
        "contact": ParagraphStyle("contact", fontName=regular, fontSize=9.5, leading=12, spaceAfter=6),
        "heading": ParagraphStyle("heading", fontName=bold, fontSize=11.5, leading=14,
                                  spaceBefore=8, spaceAfter=3),
        "line": ParagraphStyle("line", fontName=regular, fontSize=10, leading=13),
        "para": ParagraphStyle("para", fontName=regular, fontSize=10, leading=13),
        "bullet": ParagraphStyle("bullet", fontName=regular, fontSize=10, leading=13, leftIndent=14,
                                 bulletIndent=4, spaceBefore=1, bulletFontName=regular),
    }
    story = []
    for kind, text in blocks:
        safe = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        if kind == "bullet":
            story.append(Paragraph(safe, styles["bullet"], bulletText="•"))
        else:
            story.append(Paragraph(safe, styles[kind]))
            if kind == "name":
                story.append(Spacer(1, 2))
    doc = SimpleDocTemplate(str(path), pagesize=LETTER, leftMargin=0.8 * inch, rightMargin=0.8 * inch,
                            topMargin=0.7 * inch, bottomMargin=0.7 * inch,
                            title=f"Fictional sample résumé ({key})", author="Fictional sample")
    doc.build(story)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    for key, blocks in RESUMES.items():
        write_docx(key, blocks, OUT / f"{key}.docx")
        write_pdf(key, blocks, OUT / f"{key}.pdf")
        print(f"wrote samples/{key}.docx and samples/{key}.pdf")


if __name__ == "__main__":
    main()
