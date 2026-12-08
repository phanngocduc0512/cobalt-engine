
import hashlib
import json

from datetime import datetime, timezone
from pathlib import Path


# =========================================================
# CONFIGURATION
# =========================================================

BASE_DIR = Path(__file__).resolve().parents[2]

MARKDOWN_DIR = BASE_DIR / "data" / "markdown"

MANIFEST_PATH = (
    BASE_DIR / "data" / "state" / "sync_manifest.json"
)


# =========================================================
# HASH MANAGER
# =========================================================

class HashManager:

    def __init__(self):
        self.markdown_dir = MARKDOWN_DIR
        self.manifest_path = MANIFEST_PATH

        self.manifest = self.load_manifest()

    # =====================================================
    # 1. LOAD MANIFEST
    # =====================================================

    def load_manifest(self):
        """
        Load previously synchronized article information.
        """

        if not self.manifest_path.exists():
            return {}

        with self.manifest_path.open(
            "r",
            encoding="utf-8"
        ) as file:

            data = json.load(file)

        return data.get("articles", {})

    # =====================================================
    # 2. SAVE MANIFEST
    # =====================================================

    def save_manifest(self):
        """
        Save article hashes to JSON.
        """

        self.manifest_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        data = {
            "last_synced_at": datetime.now(
                timezone.utc
            ).isoformat(),

            "articles": self.manifest
        }

        with self.manifest_path.open(
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                data,
                file,
                ensure_ascii=False,
                indent=2
            )

    # =====================================================
    # 3. CALCULATE SHA-256
    # =====================================================

    def calculate_hash(self, file_path: Path):
        """
        Calculate SHA-256 hash from Markdown file content.
        """

        sha256 = hashlib.sha256()

        with file_path.open("rb") as file:

            for chunk in iter(
                lambda: file.read(8192),
                b""
            ):

                sha256.update(chunk)

        return sha256.hexdigest()

    # =====================================================
    # 4. EXTRACT ARTICLE ID
    # =====================================================

    def extract_article_id(self, file_path: Path):
        """
        Extract article ID from filename.

        Example:
        article-123-how-to-use-optisigns.md

        Result:
        123
        """

        parts = file_path.stem.split("-", 2)

        if len(parts) < 3 or parts[0] != "article":
            raise ValueError(
                f"Invalid article filename: {file_path.name}"
            )

        return parts[1]

    # =====================================================
    # 5. SCAN MARKDOWN FILES
    # =====================================================

    def scan_markdown_files(self):
        """
        Read all Markdown files and calculate hashes.
        """

        if not self.markdown_dir.exists():
            raise FileNotFoundError(
                f"Markdown directory not found: "
                f"{self.markdown_dir}"
            )

        current_articles = {}

        files = sorted(
            self.markdown_dir.glob("*.md")
        )

        for file_path in files:

            article_id = self.extract_article_id(
                file_path
            )

            file_hash = self.calculate_hash(
                file_path
            )

            current_articles[article_id] = {
                "filename": file_path.name,
                "sha256": file_hash
            }

        return current_articles

    # =====================================================
    # 6. DETECT CHANGES
    # =====================================================

    def detect_changes(self, current_articles):
        """
        Compare current Markdown files with manifest.

        Added:
            Article does not exist in manifest.

        Updated:
            Article exists but content hash changed.

        Skipped:
            Article exists and content is unchanged.
        """

        added = []
        updated = []
        skipped = []

        for article_id, current_data in (
            current_articles.items()
        ):

            previous_data = self.manifest.get(
                article_id
            )

            if previous_data is None:

                added.append({
                    "id": article_id,
                    **current_data
                })

            elif (
                previous_data.get("sha256")
                != current_data["sha256"]
            ):

                updated.append({
                    "id": article_id,
                    **current_data
                })

            else:

                skipped.append({
                    "id": article_id,
                    **current_data
                })

        return {
            "added": added,
            "updated": updated,
            "skipped": skipped
        }

    # =====================================================
    # 7. UPDATE MANIFEST
    # =====================================================

    def update_manifest(
        self,
        articles,
        successful_ids=None
    ):
        """
        Update manifest only for successfully synchronized
        articles.

        If successful_ids is None, update all articles.
        """

        if successful_ids is None:
            successful_ids = set(articles.keys())
        else:
            successful_ids = set(successful_ids)

        for article_id, article_data in articles.items():

            if article_id not in successful_ids:
                continue

            self.manifest[article_id] = article_data

        self.save_manifest()

    # =====================================================
    # 8. INITIALIZE BASELINE
    # =====================================================

    def initialize_baseline(self):
        """
        Create initial manifest from existing Markdown files.

        Use this once because the existing 30 Markdown files
        have already been uploaded to Gemini.
        """

        if self.manifest:
            print("Manifest already exists.")
            return

        current_articles = self.scan_markdown_files()

        self.update_manifest(current_articles)

        print(
            f"Initial manifest created: "
            f"{len(current_articles)} articles"
        )

    # =====================================================
    # 9. RUN HASH CHECK
    # =====================================================

    def run(self):
        """
        Scan and compare all Markdown files.
        """

        current_articles = self.scan_markdown_files()

        changes = self.detect_changes(
            current_articles
        )

        print("\n========== SYNC HASH RESULT ==========")

        print("Total files:", len(current_articles))
        print("Added:", len(changes["added"]))
        print("Updated:", len(changes["updated"]))
        print("Skipped:", len(changes["skipped"]))

        for category in ["added", "updated"]:

            for article in changes[category]:

                print(
                    f"{category.upper()}: "
                    f"{article['filename']}"
                )

        return current_articles, changes


# =========================================================
# MAIN
# =========================================================

if __name__ == "__main__":

    manager = HashManager()

    manager.initialize_baseline()

    manager.run()
