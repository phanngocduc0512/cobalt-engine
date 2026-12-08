import requests
import json

# 1. Khai báo API endpoint
API_URL = "https://support.optisigns.com/api/v2/help_center/articles.json"


def test_zendesk_api():
    # 2. Khai báo query parameters
    params = {
        "per_page": 5
    }

    try:
        # 3. Gửi HTTP GET request
        response = requests.get(
            API_URL,
            params=params,
            timeout=30
        )

        # 4. Kiểm tra HTTP status code
        print("Status Code:", response.status_code)

        response.raise_for_status()

        # 5. Chuyển JSON response thành Python dictionary
        data = response.json()

        # 6. Lấy danh sách articles
        articles = data.get("articles", [])

        print("\nTotal articles returned:", len(articles))
        print("Response keys:", list(data.keys()))

        # 7. In thông tin 5 bài viết
        for index, article in enumerate(articles, start=1):
            print(f"\nArticle {index}")
            print("ID:", article.get("id"))
            print("Title:", article.get("title"))
            print("URL:", article.get("html_url"))
            print("Updated:", article.get("updated_at"))

        # 8. Kiểm tra pagination
        print("\nNext page:", data.get("next_page"))

    except requests.exceptions.RequestException as error:
        print("HTTP Request Error:", error)

    except ValueError as error:
        print("JSON Parsing Error:", error)


if __name__ == "__main__":
    test_zendesk_api()
