"""Skill vocabulary, alias matching and common tech-term misspellings.

The vocabulary is deliberately small and hand-curated: matching is exact
(with aliases), so it is explainable but will miss skills it does not know.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

# canonical name -> aliases (lower-case; the canonical name is always an alias)
SKILLS: dict[str, list[str]] = {
    # languages
    "Python": [], "R": [], "SQL": [], "Java": [], "JavaScript": ["JS"], "TypeScript": [],
    "C++": [], "C#": [], "Go": ["golang"], "Rust": [], "Scala": [], "MATLAB": [],
    "Bash": ["shell scripting"], "HTML": ["html5"], "CSS": ["css3"],
    # data / ML
    "pandas": [], "NumPy": [], "scikit-learn": ["sklearn", "scikit learn"], "TensorFlow": [],
    "PyTorch": [], "Keras": [], "XGBoost": [], "Spark": ["apache spark", "pyspark"],
    "Hadoop": [], "Airflow": ["apache airflow"], "dbt": [], "Kafka": ["apache kafka"],
    "Tableau": [], "Power BI": ["powerbi"], "Looker": [], "Excel": ["microsoft excel"],
    "Statistics": ["statistical analysis", "statistical modeling"],
    "Machine Learning": ["ML"], "Deep Learning": [], "NLP": ["natural language processing"],
    "Computer Vision": [], "A/B Testing": ["ab testing", "a/b tests", "a/b test"],
    "Data Visualization": ["data visualisation", "dashboards", "dashboarding"],
    "ETL": ["elt", "data pipelines", "etl pipelines"], "Data Modeling": ["data modelling"],
    "Forecasting": ["time-series", "time series"], "Regression": [],
    # databases / warehouses
    "PostgreSQL": ["postgres"], "MySQL": [], "SQL Server": ["mssql", "t-sql"],
    "MongoDB": [], "Redis": [], "Snowflake": [], "BigQuery": [], "Redshift": [], "SQLite": [],
    # cloud / devops
    "AWS": ["amazon web services", "sagemaker", "aws sagemaker"], "Azure": ["microsoft azure"],
    "GCP": ["google cloud", "google cloud platform"], "Docker": [], "Kubernetes": ["k8s"],
    "Terraform": [], "Ansible": [], "Jenkins": [], "GitHub Actions": [], "CI/CD": [],
    "Linux": [], "Git": [], "GitHub": [], "GitLab": [], "Heroku": [],
    # web / backend
    "React": ["react.js", "reactjs"], "Angular": [], "Vue": ["vue.js"], "Node.js": ["nodejs"],
    "Django": [], "Flask": [], "FastAPI": [], "REST APIs": ["rest api", "restful"],
    "GraphQL": [], "Spring Boot": [], "Microservices": [],
    # practices / soft
    "Agile": [], "Scrum": [], "Jira": [], "Unit Testing": ["unit tests"], "pytest": [],
    "Stakeholder Communication": ["stakeholder management", "communication skills", "communicating with stakeholders"],
    "Leadership": ["team leadership", "mentoring", "mentored"],
}

# short or common-word skills: match case-sensitively to avoid "go home" / "excel at"
CASE_SENSITIVE = {"R", "Go", "Excel", "Rust", "Spark", "React", "Looker", "Agile", "Git",
                  "ML", "JS", "Regression"}

# Misspellings / mis-capitalisations of tech terms (matched case-sensitively).
TECH_MISSPELLINGS: dict[str, str] = {
    "Javascript": "JavaScript", "javascript": "JavaScript", "Java Script": "JavaScript",
    "Typescript": "TypeScript", "typescript": "TypeScript",
    "Github": "GitHub", "github": "GitHub", "Git hub": "GitHub", "Gitlab": "GitLab",
    "Pyhton": "Python", "Phyton": "Python", "Pyton": "Python", "python": "Python",
    "Kubernates": "Kubernetes", "Kubernets": "Kubernetes", "Kubernetties": "Kubernetes",
    "Tensorflow": "TensorFlow", "tensorflow": "TensorFlow", "Tensor Flow": "TensorFlow",
    "Pytorch": "PyTorch", "pytorch": "PyTorch",
    "Postgress": "PostgreSQL", "PostgresSQL": "PostgreSQL", "Postgre": "PostgreSQL",
    "Mongo DB": "MongoDB", "MongoDb": "MongoDB", "Mongodb": "MongoDB",
    "Node.JS": "Node.js", "NodeJS": "Node.js", "Nodejs": "Node.js", "Node JS": "Node.js",
    "React.JS": "React", "ReactJs": "React",
    "Mysql": "MySQL", "MySql": "MySQL", "Sql": "SQL", "NoSql": "NoSQL",
    "Powerbi": "Power BI", "PowerBI": "Power BI", "Power Bi": "Power BI",
    "Scikit learn": "scikit-learn", "Scikit-Learn": "scikit-learn", "SciKit-Learn": "scikit-learn",
    "Numpy": "NumPy", "numpy": "NumPy",
    "Teraform": "Terraform", "Terraformm": "Terraform", "Ansable": "Ansible",
    "Djnago": "Django", "Dokcer": "Docker", "Dockers": "Docker",
    "Excell": "Excel", "Matlab": "MATLAB", "Aws": "AWS", "Linkedin": "LinkedIn",
    "Jupyter notebook": "Jupyter Notebook", "Big Query": "BigQuery", "Fast API": "FastAPI",
}


@dataclass
class SkillHit:
    skill: str
    matched: str
    span: tuple[int, int]


def _boundary_pattern(alias: str) -> str:
    return r"(?<![\w+#.-])" + re.escape(alias) + r"(?![\w+#]|\.[A-Za-z])"


@lru_cache(maxsize=1)
def _compiled() -> list[tuple[str, re.Pattern[str]]]:
    out: list[tuple[str, re.Pattern[str]]] = []
    for canonical, aliases in SKILLS.items():
        for alias in sorted({canonical, *aliases}, key=len, reverse=True):
            flags = 0 if alias in CASE_SENSITIVE else re.I
            out.append((canonical, re.compile(_boundary_pattern(alias), flags)))
    return out


def find_skills(text: str) -> list[SkillHit]:
    """All vocabulary skills mentioned in ``text`` (one hit per skill, first occurrence)."""
    hits: dict[str, SkillHit] = {}
    taken: list[tuple[int, int]] = []
    for canonical, pattern in _compiled():
        if canonical in hits:
            continue
        for m in pattern.finditer(text):
            s, e = m.span()
            if any(s < te and ts < e for ts, te in taken):  # inside a longer match
                continue
            hits[canonical] = SkillHit(canonical, m.group(0), (s, e))
            taken.append((s, e))
            break
    return sorted(hits.values(), key=lambda h: h.span)


def canonical_skill(item: str) -> str | None:
    item = item.strip()
    for canonical, pattern in _compiled():
        if pattern.fullmatch(item):
            return canonical
    return None


@lru_cache(maxsize=1)
def _misspelling_patterns() -> list[tuple[str, str, re.Pattern[str]]]:
    return [
        (wrong, right, re.compile(r"(?<![\w./@-])" + re.escape(wrong) + r"(?![\w-]|\.[A-Za-z])"))
        for wrong, right in sorted(TECH_MISSPELLINGS.items(), key=lambda kv: len(kv[0]), reverse=True)
    ]


def find_misspellings(text: str) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    taken: list[tuple[int, int]] = []
    for wrong, right, pattern in _misspelling_patterns():
        for m in pattern.finditer(text):
            s, e = m.span()
            if any(s < te and ts < e for ts, te in taken):
                continue
            taken.append((s, e))
            found.append((wrong, right))
    return found
