
import json
import requests

from pathlib import Path


class ZendeskScraper:

    API_URL = (
        "https://support.optisigns.com/"
        "api/v2/help_center/articles.json"
    )

    def __init__(self):
        self.session = requests.Session()

        self.session.headers.update({
            "User-Agent": "OptiBot-Mini-Clone/1.0"
        })

    def fetch_articles(self, limit=30):
        """
        Fetch articles using Zendesk pagination.
        """

        articles = []
        next_page = self.API_URL

        params = {
            "per_page": 10
        }

        while next_page and len(articles) < limit:

            print(f"Fetching: {next_page}")

            response = self.session.get(
                next_page,
                params=params if next_page == self.API_URL else None,
                timeout=30
            )

            response.raise_for_status()

            data = response.json()

            current_articles = data.get("articles", [])

            for article in current_articles:

                # Chỉ lấy bài viết có nội dung
                if not article.get("body"):
                    print(
                        f"Skipping empty article: "
                        f"{article.get('id')}"
                    )
                    continue

                article_data = {
                    "id": article.get("id"),
                    "title": article.get("title"),
                    "body": article.get("body"),
                    "html_url": article.get("html_url"),
                    "created_at": article.get("created_at"),
                    "updated_at": article.get("updated_at"),
                    "section_id": article.get("section_id")
                }

                articles.append(article_data)

                if len(articles) >= limit:
                    break

            print(f"Total collected: {len(articles)}")

            # Lấy URL trang tiếp theo
            next_page = data.get("next_page")

        return articles

    def save_articles(self, articles):
        """
        Save scraped articles to JSON.
        """

        output_path = Path("data/state/articles.json")

        output_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        with output_path.open(
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                articles,
                file,
                ensure_ascii=False,
                indent=2
            )

        print(
            f"\nSaved {len(articles)} articles "
            f"to {output_path}"
        )

    def run(self, limit=30):

        articles = self.fetch_articles(limit)

        self.save_articles(articles)

        return articles


if __name__ == "__main__":

    scraper = ZendeskScraper()

    articles = scraper.run(limit=30)

    print("\n========== SCRAPER RESULT ==========")

    print("Total articles:", len(articles))

    for article in articles:
        print(
            f"[{article['id']}] "
            f"{article['title']}"
        )
