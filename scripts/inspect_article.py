
import requests

API_URL = (
    "https://support.optisigns.com/"
    "api/v2/help_center/articles.json"
)


def inspect_article():
    response = requests.get(
        API_URL,
        params={"per_page": 1},
        timeout=30
    )

    response.raise_for_status()

    data = response.json()
    articles = data.get("articles", [])

    if not articles:
        print("No articles found")
        return

    article = articles[0]

    print("Article ID:", article.get("id"))
    print("Title:", article.get("title"))

    # Kiểm tra body trong danh sách articles
    body = article.get("body")

    # Nếu danh sách không có body,
    # gọi API chi tiết của bài viết
    if not body:
        article_id = article.get("id")

        detail_url = (
            f"https://support.optisigns.com/"
            f"api/v2/help_center/articles/{article_id}.json"
        )

        print("\nFetching article detail...")

        detail_response = requests.get(
            detail_url,
            timeout=30
        )

        detail_response.raise_for_status()

        detail_data = detail_response.json()
        article = detail_data.get("article", {})
        body = article.get("body")

    print("\n========== BODY RESULT ==========")
    print("Body exists:", bool(body))
    print("Body length:", len(body or ""))

    if body:
        print("\nHTML Preview:")
        print(body[:1000])
    else:
        print("Article body is empty")


if __name__ == "__main__":
    inspect_article()
