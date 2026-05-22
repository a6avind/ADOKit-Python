import os
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from modules.azcli import AzCli


class DownloadManager:
    def __init__(self, base_dir="downloads", org_name=None):
        self.base_dir = base_dir
        self.org_name = org_name
        self.session_dir = None
        self._download_timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self._log_lock = threading.Lock()
        self._create_structure()

    def _create_structure(self):
        try:
            if not os.path.exists(self.base_dir):
                os.makedirs(self.base_dir)
            timestamp = self._get_timestamp()

            if self.org_name:
                if "dev.azure.com" in self.org_name:
                    org_name = (
                        self.org_name.replace("https://dev.azure.com/", "")
                        .replace("https://", "")
                        .replace("dev.azure.com/", "")
                    )
                    org_name = org_name.split("/")[0] if "/" in org_name else org_name
                else:
                    org_name = self.org_name
                folder_name = f"{org_name}_{timestamp}"
            else:
                folder_name = f"session_{timestamp}"

            self.session_dir = os.path.join(self.base_dir, folder_name)
            os.makedirs(self.session_dir, exist_ok=True)
            self.dirs = {
                "secrets": os.path.join(self.session_dir, "secrets"),
                "files": os.path.join(self.session_dir, "files"),
                "logs": os.path.join(self.session_dir, "logs"),
                "reports": os.path.join(self.session_dir, "reports"),
                "exports": os.path.join(self.session_dir, "exports"),
                "temp": os.path.join(self.session_dir, "temp"),
                "pipeline_yaml": os.path.join(self.session_dir, "pipeline_yaml"),
            }
        except Exception as e:
            print(f"ERROR: Failed to create download directories: {e}")

    def get_download_path(self, file_type="temp", filename=None):
        if file_type not in self.dirs:
            file_type = "temp"
        if not filename:
            timestamp = self._get_timestamp()
            filename = f"download_{timestamp}"

        dir_path = self.dirs[file_type]
        if not os.path.exists(dir_path):
            os.makedirs(dir_path, exist_ok=True)

        target_path = os.path.join(dir_path, filename)
        abs_session_dir = os.path.abspath(self.session_dir)
        abs_target_path = os.path.abspath(target_path)
        if not abs_target_path.startswith(abs_session_dir + os.sep) and abs_target_path != abs_session_dir:
            raise ValueError(f"Path traversal detected: {filename} tries to escape session directory.")

        return abs_target_path

    def save_file(self, content, filename, file_type="temp", encoding="utf-8"):
        try:
            file_path = self.get_download_path(file_type, filename)
            abs_session_dir = os.path.abspath(self.session_dir)
            abs_file_path = os.path.abspath(file_path)
            if not abs_file_path.startswith(abs_session_dir + os.sep) and abs_file_path != abs_session_dir:
                raise ValueError(f"Path traversal detected: {filename} tries to escape session directory.")

            if isinstance(content, str):
                with open(file_path, "w", encoding=encoding) as f:
                    f.write(content)
            elif isinstance(content, bytes):
                with open(file_path, "wb") as f:
                    f.write(content)
            else:
                with open(file_path, "w", encoding=encoding) as f:
                    json.dump(content, f, indent=2, ensure_ascii=False)
            print(f"INFO: File saved to: {file_path}")
            return file_path
        except Exception as e:
            print(f"ERROR: Failed to save file {filename}: {e}")
            return None

    def save_secrets(self, secrets_data, project_name=None):
        try:
            if not secrets_data:
                return None

            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            project_suffix = f"_{project_name}" if project_name else ""

            json_file = f"secrets{project_suffix}_{timestamp}.json"
            json_path = self.save_file(secrets_data, json_file, "secrets")
            txt_file = f"secrets{project_suffix}_{timestamp}.txt"
            txt_content = self._format_secrets_text(secrets_data, project_name)
            txt_path = self.save_file(txt_content, txt_file, "secrets")
            print(f"[SUCCESS] Secrets saved for project: {project_name or 'Unknown'}")
            return {"json": json_path, "txt": txt_path}

        except Exception as e:
            print(f"ERROR: Failed to save secrets: {e}")
            return None

    def save_search_results(self, results, search_term, project_name=None):
        try:
            if not results:
                return None

            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            project_suffix = f"_{project_name}" if project_name else ""
            term_suffix = f"_{search_term.replace(' ', '_')}" if search_term else ""

            json_file = f"search_results{project_suffix}{term_suffix}_{timestamp}.json"
            json_path = self.save_file(results, json_file, "files")
            return {"json": json_path}

        except Exception as e:
            print(f"ERROR: Failed to save search results: {e}")
            return None

    def save_pipeline_logs(self, logs_data, project_name=None):
        try:
            if not logs_data:
                return None

            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            project_suffix = f"_{project_name}" if project_name else ""

            json_file = f"pipeline_logs{project_suffix}_{timestamp}.json"
            json_path = self.save_file(logs_data, json_file, "logs")
            return {"json": json_path}

        except Exception as e:
            print(f"ERROR: Failed to save pipeline logs: {e}")
            return None

    def save_report(self, report_data, report_type="general", project_name=None):
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            project_suffix = f"_{project_name}" if project_name else ""

            json_file = f"{report_type}_report{project_suffix}_{timestamp}.json"
            json_path = self.save_file(report_data, json_file, "reports")
            return {"json": json_path}

        except Exception as e:
            print(f"ERROR: Failed to save report: {e}")
            return None

    def _format_secrets_text(self, secrets_data, project_name=None):
        content = []
        content.append("=" * 80)
        content.append("EXTRACTED SECRETS")
        content.append("=" * 80)
        if project_name:
            content.append(f"Project: {project_name}")
        content.append(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        content.append(f"Total Secrets: {len(secrets_data)}")
        content.append("-" * 80)

        for i, secret in enumerate(secrets_data, 1):
            secret_type = secret.get("type", "Unknown")
            secret_value = secret.get("value", "")
            secret_source = secret.get("source", "Unknown")

            content.append(f"Secret #{i}:")
            content.append(f"  Type: {secret_type}")
            content.append(f"  Source: {secret_source}")
            content.append(f"  Value: {secret_value}")
            content.append("-" * 40)

        return "\n".join(content)

    def get_session_summary(self):
        try:
            summary = {
                "session_dir": self.session_dir,
                "directories": {},
                "total_files": 0,
            }

            for dir_type, dir_path in self.dirs.items():
                if os.path.exists(dir_path):
                    files = os.listdir(dir_path)
                    summary["directories"][dir_type] = {
                        "path": dir_path,
                        "file_count": len(files),
                        "files": files,
                    }
                    summary["total_files"] += len(files)

            return summary

        except Exception as e:
            print(f"ERROR: Failed to get session summary: {e}")
            return None

    def cleanup_temp_files(self):
        try:
            temp_dir = self.dirs.get("temp")
            if temp_dir and os.path.exists(temp_dir):
                for file in os.listdir(temp_dir):
                    file_path = os.path.join(temp_dir, file)
                    if os.path.isfile(file_path):
                        os.remove(file_path)
                print("INFO: Temporary files cleaned up")
        except Exception as e:
            print(f"WARNING: Failed to cleanup temp files: {e}")

    def _get_timestamp(self):
        if self._download_timestamp is None:
            self._download_timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return self._download_timestamp

    def _log_download(self, original_path: str, downloaded_filename: str):
        try:
            log_file = os.path.join(self.session_dir, "download_log.txt")
            repo_name = downloaded_filename.split("_")[0]
            local_path = os.path.join(self.dirs["files"], downloaded_filename)
            with self._log_lock:
                with open(log_file, "a", encoding="utf-8") as f:
                    f.write(f"{repo_name}/{original_path} -> {local_path}\n")
        except Exception as e:
            print(f"[-] WARNING: Could not write to log file: {e}")

    def download_file(
        self,
        url: str,
        project: str,
        repo_id: str,
        path: str,
        credential: str,
        client=None,
    ):
        try:
            client = client or AzCli(url, pat_token=credential)
            content = client.get_item_text(project, repo_id, path)
            if content:
                timestamp = self._get_timestamp()
                filename = f"{repo_id}_{timestamp}_{os.path.basename(path)}"

                file_path = self.save_file(content, filename, "files")
                if file_path:
                    self._log_download(path, filename)
                    return True
        except Exception as e:
            print(f"[-] ERROR: Failed to download {path}: {e}")
        return False

    def download_parallel(
        self,
        credential: str,
        url: str,
        files_list: list,
        max_threads: int = 5,
        client=None,
    ):
        if not files_list:
            return

        print(f"[*] INFO: Starting parallel download of {len(files_list)} files...")
        client = client or AzCli(url, pat_token=credential)
        repo_cache = {}

        def download_worker(file_info):
            try:
                project = file_info.get("project", {}).get("name", "Unknown")
                repo_name = file_info.get("repository", {}).get("name", "Unknown")
                repo_id = file_info.get("repository", {}).get("id")
                path = file_info.get("path", "")

                if project == "Unknown" or repo_name == "Unknown" or not path:
                    return False

                cache_key = (project.lower(), repo_name.lower())
                if not repo_id:
                    repo_id = repo_cache.get(cache_key)
                if not repo_id and hasattr(client, "resolve_repo_id"):
                    repo_id = client.resolve_repo_id(project, repo_name)
                if not repo_id:
                    repos = client._list_repos(project=project)
                    for repo in repos:
                        if repo.get("name") == repo_name:
                            repo_id = repo.get("id")
                            break

                if not repo_id:
                    return False
                repo_cache[cache_key] = repo_id

                if self.download_file(url, project, repo_id, path, credential, client):
                    return True
            except Exception as e:
                print(f"[-] ERROR: Failed to download file: {e}")
            return False

        with ThreadPoolExecutor(max_workers=max_threads) as executor:
            results = list(executor.map(download_worker, files_list))

        successful_downloads = sum(1 for r in results if r)
        print(
            f"[+] INFO: Successfully downloaded {successful_downloads}/{len(files_list)} files"
        )

        return successful_downloads


download_manager = None


def reset_download_manager():
    global download_manager
    download_manager = None


def get_download_manager(base_dir="downloads", org_name=None):
    global download_manager
    if download_manager is None:
        download_manager = DownloadManager(base_dir, org_name)
    return download_manager
