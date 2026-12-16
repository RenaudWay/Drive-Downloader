import os
import time
import tkinter as tk
from tkinter import ttk, filedialog, scrolledtext
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from google.auth.transport.requests import Request

# Request read-only access to Drive
SCOPES = ['https://www.googleapis.com/auth/drive.readonly']

class DriveDownloaderApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Drive Automation Pro")
        self.root.geometry("650x650")
        
        # Drive Folder ID
        ttk.Label(root, text="Google Drive Folder ID or Link:").pack(pady=(10, 0))
        self.folder_id_var = tk.StringVar()
        ttk.Entry(root, textvariable=self.folder_id_var, width=50).pack()
        
        # Destination Folder
        ttk.Label(root, text="Local Destination Folder:").pack(pady=(10, 0))
        dest_frame = ttk.Frame(root)
        dest_frame.pack()
        self.dest_folder_var = tk.StringVar()
        ttk.Entry(dest_frame, textvariable=self.dest_folder_var, width=40).pack(side=tk.LEFT, padx=5)
        ttk.Button(dest_frame, text="Browse", command=self.browse_dest).pack(side=tk.LEFT)
        
        # Concurrent Downloads
        ttk.Label(root, text="Concurrent Downloads (1-5):").pack(pady=(10, 0))
        self.concurrent_var = tk.IntVar(value=3)
        ttk.Spinbox(root, from_=1, to=5, textvariable=self.concurrent_var, width=5).pack()
        
        # Resume Checkbox
        self.resume_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(root, text="Resume interrupted downloads", variable=self.resume_var).pack(pady=10)
        
        # Start Button
        self.start_btn = ttk.Button(root, text="Start Download", command=self.start_thread)
        self.start_btn.pack(pady=5)

        # Graphical Progress Bar
        self.progress_label = ttk.Label(root, text="Ready")
        self.progress_label.pack()
        self.progress_bar = ttk.Progressbar(root, orient="horizontal", length=500, mode="determinate")
        self.progress_bar.pack(pady=(0, 10))
        
        # Log Output 
        self.log_area = scrolledtext.ScrolledText(root, width=75, height=12)
        self.log_area.pack(pady=5)
        
        # Live Active Downloads Tracker
        self.active_label = ttk.Label(root, text="Active Downloads: None", font=("Helvetica", 12), justify=tk.LEFT)
        self.active_label.pack(pady=(5, 10), fill=tk.X, padx=50)
        
        # Tracking Variables & Thread Locks
        self.lock = threading.Lock()
        self.auth_lock = threading.Lock()
        self.total_bytes = 0
        self.downloaded_bytes = 0
        self.speed_running = False
        self.last_speed_check_time = 0
        self.last_speed_check_bytes = 0
        self.current_speed_str = "0.0 MB/s"
        self.active_downloads = set()

    def log(self, message):
        self.root.after(0, self._append_log, message)

    def _append_log(self, message):
        self.log_area.insert(tk.END, message + "\n")
        self.log_area.see(tk.END)
        
    def add_active(self, file_name):
        with self.lock:
            self.active_downloads.add(file_name)
        self.root.after(0, self._update_active_label)

    def remove_active(self, file_name):
        with self.lock:
            self.active_downloads.discard(file_name)
        self.root.after(0, self._update_active_label)

    def _update_active_label(self):
        if not self.active_downloads:
            self.active_label.config(text="Active Downloads: None")
        else:
            files = "\n".join(f"▶ {f}" for f in sorted(self.active_downloads))
            self.active_label.config(text=f"Active Downloads:\n{files}")
        
    def update_progress(self, chunk_size):
        with self.lock:
            self.downloaded_bytes += chunk_size

    def _set_progress(self, percent):
        self.progress_bar['value'] = percent
        self.progress_label.config(text=f"Total Progress: {percent:.1f}%   |   Speed: {self.current_speed_str}")

    def calculate_speed(self):
        if not self.speed_running:
            return
            
        current_time = time.time()
        with self.lock:
            current_bytes = self.downloaded_bytes
            
        time_diff = current_time - self.last_speed_check_time
        if time_diff > 0:
            bytes_diff = current_bytes - self.last_speed_check_bytes
            speed_bps = bytes_diff / time_diff
            self.current_speed_str = f"{speed_bps / (1024 * 1024):.1f} MB/s"
            
        self.last_speed_check_time = current_time
        self.last_speed_check_bytes = current_bytes
        
        if self.total_bytes > 0:
            percent = (current_bytes / self.total_bytes) * 100
            self._set_progress(percent)
            
        self.root.after(1000, self.calculate_speed)

    def browse_dest(self):
        folder = filedialog.askdirectory()
        if folder:
            self.dest_folder_var.set(folder)

    def get_google_service(self):
        """Fetches a valid token, automatically resetting and re-authenticating if expired."""
        with self.auth_lock:
            creds = None
            if os.path.exists('token.json'):
                creds = Credentials.from_authorized_user_file('token.json', SCOPES)
            if not creds or not creds.valid:
                refreshed = False
                if creds and creds.expired and creds.refresh_token:
                    try:
                        creds.refresh(Request())
                        refreshed = True
                    except Exception:
                        self.log("Saved session expired. Opening browser to log in again...")
                        if os.path.exists('token.json'):
                            os.remove('token.json')
                        creds = None
                if not refreshed:
                    flow = InstalledAppFlow.from_client_secrets_file('credentials.json', SCOPES)
                    creds = flow.run_local_server(port=0)
                with open('token.json', 'w') as token:
                    token.write(creds.to_json())
            return build('drive', 'v3', credentials=creds), creds.token

    def download_file(self, file_id, file_name, file_size, dest_folder, resume_enabled):
        max_retries = 3
        
        for attempt in range(max_retries):
            file_path = os.path.join(dest_folder, file_name)
            mode = "wb"
            local_size = 0
            
            if os.path.exists(file_path):
                local_size = os.path.getsize(file_path)
                if local_size == file_size:
                    if attempt == 0: self.log(f"Skipped: {file_name} (Already complete)")
                    return
                elif local_size < file_size and resume_enabled:
                    if attempt == 0: self.log(f"Resuming download: {file_name} from {local_size / (1024*1024):.1f} MB")
                    mode = "ab"
                else:
                    if attempt == 0: self.log(f"Starting download: {file_name}")
                    with self.lock:
                        self.downloaded_bytes -= local_size
                    local_size = 0
            else:
                if attempt == 0: self.log(f"Starting download: {file_name}")
            
            try:
                _, access_token = self.get_google_service()
            except Exception:
                self.log(f"Authentication failed for {file_name}. Stopping thread.")
                return

            headers = {"Authorization": f"Bearer {access_token}"}
            if mode == "ab":
                headers["Range"] = f"bytes={local_size}-"
                
            url = f"https://www.googleapis.com/drive/v3/files/{file_id}?alt=media&supportsAllDrives=true&acknowledgeAbuse=true"
            
            if attempt == 0:
                self.add_active(file_name)
                
            try:
                with requests.get(url, headers=headers, stream=True, timeout=30) as r:
                    r.raise_for_status()
                    
                    with open(file_path, mode) as f:
                        for chunk in r.iter_content(chunk_size=1024 * 1024): 
                            if chunk: 
                                f.write(chunk)
                                self.update_progress(len(chunk))
                                        
                self.log(f"Finished downloading: {file_name}")
                self.remove_active(file_name)
                return
                
            except Exception:
                self.log(f"Network interruption on {file_name} (Attempt {attempt + 1}/{max_retries})")
                if mode == "ab":
                    resume_enabled = False 
                time.sleep(3)
                
        self.log(f"Failed to complete {file_name}. Please restart the app later.")
        self.remove_active(file_name)

    def process_downloads(self):
        raw_input = self.folder_id_var.get().strip()
        # Extract folder ID if a full Drive URL was pasted
        if "folders/" in raw_input:
            folder_id = raw_input.split("folders/")[1].split("?")[0].split("/")[0]
        else:
            folder_id = raw_input
            
        dest_folder = self.dest_folder_var.get().strip()
        
        if not folder_id or not dest_folder:
            self.log("Error: Please provide both Folder ID and Destination.")
            return

        self.start_btn.config(state=tk.DISABLED)
        try:
            service, _ = self.get_google_service()
            self.log("Authenticated successfully. Fetching file list...")
            
            query = f"'{folder_id}' in parents and trashed=false"
            
            items = []
            page_token = None
            while True:
                results = service.files().list(
                    q=query, 
                    pageSize=1000,
                    fields="nextPageToken, files(id, name, size)", 
                    includeItemsFromAllDrives=True, 
                    supportsAllDrives=True,
                    pageToken=page_token
                ).execute()
                
                items.extend(results.get('files', []))
                page_token = results.get('nextPageToken', None)
                if not page_token:
                    break 
            
            if not items:
                self.log("No files found in the specified folder.")
                return
            
            self.total_bytes = 0
            self.downloaded_bytes = 0
            for item in items:
                if 'size' in item:
                    f_size = int(item['size'])
                    self.total_bytes += f_size
                    
                    f_path = os.path.join(dest_folder, item['name'])
                    if os.path.exists(f_path):
                        l_size = os.path.getsize(f_path)
                        if l_size > f_size: l_size = f_size
                        self.downloaded_bytes += l_size

            initial_percent = (self.downloaded_bytes / self.total_bytes * 100) if self.total_bytes else 0
            self.root.after(0, self._set_progress, initial_percent)
            
            self.log(f"Found {len(items)} total files across all pages. Starting downloads...")
            
            self.speed_running = True
            self.last_speed_check_time = time.time()
            self.last_speed_check_bytes = self.downloaded_bytes
            self.root.after(1000, self.calculate_speed)
            
            workers = self.concurrent_var.get()
            with ThreadPoolExecutor(max_workers=workers) as executor:
                futures = []
                for item in items:
                    if 'size' in item:
                        futures.append(executor.submit(
                            self.download_file, 
                            item['id'], item['name'], int(item['size']), 
                            dest_folder, self.resume_var.get()
                        ))
                
                for future in as_completed(futures):
                    future.result() 
                    
            self.log("All downloads finished.")
            self.root.after(0, lambda: self.progress_label.config(text="All downloads finished!"))
        except Exception as e:
            self.log(f"Process failed: {e}")
        finally:
            self.speed_running = False
            self.start_btn.config(state=tk.NORMAL)

    def start_thread(self):
        threading.Thread(target=self.process_downloads, daemon=True).start()

if __name__ == "__main__":
    root = tk.Tk()
    app = DriveDownloaderApp(root)
    root.mainloop()