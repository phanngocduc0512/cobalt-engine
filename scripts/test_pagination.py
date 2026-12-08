
import requests

API_URL = (
    "https://support.optisigns.com/"
    "api/v2/help_center/articles.json"
)

def fetch_articles(limit=30):
    articles = []
    next_page = API_URL

    params = {
        "per_page": 10
    }

    while next_page and len(articles) < limit:
        print(f"\nFetching: {next_page}")

        response = requests.get(
            next_page,
            params=params if next_page == API_URL else None,
            timeout=30
        )

        response.raise_for_status()

        data = response.json()

        current_articles = data.get("articles", [])

        articles.extend(current_articles)

        print("Received:", len(current_articles))
        print("Total collected:", len(articles))

        # Lấy URL trang tiếp theo từ server
        next_page = data.get("next_page")

    # Giới hạn đúng số lượng cần lấy
    return articles[:limit]


def main():
    try:
        articles = fetch_articles(limit=30)

        print("\n========== RESULT ==========")
        print("Total articles:", len(articles))

        for index, article in enumerate(articles, start=1):
            print(
                f"{index}. "
                f"[{article.get('id')}] "
                f"{article.get('title')}"
            )

    except requests.exceptions.RequestException as error:
        print("API Error:", error)


if __name__ == "__main__":
    main()
