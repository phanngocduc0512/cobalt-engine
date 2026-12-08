
import logging
import sys

from src.sync.daily_sync import DailySync, setup_logging


def main() -> int:
    setup_logging()

    try:
        logging.info("Starting OptiBot Daily Sync...")

        sync = DailySync()
        sync.run()

        logging.info("OptiBot Daily Sync completed successfully.")
        return 0

    except Exception:
        logging.exception("OptiBot Daily Sync failed.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
