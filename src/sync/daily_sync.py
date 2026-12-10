
import fcntl
import json
import logging
import time

from pathlib import Path

from src.scraper.zendesk_scraper import ZendeskScraper
from src.scraper.markdown_converter import MarkdownConverter
from src.sync.hash_manager import HashManager
from src.ai.gemini_file_search import GeminiFileSearchManager


# =========================================================
# CONFIGURATION
# =========================================================

BASE_DIR = Path(__file__).resolve().parents[2]

MARKDOWN_DIR = BASE_DIR / "data" / "markdown"

STATE_DIR = BASE_DIR / "data" / "state"
CLEANUP_PENDING_PATH = STATE_DIR / "cleanup_pending.json"
LOCK_FILE = STATE_DIR / "daily_sync.lock"

LOG_DIR = BASE_DIR / "logs"
LOG_FILE = LOG_DIR / "daily_sync.log"

ARTICLE_LIMIT = 100

# Articles always included, even when outside the first ARTICLE_LIMIT.
EXTRA_ARTICLE_IDS = [
    360051014713,    # How to Use YouTube with OptiSigns
    360060202914,    # How to use YouTube Channel with OptiSigns
    360059386254,    # How to Use the YouTube Playlist App with OptiSigns
    1500002131621,   # How to use YouTube Live with OptiSigns
    360060284174,    # How to use YouTube Live Schedule with OptiSigns
    360051014773,    # Show YouTube video's subtitle/closed caption
]
UPLOAD_DELAY = 2


# =========================================================
# LOGGING
# =========================================================

def setup_logging():
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler(LOG_FILE, encoding="utf-8"),
            logging.StreamHandler()
        ],
        force=True
    )


# =========================================================
# DAILY SYNC
# =========================================================

