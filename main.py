import sys
try:
    from gui import YoutubeDownloaderApp
except ImportError as e:
    if "tkinter" in str(e).lower() or "_tkinter" in str(e).lower():
        print(
            "\nПомилка: Модуль 'tkinter' не знайдено.\n"
            "На системах Linux (Debian/Ubuntu) Tkinter не постачається разом з Python за замовчуванням.\n"
            "Будь ласка, встановіть його через системний пакетний менеджер:\n\n"
            "    sudo apt update && sudo apt install python3-tk\n",
            file=sys.stderr
        )
    else:
        print(f"Помилка імпорту модулів: {e}", file=sys.stderr)
    sys.exit(1)

def main() -> None:
    """Initialize and run the YouTube Downloader application."""
    try:
        app = YoutubeDownloaderApp()
        app.mainloop()
    except Exception as e:
        print(f"Критична помилка під час запуску програми: {e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
