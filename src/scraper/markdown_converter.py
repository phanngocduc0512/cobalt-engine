
import json
import re

from pathlib import Path
from markdownify import markdownify

BASE_DIR = Path(__file__).resolve().parents[2]


class MarkdownConverter:

    def __init__(self):
        self.input_path = BASE_DIR / "data" / "state" / "articles.json"

        self.output_dir = BASE_DIR / "data" / "markdown"

    def load_articles(self):
        """
        Read articles from JSON.
        """

        with self.input_path.open(
            "r",
            encoding="utf-8"
        ) as file:

            return json.load(file)

    def create_filename(self, article):
        """
        Generate a unique Markdown filename.
        """

        article_id = article.get("id")
        title = article.get("title", "untitled")

        slug = title.lower()

        slug = re.sub(
            r"[^a-z0-9]+",
            "-",
            slug
        )

        slug = slug.strip("-")[:80]

        return f"article-{article_id}-{slug}.md"

    def convert_article(self, article):
        """
        Convert HTML body to Markdown.
        """

        html_content = article.get("body", "")

        markdown_content = markdownify(
            html_content,
            heading_style="ATX",
            strip=["script", "style"]
        )

        return markdown_content.strip()


    def build_document(self, article):
        """
        Add article metadata to Markdown.
        """

        content = self.convert_article(article)

        title = article.get("title", "Untitled")
        safe_title = title.replace('"', '\\"')

        document = (
            "---\n"
            f"id: {article.get('id')}\n"
            f'title: "{safe_title}"\n'
            f"source_url: {article.get('html_url')}\n"
            f"updated_at: {article.get('updated_at')}\n"
            f"section_id: {article.get('section_id')}\n"
            "---\n\n"
            f"# {title}\n\n"
            f"{content}\n"
        )

        return document


    def save_markdown(self, article, content):
        """
        Save one article as a Markdown file.
        """

        self.output_dir.mkdir(
            parents=True,
            exist_ok=True
        )

        filename = self.create_filename(article)

        output_path = self.output_dir / filename

        output_path.write_text(
            content,
            encoding="utf-8"
        )

        return output_path

    def run(self):
        articles = self.load_articles()

        converted_count = 0

        for article in articles:

            if not article.get("body"):
                print(
                    f"Skipping article {article.get('id')}: "
                    "Empty body"
                )
                continue

            content = self.build_document(article)

            output_path = self.save_markdown(
                article,
                content
            )

            converted_count += 1

            print(f"Converted: {output_path.name}")

        print("\n========== CONVERSION RESULT ==========")
        print("Total articles:", len(articles))
        print("Converted:", converted_count)


if __name__ == "__main__":

    converter = MarkdownConverter()

    converter.run()
