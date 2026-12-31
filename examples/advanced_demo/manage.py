"""Discovery fixture; this synthetic project is not a runnable application."""
import os
if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.production")
