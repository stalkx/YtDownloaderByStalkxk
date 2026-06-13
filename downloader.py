import os
import re
import threading
from typing import Callable, Any, Dict, Optional
import yt_dlp

class DownloadCancelledError(Exception):
    """Exception raised when a download is cancelled by the user."""
    pass

class YoutubeDownloader:
    """Handles downloading and conversion of YouTube videos using yt-dlp."""

    def __init__(self):
        self._cancel_requested = False
        self._lock = threading.Lock()

    def request_cancel(self) -> None:
        """Request that the active download be cancelled."""
        with self._lock:
            self._cancel_requested = True

    def _reset_cancel(self) -> None:
        """Reset the cancel request flag."""
        with self._lock:
            self._cancel_requested = False

    def is_cancelled(self) -> bool:
        """Check if cancel has been requested."""
        with self._lock:
            return self._cancel_requested

    @staticmethod
    def validate_url(url: str) -> bool:
        """
        Validate if the URL is a potentially valid YouTube URL.
        
        Args:
            url (str): The URL to validate.
            
        Returns:
            bool: True if valid, False otherwise.
        """
        if not url:
            return False
        # Match standard youtube and short url patterns
        youtube_regex = (
            r'(https?://)?(www\.)?'
            r'(youtube|youtu|youtube-nocookie)\.(com|be)/'
            r'(watch\?v=|embed/|v/|.+\?v=)?([^&=%\?]{11})'
        )
        # Also match playlists
        playlist_regex = r'(https?://)?(www\.)?(youtube|youtube-nocookie)\.com/playlist\?list=.+'
        
        return bool(re.match(youtube_regex, url)) or bool(re.match(playlist_regex, url))

    @staticmethod
    def _format_speed(bytes_per_sec: Optional[float]) -> str:
        """Format transfer speed in bytes/sec to human readable string."""
        if bytes_per_sec is None:
            return "N/A"
        for unit in ['B/s', 'KB/s', 'MB/s', 'GB/s']:
            if bytes_per_sec < 1024.0:
                return f"{bytes_per_sec:.2f} {unit}"
            bytes_per_sec /= 1024.0
        return f"{bytes_per_sec:.2f} TB/s"

    @staticmethod
    def _format_eta(seconds: Optional[int]) -> str:
        """Format ETA in seconds to MM:SS or HH:MM:SS."""
        if seconds is None:
            return "N/A"
        if seconds < 60:
            return f"{seconds}с"
        minutes = seconds // 60
        seconds = seconds % 60
        if minutes < 60:
            return f"{minutes:02d}:{seconds:02d}"
        hours = minutes // 60
        minutes = minutes % 60
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"

    def download(
        self,
        url: str,
        output_dir: str,
        format_type: str,  # "mp4" or "mp3"
        progress_callback: Callable[[Dict[str, Any]], None],
        status_callback: Callable[[str], None],
        success_callback: Callable[[str], None],
        error_callback: Callable[[str], None],
        playlist_items: Optional[str] = None,
        noplaylist: bool = False
    ) -> None:
        """
        Download a YouTube video or playlist. Runs synchronously, so should be called from a thread.
        
        Args:
            url (str): YouTube video/playlist URL.
            output_dir (str): Folder to save files in.
            format_type (str): "mp4" (video) or "mp3" (audio).
            progress_callback (Callable): Callback for progress updates (percentage, speed, eta).
            status_callback (Callable): Callback for text status updates.
            success_callback (Callable): Callback on successful download completion.
            error_callback (Callable): Callback on download failure.
            playlist_items (str): Optional 1-based indices comma-separated string for playlist downloads.
            noplaylist (bool): If True, force downloading only the single video from a combined URL.
        """
        self._reset_cancel()
        
        import urllib.parse as urllib_parse
        parsed = urllib_parse.urlparse(url)
        query = urllib_parse.parse_qs(parsed.query)
        if 'list' in query and not noplaylist:
            playlist_id = query['list'][0]
            if not (playlist_id.startswith('RD') or playlist_id.startswith('UL')):
                url = f"https://www.youtube.com/playlist?list={playlist_id}"

        if not self.validate_url(url):
            error_callback("Некоректне посилання на YouTube.")
            return

        if not os.path.exists(output_dir):
            try:
                os.makedirs(output_dir, exist_ok=True)
            except Exception as e:
                error_callback(f"Не вдалося створити директорію: {str(e)}")
                return

        def ydl_hook(d: Dict[str, Any]) -> None:
            if self.is_cancelled():
                raise DownloadCancelledError("Завантаження скасовано користувачем.")

            if d['status'] == 'downloading':
                downloaded = d.get('downloaded_bytes', 0)
                total = d.get('total_bytes') or d.get('total_bytes_estimate', 0)
                
                if total > 0:
                    percentage = (downloaded / total) * 100
                else:
                    # Fallback to percentage string parse if total is 0
                    pct_str = d.get('_percent_str', '0%').replace('%', '').strip()
                    try:
                        percentage = float(pct_str)
                    except ValueError:
                        percentage = 0.0

                speed = d.get('speed')
                eta = d.get('eta')
                
                speed_str = self._format_speed(speed)
                eta_str = self._format_eta(eta)
                
                progress_callback({
                    'percentage': percentage,
                    'speed': speed_str,
                    'eta': eta_str,
                    'filename': os.path.basename(d.get('filename', ''))
                })
            elif d['status'] == 'finished':
                status_callback("Завантаження файлу завершено. Обробка...")

        # Base yt-dlp configurations
        ydl_opts: Dict[str, Any] = {
            'outtmpl': os.path.join(output_dir, '%(title)s.%(ext)s'),
            'progress_hooks': [ydl_hook],
            'nocheckcertificate': True,
            'ignoreerrors': False,
            'logtostderr': False,
            'quiet': True,
            'no_warnings': True,
            # Socket and retry limits to prevent hanging
            'socket_timeout': 15,
            'retries': 3,
            'fragment_retries': 3,
            'extractor_retries': 3,
            'check_formats': False,
            # Common bypass and stability options
            'geo_bypass': True,
        }

        if playlist_items:
            ydl_opts['playlist_items'] = playlist_items
        if noplaylist:
            ydl_opts['noplaylist'] = True

        # Check if FFmpeg is available
        import shutil
        ffmpeg_available = shutil.which('ffmpeg') is not None

        # Configure formats
        if format_type == "mp3":
            if not ffmpeg_available:
                error_callback("Помилка: Для конвертації в MP3 потрібна утиліта FFmpeg. Будь ласка, встановіть FFmpeg у системі.")
                return
            ydl_opts.update({
                'format': 'bestaudio/best',
                'postprocessors': [{
                    'key': 'FFmpegExtractAudio',
                    'preferredcodec': 'mp3',
                    'preferredquality': '192',
                }],
            })
            status_callback("Аналіз посилання (Аудіо MP3)...")
        else:
            if not ffmpeg_available:
                status_callback("Увага: FFmpeg не знайдено. Відео буде завантажено в інтегрованій якості.")
                ydl_opts.update({
                    'format': 'best[ext=mp4]/best',
                })
            else:
                ydl_opts.update({
                    'format': 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best',
                    'merge_output_format': 'mp4',
                })
            status_callback("Аналіз посилання (Відео MP4)...")

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                # Extract info to get title/playlist info
                status_callback("Отримання інформації...")
                info = ydl.extract_info(url, download=False, process=False)
                
                if info and (info.get('_type') == 'playlist' or 'entries' in info):
                    # Playlist
                    title = info.get('title', 'Плейліст')
                    status_callback(f"Завантаження плейліста: {title}")
                else:
                    # Single video
                    title = info.get('title', 'Відео') if info else 'Відео'
                    status_callback(f"Завантаження: {title}")
                
                # Perform the download
                ydl.download([url])
                
            if self.is_cancelled():
                raise DownloadCancelledError("Завантаження скасовано.")
                
            success_callback(f"Успішно завантажено: {title}")

        except DownloadCancelledError as e:
            status_callback("Скасовано.")
            error_callback(str(e))
        except Exception as e:
            status_callback("Помилка завантаження.")
            error_str = str(e)
            # Make the error message user-friendly
            if "ffmpeg" in error_str.lower():
                error_callback("Помилка: потрібна утиліта FFmpeg для конвертації/об'єднання файлів. Будь ласка, встановіть FFmpeg.")
            else:
                # Extract clean error message from typical yt-dlp error string
                clean_err = re.sub(r'ERROR:\s*', '', error_str)
                error_callback(f"Помилка: {clean_err}")

    def fetch_metadata(self, url: str) -> dict:
        """
        Fetch flat metadata for a video or playlist.
        
        Args:
            url (str): YouTube URL.
            
        Returns:
            dict: Parsed metadata.
        """
        import urllib.parse as urllib_parse
        parsed = urllib_parse.urlparse(url)
        query = urllib_parse.parse_qs(parsed.query)
        if 'list' in query:
            playlist_id = query['list'][0]
            if not (playlist_id.startswith('RD') or playlist_id.startswith('UL')):
                url = f"https://www.youtube.com/playlist?list={playlist_id}"

        if not self.validate_url(url):
            raise ValueError("Некоректне посилання на YouTube.")
            
        ydl_opts = {
            'extract_flat': True,
            'skip_download': True,
            'nocheckcertificate': True,
            'quiet': True,
            'no_warnings': True,
            'socket_timeout': 10,
            'retries': 2,
        }
        
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            if not info:
                raise ValueError("Не вдалося отримати інформацію про відео/плейліст.")
                
            if info.get('_type') == 'playlist' or 'entries' in info:
                entries_raw = info.get('entries', [])
                entries_list = list(entries_raw)
                entries = []
                for i, entry in enumerate(entries_list):
                    if entry:
                        title = entry.get('title') or f"Відео {i+1}"
                        video_id = entry.get('id')
                        video_url = entry.get('url') or entry.get('webpage_url')
                        if not video_url and video_id:
                            video_url = f"https://www.youtube.com/watch?v={video_id}"
                        entries.append({
                            'index': i + 1,  # 1-based index
                            'title': title,
                            'url': video_url or ''
                        })
                return {
                    'type': 'playlist',
                    'title': info.get('title') or 'Плейліст',
                    'entries': entries
                }
            else:
                return {
                    'type': 'video',
                    'title': info.get('title') or 'Відео'
                }
