import json
import os
import shutil
import threading
import time
from datetime import datetime
from tkinter import filedialog, messagebox
from typing import Optional, List, Dict, Any
import customtkinter as ctk
from downloader import YoutubeDownloader

# Configure customtkinter appearance and theme
ctk.set_appearance_mode("System")  # Options: "System", "Dark", "Light"
ctk.set_default_color_theme("blue")  # Options: "blue", "green", "dark-blue"


class YoutubeDownloaderApp(ctk.CTk):
    """Modern CustomTkinter GUI for YouTube Downloader."""

    def __init__(self) -> None:
        super().__init__()

        self.title("YouTube Downloader")
        self.geometry("780x720")
        self.minsize(700, 600)

        # Initialize downloader and variables
        self.downloader = YoutubeDownloader()
        self.download_thread: Optional[threading.Thread] = None
        self._analysis_timer: Optional[str] = None

        # Playlist tracking variables
        self.playlist_checkboxes: List[ctk.CTkCheckBox] = []
        self.playlist_vars: List[ctk.StringVar] = []
        self.playlist_entries: List[Dict[str, Any]] = []
        self.last_analyzed_url: str = ""
        self.analysis_failed: bool = False
        self.analyzing_url: str = ""

        # Load configuration
        self.config_path = "config.json"
        self.config = self._load_config()

        # GUI elements setup
        self._setup_layout()

        # Load values from config
        self._apply_config()

    def _load_config(self) -> dict:
        """Load configuration from config.json."""
        default_dir = os.path.join(os.path.expanduser("~"), "Downloads")
        if not os.path.exists(default_dir):
            default_dir = os.getcwd()

        default_config = {
            "output_dir": default_dir,
            "format": "MP4 (Відео)",
            "theme": "System"
        }

        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    # Merge with default to ensure all keys exist
                    default_config.update(loaded)
            except Exception:
                pass
        return default_config

    def _save_config(self) -> None:
        """Save current configuration to config.json."""
        self.config["output_dir"] = self.path_entry.get()
        self.config["format"] = self.format_dropdown.get()
        self.config["theme"] = self.theme_dropdown.get()
        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.config, f, ensure_ascii=False, indent=4)
        except Exception:
            pass

    def _apply_config(self) -> None:
        """Apply the configuration values to widgets."""
        self.path_entry.insert(0, self.config.get("output_dir", ""))
        self.format_dropdown.set(self.config.get("format", "MP4 (Відео)"))
        self.theme_dropdown.set(self.config.get("theme", "System"))
        ctk.set_appearance_mode(self.config.get("theme", "System"))

    def _setup_layout(self) -> None:
        """Create and place GUI widgets."""
        # Main Grid Config
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(6, weight=1)  # Log console gets expanded

        # Check for FFmpeg availability
        self.ffmpeg_available = shutil.which('ffmpeg') is not None

        # 0. FFmpeg Warning Banner (Only gridded if FFmpeg is missing)
        if not self.ffmpeg_available:
            self.warning_frame = ctk.CTkFrame(
                self, 
                fg_color=("#ffebeb", "#3a1f1d"), 
                border_color=("#d9534f", "#d9534f"), 
                border_width=1
            )
            self.warning_frame.grid(row=0, column=0, padx=20, pady=(15, 5), sticky="ew")
            self.warning_frame.grid_columnconfigure(0, weight=1)
            
            warning_label = ctk.CTkLabel(
                self.warning_frame,
                text="⚠️ Увага: FFmpeg не знайдено у системі.\nКонвертація в MP3 та об'єднання відео високої якості недоступні.",
                text_color=("#d9534f", "#ff8884"),
                font=ctk.CTkFont(size=12, weight="bold")
            )
            warning_label.grid(row=0, column=0, padx=15, pady=10, sticky="ew")

        # 1. Header Frame
        header_frame = ctk.CTkFrame(self, fg_color="transparent")
        header_frame.grid(row=1, column=0, padx=20, pady=(15, 10), sticky="ew")
        header_frame.grid_columnconfigure(0, weight=1)

        title_label = ctk.CTkLabel(
            header_frame, 
            text="YouTube Downloader", 
            font=ctk.CTkFont(size=26, weight="bold")
        )
        title_label.grid(row=0, column=0, sticky="w")

        subtitle_label = ctk.CTkLabel(
            header_frame, 
            text="Завантажуйте відео та аудіо швидко і без реклами",
            font=ctk.CTkFont(size=13),
            text_color="gray"
        )
        subtitle_label.grid(row=1, column=0, sticky="w", pady=(2, 0))

        # Theme Selector in Header
        theme_frame = ctk.CTkFrame(header_frame, fg_color="transparent")
        theme_frame.grid(row=0, column=1, rowspan=2, sticky="ne")
        theme_label = ctk.CTkLabel(theme_frame, text="Тема:", font=ctk.CTkFont(size=11))
        theme_label.pack(side="left", padx=5)
        self.theme_dropdown = ctk.CTkComboBox(
            theme_frame, 
            values=["System", "Dark", "Light"], 
            width=100,
            command=self._change_theme
        )
        self.theme_dropdown.pack(side="left")

        # 2. Input Frame (URL)
        url_frame = ctk.CTkFrame(self)
        url_frame.grid(row=2, column=0, padx=20, pady=10, sticky="ew")
        url_frame.grid_columnconfigure(0, weight=1)

        url_label = ctk.CTkLabel(url_frame, text="Посилання YouTube (Відео або Плейліст):", font=ctk.CTkFont(weight="bold"))
        url_label.grid(row=0, column=0, columnspan=3, padx=15, pady=(10, 2), sticky="w")

        self.url_var = ctk.StringVar()
        self.url_var.trace_add("write", self._on_url_changed)

        self.url_entry = ctk.CTkEntry(
            url_frame, 
            placeholder_text="https://www.youtube.com/watch?v=...",
            textvariable=self.url_var
        )
        self.url_entry.grid(row=1, column=0, padx=(15, 5), pady=(0, 15), sticky="ew")

        paste_btn = ctk.CTkButton(url_frame, text="Вставити", width=80, command=self._paste_url)
        paste_btn.grid(row=1, column=1, padx=5, pady=(0, 15))

        clear_btn = ctk.CTkButton(
            url_frame, 
            text="Очистити", 
            width=80, 
            fg_color="gray", 
            hover_color="#555555",
            command=self._clear_url
        )
        clear_btn.grid(row=1, column=2, padx=(5, 15), pady=(0, 15))

        # 3. Settings Frame (Format & Output Directory)
        settings_frame = ctk.CTkFrame(self)
        settings_frame.grid(row=3, column=0, padx=20, pady=10, sticky="ew")
        settings_frame.grid_columnconfigure(0, weight=1)
        settings_frame.grid_columnconfigure(1, weight=2)

        # Left Column: Format Choice
        format_frame = ctk.CTkFrame(settings_frame, fg_color="transparent")
        format_frame.grid(row=0, column=0, padx=15, pady=15, sticky="nsew")
        
        format_label = ctk.CTkLabel(format_frame, text="Формат:", font=ctk.CTkFont(weight="bold"))
        format_label.pack(anchor="w", pady=(0, 5))
        
        self.format_dropdown = ctk.CTkComboBox(
            format_frame, 
            values=["MP4 (Відео)", "MP3 (Аудіо)"],
            state="readonly"
        )
        self.format_dropdown.pack(fill="x")

        # Right Column: Path Selection
        path_frame = ctk.CTkFrame(settings_frame, fg_color="transparent")
        path_frame.grid(row=0, column=1, padx=15, pady=15, sticky="nsew")
        path_frame.grid_columnconfigure(0, weight=1)

        path_label = ctk.CTkLabel(path_frame, text="Папка збереження:", font=ctk.CTkFont(weight="bold"))
        path_label.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 5))

        self.path_entry = ctk.CTkEntry(path_frame)
        self.path_entry.grid(row=1, column=0, sticky="ew", padx=(0, 10))

        browse_btn = ctk.CTkButton(path_frame, text="Огляд...", width=80, command=self._browse_directory)
        browse_btn.grid(row=1, column=1, sticky="e")

        # 4. Playlist Selection Frame (hidden by default)
        self.playlist_frame = ctk.CTkFrame(self)
        self.playlist_frame.grid_columnconfigure(0, weight=1)
        self.playlist_frame.grid_rowconfigure(1, weight=1)

        playlist_header_frame = ctk.CTkFrame(self.playlist_frame, fg_color="transparent")
        playlist_header_frame.grid(row=0, column=0, padx=15, pady=8, sticky="ew")

        self.playlist_title_label = ctk.CTkLabel(
            playlist_header_frame, 
            text="Відео в плейлісті (0):", 
            font=ctk.CTkFont(weight="bold")
        )
        self.playlist_title_label.pack(side="left")

        select_all_btn = ctk.CTkButton(
            playlist_header_frame, 
            text="Вибрати все", 
            width=80, 
            height=24,
            command=self._select_all_playlist
        )
        select_all_btn.pack(side="right", padx=5)

        deselect_all_btn = ctk.CTkButton(
            playlist_header_frame, 
            text="Зняти все", 
            width=80, 
            height=24,
            command=self._deselect_all_playlist
        )
        deselect_all_btn.pack(side="right", padx=5)

        self.playlist_scrollable = ctk.CTkScrollableFrame(self.playlist_frame, height=140)
        self.playlist_scrollable.grid(row=1, column=0, padx=15, pady=(0, 10), sticky="nsew")

        # 5. Progress and Controls Frame
        self.action_frame = ctk.CTkFrame(self)
        self.action_frame.grid(row=5, column=0, padx=20, pady=10, sticky="ew")
        self.action_frame.grid_columnconfigure(0, weight=1)

        # Download / Cancel Button
        self.download_btn = ctk.CTkButton(
            self.action_frame, 
            text="Завантажити", 
            font=ctk.CTkFont(size=16, weight="bold"),
            height=45,
            command=self._toggle_download
        )
        self.download_btn.grid(row=0, column=0, padx=15, pady=15, sticky="ew")

        # Progress elements (Initially hidden/compact)
        self.progress_bar = ctk.CTkProgressBar(self.action_frame)
        self.progress_bar.set(0)
        
        self.stats_label = ctk.CTkLabel(
            self.action_frame, 
            text="Швидкість: -- | Залишилось: -- | Прогрес: 0.0%",
            font=ctk.CTkFont(size=12)
        )
        self.filename_label = ctk.CTkLabel(
            self.action_frame, 
            text="", 
            font=ctk.CTkFont(size=11, slant="italic"),
            text_color="gray"
        )

        # 6. Log Console (Scrollable Textbox)
        log_frame = ctk.CTkFrame(self)
        log_frame.grid(row=6, column=0, padx=20, pady=(10, 20), sticky="nsew")
        log_frame.grid_columnconfigure(0, weight=1)
        log_frame.grid_rowconfigure(1, weight=1)

        console_label = ctk.CTkLabel(log_frame, text="Журнал подій:", font=ctk.CTkFont(weight="bold"))
        console_label.grid(row=0, column=0, padx=15, pady=(5, 2), sticky="w")

        self.log_textbox = ctk.CTkTextbox(log_frame, state="disabled")
        self.log_textbox.grid(row=1, column=0, padx=15, pady=(0, 15), sticky="nsew")

    # --- Actions ---
    def _change_theme(self, choice: str) -> None:
        """Handle UI theme dropdown selection."""
        ctk.set_appearance_mode(choice)
        self._save_config()

    def _paste_url(self) -> None:
        """Paste URL from clipboard."""
        try:
            clipboard = self.clipboard_get()
            if clipboard:
                self.url_entry.delete(0, "end")
                self.url_entry.insert(0, clipboard.strip())
                self.log("Посилання вставлено з буфера обміну.")
        except Exception:
            self.log("Не вдалося отримати вміст буфера обміну.", is_error=True)

    def _clear_url(self) -> None:
        """Clear the URL input field."""
        self.url_entry.delete(0, "end")
        self._clear_playlist_ui()

    def _browse_directory(self) -> None:
        """Open a directory browser dialog."""
        current_dir = self.path_entry.get()
        selected_dir = filedialog.askdirectory(initialdir=current_dir)
        if selected_dir:
            self.path_entry.delete(0, "end")
            self.path_entry.insert(0, selected_dir)
            self._save_config()
            self.log(f"Змінено директорію збереження: {selected_dir}")

    def log(self, message: str, is_error: bool = False) -> None:
        """Add a message to the logging textbox."""
        timestamp = datetime.now().strftime("[%H:%M:%S]")
        tag = " [Помилка]" if is_error else ""
        formatted_message = f"{timestamp}{tag} {message}\n"

        self.log_textbox.configure(state="normal")
        self.log_textbox.insert("end", formatted_message)
        self.log_textbox.see("end")
        self.log_textbox.configure(state="disabled")

    # --- URL Change & Analysis Detection ---
    def _on_url_changed(self, *args) -> None:
        """Debounced URL check when input changes."""
        if self._analysis_timer:
            self.after_cancel(self._analysis_timer)
        self._analysis_timer = self.after(600, self._start_analysis)

    def _start_analysis(self) -> None:
        url = self.url_entry.get().strip()
        if not url:
            self._clear_playlist_ui()
            return

        if url == self.last_analyzed_url:
            # Already analyzed this URL
            return

        if self.downloader.validate_url(url):
            self.last_analyzed_url = url
            self.analysis_failed = False
            self.analyzing_url = url
            self.log("Аналіз посилання (Автовизначення типу)...")
            self.download_btn.configure(state="disabled", text="Аналіз посилання...")
            threading.Thread(target=self._async_fetch_metadata, args=(url,), daemon=True).start()
        else:
            self._clear_playlist_ui()

    def _async_fetch_metadata(self, url: str) -> None:
        try:
            meta = self.downloader.fetch_metadata(url)
            self.after(0, self._on_metadata_fetched, meta)
        except Exception as e:
            self.after(0, self._on_metadata_error, str(e))

    def _on_metadata_fetched(self, meta: dict) -> None:
        self.analyzing_url = ""
        self.analysis_failed = False
        self.download_btn.configure(state="normal", text="Завантажити")
        
        if meta.get("type") == "playlist":
            self.log(f"Знайдено плейліст: '{meta['title']}' ({len(meta['entries'])} відео)")
            self._populate_playlist_ui(meta)
        else:
            self.log(f"Знайдено відео: '{meta['title']}'")
            self._clear_playlist_ui()

    def _on_metadata_error(self, err_msg: str) -> None:
        self.analyzing_url = ""
        self.analysis_failed = True
        self.download_btn.configure(state="normal", text="Завантажити")
        self.log(f"Помилка аналізу посилання: {err_msg}", is_error=True)
        self._clear_playlist_ui()

    # --- Playlist UI Handling ---
    def _populate_playlist_ui(self, meta: dict) -> None:
        """Render playlist items inside scrollable frame with checkboxes."""
        self._clear_playlist_ui()

        self.playlist_entries = meta.get("entries", [])
        self.playlist_title_label.configure(text=f"Відео в плейлісті ({len(self.playlist_entries)}):")

        for entry in self.playlist_entries:
            var = ctk.StringVar(value="on")
            cb = ctk.CTkCheckBox(
                self.playlist_scrollable,
                text=f"{entry['index']}. {entry['title']}",
                variable=var,
                onvalue="on",
                offvalue="off"
            )
            cb.pack(fill="x", padx=10, pady=4, anchor="w")
            self.playlist_checkboxes.append(cb)
            self.playlist_vars.append(var)

        # Show playlist frame in UI
        self.playlist_frame.grid(row=4, column=0, padx=20, pady=10, sticky="ew")

    def _clear_playlist_ui(self) -> None:
        """Hide playlist selection frame and clear children."""
        self.playlist_frame.grid_forget()

        for cb in self.playlist_checkboxes:
            cb.destroy()

        self.playlist_checkboxes.clear()
        self.playlist_vars.clear()
        self.playlist_entries.clear()

    def _select_all_playlist(self) -> None:
        """Check all checkboxes in the playlist."""
        for var in self.playlist_vars:
            var.set("on")

    def _deselect_all_playlist(self) -> None:
        """Uncheck all checkboxes in the playlist."""
        for var in self.playlist_vars:
            var.set("off")

    # --- Download Lifecycle ---
    def _toggle_download(self) -> None:
        """Toggle download start or cancellation depending on application state."""
        # If thread is active, then we want to cancel the download
        if self.download_thread and self.download_thread.is_alive():
            self.downloader.request_cancel()
            self.log("Надіслано запит на скасування завантаження...")
            self.download_btn.configure(state="disabled", text="Скасування...")
            return

        # Prepare parameters
        url = self.url_entry.get().strip()
        output_dir = self.path_entry.get().strip()
        format_raw = self.format_dropdown.get()
        format_type = "mp3" if "MP3" in format_raw else "mp4"

        # Basic validations
        if not url:
            messagebox.showerror("Помилка", "Введіть посилання на YouTube.")
            return
        if not self.downloader.validate_url(url):
            messagebox.showerror("Помилка", "Некоректне або непідтримуване посилання YouTube.")
            return
        if not output_dir:
            messagebox.showerror("Помилка", "Виберіть папку збереження.")
            return

        # Check if URL contains playlist parameters
        is_playlist_url = "list=" in url or "/playlist" in url
        playlist_frame_visible = bool(self.playlist_frame.winfo_manager())

        if is_playlist_url and not playlist_frame_visible:
            # Check if we are currently analyzing it in background
            if self.analyzing_url == url:
                self.log("Будь ласка, зачекайте завершення аналізу посилання...")
                return

            # If we haven't analyzed it yet, analyze it now
            if url != self.last_analyzed_url:
                self.log("Виявлено посилання на плейліст. Завантаження метаданих списку...")
                self.download_btn.configure(state="disabled", text="Аналіз плейліста...")
                
                def fetch_and_show():
                    try:
                        meta = self.downloader.fetch_metadata(url)
                        def update_ui():
                            self.analyzing_url = ""
                            self.analysis_failed = False
                            self.download_btn.configure(state="normal", text="Завантажити")
                            if meta.get("type") == "playlist":
                                self._populate_playlist_ui(meta)
                                self.log("Плейліст завантажено. Виберіть відео та натисніть 'Завантажити'.")
                                messagebox.showinfo("Плейліст знайдено", "Будь ласка, виберіть відео для завантаження зі списку нижче та натисніть кнопку 'Завантажити' знову.")
                            else:
                                self._start_download_thread(url, output_dir, format_type, noplaylist=True)
                        self.after(0, update_ui)
                    except Exception as e:
                        def handle_err():
                            self.analyzing_url = ""
                            self.analysis_failed = True
                            self.download_btn.configure(state="normal", text="Завантажити")
                            self.log(f"Помилка аналізу плейліста: {e}", is_error=True)
                            self._prompt_playlist_fallback(url, output_dir, format_type, str(e))
                        self.after(0, handle_err)

                self.last_analyzed_url = url
                self.analyzing_url = url
                threading.Thread(target=fetch_and_show, daemon=True).start()
                return

            # If we already analyzed it and it failed, show the fallback prompt directly
            if self.analysis_failed:
                self._prompt_playlist_fallback(url, output_dir, format_type, "Не вдалося зчитати список відео плейліста.")
                return

        # Gather playlist selection items if playlist frame is visible
        playlist_items = None
        if playlist_frame_visible:
            selected_indices = []
            for i, var in enumerate(self.playlist_vars):
                if var.get() == "on":
                    selected_indices.append(str(self.playlist_entries[i]['index']))
            
            if not selected_indices:
                messagebox.showerror("Помилка", "Виберіть хоча б одне відео зі списку плейліста.")
                return
            
            playlist_items = ",".join(selected_indices)

        self._start_download_thread(url, output_dir, format_type, playlist_items=playlist_items)

    def _prompt_playlist_fallback(self, url: str, output_dir: str, format_type: str, error_msg: str) -> None:
        """Prompt user with fallback options if playlist metadata extraction fails."""
        import urllib.parse as urllib_parse
        parsed = urllib_parse.urlparse(url)
        query = urllib_parse.parse_qs(parsed.query)
        has_video_id = 'v' in query or '/watch' in parsed.path or 'youtu.be' in parsed.netloc

        if has_video_id:
            ans = messagebox.askyesnocancel(
                "Вибір завантаження",
                f"Не вдалося отримати список відео плейліста.\n"
                f"Помилка: {error_msg}\n\n"
                "Натисніть 'Так' (Yes), щоб завантажити лише ОДНЕ поточне відео.\n"
                "Натисніть 'Ні' (No), щоб завантажити ВЕСЬ плейліст повністю.\n"
                "Натисніть 'Скасувати' (Cancel), щоб скасувати завантаження."
            )
            if ans is True:
                self.log("Вибрано завантаження одного відео.")
                self._start_download_thread(url, output_dir, format_type, noplaylist=True)
            elif ans is False:
                self.log("Вибрано завантаження всього плейліста.")
                self._start_download_thread(url, output_dir, format_type, noplaylist=False)
        else:
            ans = messagebox.askyesno(
                "Вибір завантаження",
                f"Не вдалося отримати список відео плейліста.\n"
                f"Помилка: {error_msg}\n\n"
                "Бажаєте завантажити весь плейліст повністю?"
            )
            if ans:
                self.log("Вибрано завантаження всього плейліста.")
                self._start_download_thread(url, output_dir, format_type, noplaylist=False)

    def _start_download_thread(
        self,
        url: str,
        output_dir: str,
        format_type: str,
        playlist_items: Optional[str] = None,
        noplaylist: bool = False
    ) -> None:
        """Start the background downloading thread with updated UI states."""
        # Save config on starting download
        self._save_config()

        # Update UI state
        self.download_btn.configure(text="Скасувати завантаження", fg_color="#d9534f", hover_color="#c9302c")
        self.progress_bar.set(0)
        self.progress_bar.grid(row=1, column=0, padx=15, pady=(5, 5), sticky="ew")
        self.stats_label.grid(row=2, column=0, padx=15, pady=(2, 2), sticky="w")
        self.filename_label.grid(row=3, column=0, padx=15, pady=(2, 10), sticky="w")
        self.stats_label.configure(text="Швидкість: -- | Залишилось: -- | Прогрес: 0.0%")
        self.filename_label.configure(text="")

        # Start background download thread
        self.download_thread = threading.Thread(
            target=self.downloader.download,
            args=(
                url,
                output_dir,
                format_type,
                self._progress_callback_safe,
                self._status_callback_safe,
                self._success_callback_safe,
                self._error_callback_safe,
                playlist_items,
                noplaylist
            ),
            daemon=True
        )
        self.download_thread.start()

    # --- Safe Thread-to-GUI Callbacks ---
    def _progress_callback_safe(self, data: dict) -> None:
        self.after(0, self._handle_progress, data)

    def _status_callback_safe(self, status: str) -> None:
        self.after(0, self._handle_status, status)

    def _success_callback_safe(self, message: str) -> None:
        self.after(0, self._handle_success, message)

    def _error_callback_safe(self, error: str) -> None:
        self.after(0, self._handle_error, error)

    # --- UI Event Handlers (run in Main Thread) ---
    def _handle_progress(self, data: dict) -> None:
        pct = data.get("percentage", 0.0)
        speed = data.get("speed", "N/A")
        eta = data.get("eta", "N/A")
        filename = data.get("filename", "")

        self.progress_bar.set(pct / 100.0)
        self.stats_label.configure(
            text=f"Швидкість: {speed} | Залишилось: {eta} | Прогрес: {pct:.1f}%"
        )
        if filename:
            self.filename_label.configure(text=f"Файл: {filename}")

    def _handle_status(self, status: str) -> None:
        self.log(status)

    def _handle_success(self, message: str) -> None:
        self.log(message)
        self._reset_action_ui()
        messagebox.showinfo("Успіх", message)

    def _handle_error(self, error: str) -> None:
        self.log(error, is_error=True)
        self._reset_action_ui()
        # If download was cancelled, don't show error box, just notification
        if "скасовано" in error.lower() or "cancelled" in error.lower():
            messagebox.showinfo("Скасовано", "Завантаження було скасовано користувачем.")
        else:
            messagebox.showerror("Помилка", error)

    def _reset_action_ui(self) -> None:
        """Reset the Action/Download button state and hide progress views."""
        # Restore button appearance
        self.download_btn.configure(
            text="Завантажити", 
            fg_color=ctk.ThemeManager.theme["CTkButton"]["fg_color"],
            hover_color=ctk.ThemeManager.theme["CTkButton"]["hover_color"],
            state="normal"
        )
        # Hide progress elements
        self.progress_bar.grid_forget()
        self.stats_label.grid_forget()
        self.filename_label.grid_forget()
