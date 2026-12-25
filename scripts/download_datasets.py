"""Download free, open datasets into data/knowledge so Friday can search them.

Run:  python scripts/download_datasets.py
Then click "Re-index folder" in Friday's sidebar.

Want more? Browse kaggle.com/datasets, huggingface.co/datasets, data.gov.in or datahub.io,
save any CSV/PDF/TXT into data/knowledge and re-index.
"""
from pathlib import Path
from urllib.parse import quote

import requests

OUT = Path(__file__).resolve().parent.parent / "data" / "knowledge"
HEADERS = {"User-Agent": "Friday-AI-student-project/1.0"}

CSV_DATASETS = {
    "titanic_passengers.csv": "https://raw.githubusercontent.com/datasciencedojo/datasets/master/titanic.csv",
    "iris_flowers.csv": "https://raw.githubusercontent.com/mwaskom/seaborn-data/master/iris.csv",
    "restaurant_tips.csv": "https://raw.githubusercontent.com/mwaskom/seaborn-data/master/tips.csv",
    "country_codes.csv": "https://raw.githubusercontent.com/datasets/country-codes/master/data/country-codes.csv",
    "world_population.csv": "https://raw.githubusercontent.com/datasets/population/master/data/population.csv",
}

# Edit this list freely: any Wikipedia article title works.
WIKI_TOPICS = [
    "Python (programming language)", "Artificial intelligence", "Machine learning", "Deep learning",
    "Data science", "Cloud computing", "Cybersecurity", "Blockchain", "Internet of things",
    "India", "Tamil Nadu", "Solar System", "Photosynthesis", "Climate change", "Human body",
    "World War II", "Indian independence movement", "Mathematics", "Physics", "Chemistry",
]


def save(url, target):
    r = requests.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    target.write_bytes(r.content)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, url in CSV_DATASETS.items():
        try:
            save(url, OUT / name)
            print("ok  ", name)
        except Exception as e:
            print("FAIL", name, e)

    wiki = OUT / "wikipedia"
    wiki.mkdir(exist_ok=True)
    for title in WIKI_TOPICS:
        try:
            r = requests.get(
                "https://en.wikipedia.org/api/rest_v1/page/summary/" + quote(title.replace(" ", "_")),
                headers=HEADERS, timeout=30,
            )
            r.raise_for_status()
            data = r.json()
            safe = "".join(c if c.isalnum() else "_" for c in title)
            (wiki / f"{safe}.txt").write_text(f"{data['title']}\n\n{data['extract']}", "utf-8")
            print("ok  ", title)
        except Exception as e:
            print("FAIL", title, e)


if __name__ == "__main__":
    main()