class DailySync:

    def __init__(self):
        self.scraper = ZendeskScraper()
        self.converter = MarkdownConverter()
        self.hash_manager = HashManager()
        self.gemini_manager = GeminiFileSearchManager()

        self.stats = {
            "added": 0,
            "updated": 0,
            "skipped": 0,
            "failed": 0
        }

        self.successful_ids = set()
        self.conversion_failed_ids = set()

        self.cleanup_pending = self.load_cleanup_pending()

        self.remote_index = None

    # =====================================================
    # 1. LOAD CLEANUP PENDING
    # =====================================================

    def load_cleanup_pending(self):
        if not CLEANUP_PENDING_PATH.exists():
            return []

        with CLEANUP_PENDING_PATH.open(
            "r",
            encoding="utf-8"
        ) as file:
            data = json.load(file)

        if not isinstance(data, list):
            raise ValueError(
                "Invalid cleanup_pending.json format. Expected a list."
            )

        return data

    # =====================================================
    # 2. SAVE CLEANUP PENDING
    # =====================================================

    def save_cleanup_pending(self):
        STATE_DIR.mkdir(parents=True, exist_ok=True)

        with CLEANUP_PENDING_PATH.open(
            "w",
            encoding="utf-8"
        ) as file:
            json.dump(
                self.cleanup_pending,
                file,
                ensure_ascii=False,
                indent=2
            )

    # =====================================================
    # 3. ADD CLEANUP TASK
    # =====================================================

    def add_cleanup_pending(
        self,
        article_id,
        filename,
        document_name
    ):
        exists = any(
            item.get("document_name") == document_name
            for item in self.cleanup_pending
        )

        if exists:
            return

        self.cleanup_pending.append({
            "article_id": article_id,
            "filename": filename,
            "document_name": document_name
        })

        self.save_cleanup_pending()

    # =====================================================
    # 4. CHECK NOT FOUND ERROR
    # =====================================================

    @staticmethod
    def is_not_found_error(error):
        """
        Detect HTTP 404 errors from Gemini API.
        """

        status_code = getattr(error, "status_code", None)

        if status_code is None:
            status_code = getattr(error, "code", None)

        return str(status_code) == "404"

    # =====================================================
    # 5. RETRY CLEANUP
    # =====================================================

    def retry_cleanup(self):
        if not self.cleanup_pending:
            logging.info("No pending cleanup tasks.")
            return

        logging.info(
            "Retrying %s pending cleanup task(s)...",
            len(self.cleanup_pending)
        )

        remaining_tasks = []

        for task in self.cleanup_pending:
            document_name = task.get("document_name")

            try:
                if not document_name:
                    raise ValueError(
                        "Cleanup task is missing document_name."
                    )

                logging.info(
                    "Retrying deletion: %s",
                    document_name
                )

                self.gemini_manager.delete_document(
                    document_name
                )

                logging.info(
                    "Cleanup successful: %s",
                    document_name
                )

            except Exception as error:

                if self.is_not_found_error(error):
                    logging.info(
                        "Document already deleted. "
                        "Cleanup considered successful: %s",
                        document_name
                    )
                    continue

                remaining_tasks.append(task)

                logging.exception(
                    "Cleanup retry failed: %s",
                    document_name
                )

        self.cleanup_pending = remaining_tasks
        self.save_cleanup_pending()

        logging.info(
            "Cleanup completed. Remaining: %s",
            len(self.cleanup_pending)
        )

    # =====================================================
    # 6. FETCH AND CONVERT
    # =====================================================

    def fetch_and_convert(self):
        logging.info("Starting Zendesk scraping...")

        articles = self.scraper.run(
            limit=ARTICLE_LIMIT,
            extra_ids=EXTRA_ARTICLE_IDS
        )

        if not articles:
            raise RuntimeError(
                "Zendesk returned no articles. "
                "Sync aborted to protect existing data."
            )

        logging.info(
            "Fetched %s articles from Zendesk",
            len(articles)
        )

        converted = 0
        failed = 0

        for article in articles:
            article_id = str(article.get("id", ""))

            try:
                if not article_id:
                    raise ValueError("Article ID is missing")

                content = self.converter.build_document(article)

                self.converter.save_markdown(
                    article,
                    content
                )

                converted += 1

            except Exception:
                failed += 1

                if article_id:
                    self.conversion_failed_ids.add(article_id)

                logging.exception(
                    "Failed to convert article ID: %s",
                    article_id
                )

        # Include conversion errors in final statistics.
        self.stats["failed"] += failed

        logging.info(
            "Markdown conversion completed: %s successful, %s failed",
            converted,
            failed
        )

        return articles

    # =====================================================
    # 7. DETECT CHANGES
    # =====================================================

    def detect_changes(self):
        logging.info("Starting change detection...")

        self.sync_manifest_with_remote()

        current_articles = self.hash_manager.scan_markdown_files()

        # Do not synchronize stale Markdown when conversion failed.
        for article_id in self.conversion_failed_ids:
            current_articles.pop(article_id, None)

        changes = self.hash_manager.detect_changes(
            current_articles
        )

        self.stats["added"] = len(changes["added"])
        self.stats["updated"] = len(changes["updated"])
        self.stats["skipped"] = len(changes["skipped"])

        logging.info(
            "========== CHANGE DETECTION RESULT =========="
        )

        logging.info(
            "Total articles: %s",
            len(current_articles)
        )

        logging.info("Added: %s", self.stats["added"])
        logging.info("Updated: %s", self.stats["updated"])
        logging.info("Skipped: %s", self.stats["skipped"])

        for article in changes["added"]:
            logging.info("ADDED: %s", article["filename"])

        for article in changes["updated"]:
            logging.info("UPDATED: %s", article["filename"])

        return current_articles, changes

    def get_remote_index(self):
        """
        Snapshot of documents in the Gemini store, keyed by filename.
        Listed once per run and reused.
        """

        if self.remote_index is None:
            self.remote_index = (
                self.gemini_manager.index_documents_by_display_name()
            )

        return self.remote_index

    def sync_manifest_with_remote(self):
        """
        Rebuild the manifest from Gemini (source of truth).

        Each document stores its content hash in custom metadata, so
        the job works even when local disk is wiped between runs.
        Documents uploaded before this feature have no hash; for those
        the local manifest entry is used as a fallback.
        """

        local_manifest = self.hash_manager.manifest
        local_by_filename = {
            item.get("filename"): (article_id, item)
            for article_id, item in local_manifest.items()
        }

        manifest = {}

        for filename, documents in self.get_remote_index().items():
            sha256 = next(
                (
                    sha for sha in (
                        self.gemini_manager.get_document_sha256(document)
                        for document in documents
                    )
                    if sha
                ),
                None
            )

            try:
                article_id = self.hash_manager.extract_article_id(
                    Path(filename)
                )
            except ValueError:
                continue

            if sha256:
                manifest[article_id] = {
                    "filename": filename,
                    "sha256": sha256
                }

            elif filename in local_by_filename:
                manifest[article_id] = local_by_filename[filename][1]

        self.hash_manager.manifest = manifest

        logging.info(
            "State loaded from Gemini: %s document(s) tracked.",
            len(manifest)
        )

    # =====================================================
    # 8. PROCESS ADDED
    # =====================================================

    def process_added(self, changes):
        """
        Upload new articles.

        Check Gemini first to avoid duplicate uploads
        when a previous run was interrupted.
        """

        added_articles = changes["added"]

        if not added_articles:
            logging.info("No new articles to upload.")
            return

        # One list call for the whole batch.
        remote_index = self.get_remote_index()

        logging.info(
            "Processing %s new articles...",
            len(added_articles)
        )

        for index, article in enumerate(added_articles, start=1):
            article_id = article["id"]
            filename = article["filename"]
            file_path = MARKDOWN_DIR / filename

            try:
                logging.info(
                    "[%s/%s] Processing new article: %s",
                    index,
                    len(added_articles),
                    filename
                )

                # Check whether the document already exists.
                existing_documents = remote_index.get(filename, [])

                if existing_documents:
                    logging.warning(
                        "Document already exists on Gemini: %s. "
                        "Skipping duplicate upload.",
                        filename
                    )

                    self.successful_ids.add(article_id)
                    continue

                # Upload only when no document exists.
                self.gemini_manager.upload_document(
                    file_path,
                    sha256=article["sha256"]
                )

                self.successful_ids.add(article_id)

                logging.info(
                    "Successfully synchronized new article: %s",
                    filename
                )

            except Exception:
                self.stats["failed"] += 1

                logging.exception(
                    "Failed to upload new article: %s",
                    filename
                )

            if index < len(added_articles):
                time.sleep(UPLOAD_DELAY)

    # =====================================================
    # 9. PROCESS UPDATED
    # =====================================================

    def process_updated(self, changes):
        """
        Upload updated articles first, then delete old documents.
        """

        updated_articles = changes["updated"]

        if not updated_articles:
            logging.info("No updated articles to process.")
            return

        # One list call for the whole batch.
        remote_index = self.get_remote_index()

        logging.info(
            "Processing %s updated articles...",
            len(updated_articles)
        )

        for index, article in enumerate(updated_articles, start=1):
            article_id = article["id"]
            filename = article["filename"]
            file_path = MARKDOWN_DIR / filename

            try:
                logging.info(
                    "[%s/%s] Updating article: %s",
                    index,
                    len(updated_articles),
                    filename
                )

                # Step 1: Existing Gemini documents (from the snapshot).
                old_documents = remote_index.get(filename, [])

                # Step 2: Upload the new version.
                new_document_name = self.gemini_manager.upload_document(
                    file_path,
                    sha256=article["sha256"]
                )

                # Step 3: Make sure the new document was created.
                if not new_document_name:
                    # Gemini did not report the name: fall back to listing.
                    old_names = {document.name for document in old_documents}
                    new_document_name = next(
                        (
                            document.name
                            for document in
                            self.gemini_manager.find_documents_by_display_name(
                                filename
                            )
                            if document.name not in old_names
                        ),
                        None
                    )

                if not new_document_name:
                    raise RuntimeError(
                        f"Cannot identify new Gemini document: {filename}"
                    )

                # Step 4: Mark the article as synchronized.
                self.successful_ids.add(article_id)

                # Step 5: Delete old documents only after new upload.
                for old_document in old_documents:
                    try:
                        self.gemini_manager.delete_document(
                            old_document.name
                        )

                        logging.info(
                            "Old document deleted: %s",
                            old_document.name
                        )

                    except Exception as error:
                        if self.is_not_found_error(error):
                            logging.info(
                                "Old document already deleted: %s",
                                old_document.name
                            )
                            continue

                        self.add_cleanup_pending(
                            article_id,
                            filename,
                            old_document.name
                        )

                        logging.exception(
                            "New version uploaded, but old document "
                            "cleanup failed: %s",
                            old_document.name
                        )

                logging.info(
                    "Successfully synchronized updated article: %s",
                    filename
                )

            except Exception:
                self.stats["failed"] += 1

                logging.exception(
                    "Failed to update article: %s",
                    filename
                )

            if index < len(updated_articles):
                time.sleep(UPLOAD_DELAY)

    # =====================================================
    # 10. UPDATE MANIFEST
    # =====================================================

    def update_manifest(self, current_articles):
        """
        Update manifest only for successfully synchronized articles.
        """

        if not self.successful_ids:
            logging.info(
                "No successfully synchronized articles. "
                "Manifest remains unchanged."
            )
            return

        self.hash_manager.update_manifest(
            current_articles,
            successful_ids=self.successful_ids
        )

        logging.info(
            "Manifest updated for %s article(s).",
            len(self.successful_ids)
        )

    # =====================================================
    # 11. PRINT SUMMARY
    # =====================================================

    def print_summary(self):
        logging.info("")
        logging.info("=" * 55)
        logging.info("DAILY SYNC RESULT")
        logging.info("=" * 55)

        logging.info("Added: %s", self.stats["added"])
        logging.info("Updated: %s", self.stats["updated"])
        logging.info("Skipped: %s", self.stats["skipped"])
        logging.info("Failed: %s", self.stats["failed"])

        logging.info(
            "Successfully synchronized: %s",
            len(self.successful_ids)
        )

        logging.info(
            "Cleanup pending: %s",
            len(self.cleanup_pending)
        )

        logging.info("Log file: %s", LOG_FILE)
        logging.info("=" * 55)

    # =====================================================
    # 12. RUN DAILY SYNC
    # =====================================================

    def run(self):
        """
        Execute the complete synchronization workflow.
        Prevent multiple instances from running simultaneously.
        """

        STATE_DIR.mkdir(parents=True, exist_ok=True)

        with LOCK_FILE.open("w", encoding="utf-8") as lock_file:
            try:
                fcntl.flock(
                    lock_file.fileno(),
                    fcntl.LOCK_EX | fcntl.LOCK_NB
                )

            except BlockingIOError:
                raise RuntimeError(
                    "Another Daily Sync process is already running."
                )

            try:
                logging.info("")
                logging.info("=" * 55)
                logging.info("STARTING DAILY SYNC")
                logging.info("=" * 55)

                # Step 1: Retry previous cleanup tasks.
                self.retry_cleanup()

                # Step 2: Fetch Zendesk articles.
                self.fetch_and_convert()

                # Step 3: Detect Added, Updated and Skipped.
                current_articles, changes = self.detect_changes()

                # Step 4: Upload new articles.
                self.process_added(changes)

                # Step 5: Upload updated articles.
                self.process_updated(changes)

                # Step 6: Update manifest for successful articles.
                self.update_manifest(current_articles)

                # Step 7: Print final result.
                self.print_summary()

            except Exception:
                logging.exception(
                    "Daily sync aborted due to a critical error."
                )
                raise

            finally:
                fcntl.flock(
                    lock_file.fileno(),
                    fcntl.LOCK_UN
                )


# =========================================================
# MAIN
# =========================================================

if __name__ == "__main__":
    setup_logging()

    sync = DailySync()
    sync.run()
