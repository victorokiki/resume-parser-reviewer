# Résumé review: sam_patel.pdf

**Score: 93.0 / 100**

- File type: pdf, pages: 1
- Sections found: summary, experience, education, skills, projects, certifications
- Jobs parsed: 2, bullets checked: 8, skills listed: 14
- Contact details detected (values hidden): email, name, phone, website
- NLP backend: spacy-blank-en

## How the score was calculated

| Rule | Findings | Penalty each | Raw | Cap | Deducted |
|---|---|---|---|---|---|
| Bullet without a number or result | 2 | 2 | 4 | 14 | -4 |
| Weak or passive opening | 1 | 2 | 2 | 10 | -2 |
| Misspelled tech term | 1 | 1 | 1 | 5 | -1 |

100 - 7 = **93.0**

## Findings

### Bullet without a number or result (2)

- **L13** - "Collaborated with product managers on roadmap planning."  
  Bullet has no number, percentage, money amount or scale. _Quantify the outcome (how much, how many, how fast, how often)._
- **L18** - "Utilized Tableau to share insights with stakeholders."  
  Bullet has no number, percentage, money amount or scale. _Quantify the outcome (how much, how many, how fast, how often)._

### Weak or passive opening (1)

- **L18** - "Utilized Tableau to share insights with stakeholders."  
  Bullet opens with weak phrasing: 'utilized'. _Start with a strong action verb, e.g. Used / Applied._

### Misspelled tech term (1)

- **L23** - "Python, PyTorch, Tensorflow, scikit-learn, NLP, Spark, Airflow, AWS, Docker, Kubernetes, Redis,"  
  'Tensorflow' should be written 'TensorFlow'. _Use the official spelling: TensorFlow._

## Job-description match

**Match score: 26.5 / 100** (skill coverage 33%, weighted 33%, TF-IDF cosine 0.060 via scikit-learn)

Formula: `100 * (0.75 * weighted_skill_coverage + 0.25 * tfidf_cosine); required=2x, preferred=1x`

### Matched skills

| Skill | Priority | JD line | Résumé lines |
|---|---|---|---|
| Tableau | required | L7 | L18 |
| Python | required | L9 | L23 |
| ETL | required | L10 | L5 |
| Forecasting | required | L15 | L4, L17 |
| Airflow | preferred | L21 | L17, L23 |
| AWS | preferred | L22 | L4, L8, L23, L29 |

### Missing skills

| Skill | Priority | JD line |
|---|---|---|
| Data Visualization | required | L7 |
| Power BI | required | L7 |
| A/B Testing | required | L8 |
| SQL | required | L9 |
| pandas | required | L14 |
| Statistics | required | L15 |
| Excel | required | L16 |
| Stakeholder Communication | required | L17 |
| Snowflake | preferred | L20 |
| BigQuery | preferred | L20 |
| dbt | preferred | L21 |
| Looker | preferred | L23 |

### Other JD keywords not in the résumé (top TF-IDF terms)

`analyst` (L1), `maintain` (L7), `advanced` (L16), `analyse` (L8), `background` (L15), `build` (L7), `checks` (L10), `clean` (L9), `dashboards` (L7), `decisions` (L4)

---
_Rule-based, English-only review. Scores are heuristics, not a hiring prediction._
