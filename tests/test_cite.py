"""Short, paper-style source labels."""

from __future__ import annotations

from agora.sources.cite import label_sources, short_citation

BRANDS = ["McDonald's", "mcdonalds"]


def test_sec_filing_names_the_form_and_company() -> None:
    label = short_citation(
        "MCDONALDS CORP - Form 8-K - FY2026",
        "https://www.sec.gov/Archives/edgar/data/63908/x/exhibit991.htm",
        brands=BRANDS,
    )
    assert label == "Form 8-K, McDonald's Corp, 2026 (sec.gov)"


def test_news_uses_publisher_and_a_few_topic_words() -> None:
    label = short_citation(
        "McDonald's Q3 2026 earnings beat estimates as U.S. traffic fell",
        "https://qz.com/mcdonalds-q3-earnings",
        brands=BRANDS,
    )
    assert label == "Quartz, Q3 earnings beat estimates, 2026 (qz.com)"


def test_pdf_title_drops_leading_date_and_shouting() -> None:
    label = short_citation(
        "June 16, 2026 AMERICAN CUSTOMER SATISFACTION INDEX",
        "https://theacsi.com/wp-content/uploads/2026/06/study.pdf",
    )
    assert label == "ACSI, American Customer Satisfaction Index, 2026 (theacsi.com)"


def test_one_word_lead_is_skipped_and_files_keep_their_title() -> None:
    assert (
        short_citation("Report: #1 Restaurant for Customer Satisfaction", "https://clark.com/r")
        == "Clark.com, #1 Restaurant for Customer Satisfaction (clark.com)"
    )
    assert short_citation("Survey export Q2.csv", None, "upload") == "Survey export Q2.csv"


def test_identical_labels_get_year_letters() -> None:
    rows = [
        {"title": "MCDONALDS CORP - Form 8-K - FY2026", "url": "https://www.sec.gov/a"},
        {"title": "MCDONALDS CORP - Form 8-K - FY2026", "url": "https://www.sec.gov/b"},
        {
            "title": "Chick-fil-A leads in satisfaction",
            "url": "https://customerexperiencedive.com/x",
        },
    ]
    labels = [r["citation"] for r in label_sources(rows, BRANDS)]
    assert labels == [
        "Form 8-K, McDonald's Corp, 2026a (sec.gov)",
        "Form 8-K, McDonald's Corp, 2026b (sec.gov)",
        "CX Dive, Chick-fil-A leads in satisfaction (customerexperiencedive.com)",
    ]
