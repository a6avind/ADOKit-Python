import base64
import signal
import sys
import requests
from modules.azcli import AzCli
from modules.display import DisplayManager
from modules.download import get_download_manager
from modules.core import get_auth_headers, timeout_handler, rate_limiter


class Search:
    def __init__(self, client):
        self.client = client
        self.search_url = client.org_url.replace(
            "dev.azure.com", "almsearch.dev.azure.com"
        )
        self.api_url = f"{self.search_url}/_apis/search/codeAdvancedQueryResults?api-version=7.0-preview"

    def search_code(
        self, search: str = "", project: str = None, download: bool = False
    ):
        signal.signal(signal.SIGINT, timeout_handler)
        try:
            self._search_code(search, project, download)
        except Exception as ex:
            print(f"\n[-] ERROR: {ex}")

    def search_files(
        self, search: str = "", project: str = None, download: bool = False
    ):
        signal.signal(signal.SIGINT, timeout_handler)
        try:
            self._search_files(search, project, download)
        except Exception as ex:
            print(f"\n[-] ERROR: {ex}")

    def _make_api_request(self, search_query: str, search_type: str):
        pat_token = self.client.pat_token if hasattr(self.client, "pat_token") else None
        azure_token = self.client.get_access_token() if not pat_token else None
        headers = get_auth_headers(pat_token=pat_token, azure_token=azure_token)

        search_payload = {
            "searchText": search_query,
            "skipResults": 0,
            "takeResults": 1000,
            "includeSnippet": True,
        }

        try:
            response = rate_limiter.with_retry(requests.post)(
                self.api_url, json=search_payload, headers=headers, timeout=30
            )
            return response
        except requests.exceptions.RequestException as e:
            print(f"[-] ERROR: Network request failed - {e}")
            return None

    def _process_search_results(self, results, project: str, search_type: str):
        if (
            "results" in results
            and isinstance(results["results"], dict)
            and "values" in results["results"]
        ):
            actual_results = results["results"]["values"]
            print(
                f"[*] INFO: Found {len(actual_results)} files with matching {search_type}"
            )

            matching_files = []
            for result in actual_results:
                if isinstance(result, dict):
                    file_path = result.get("path", "N/A")
                    repository = result.get("repository", "N/A")
                    project_name = result.get("project", "N/A")
                    hit_count = result.get("hitCount", 0)

                    if (
                        project
                        and project.lower() != "all"
                        and project_name.lower() != project.lower()
                    ):
                        continue

                    file_info = {
                        "path": file_path,
                        "repository": {"name": repository},
                        "project": {"name": project_name},
                        "size": 0,
                        "url": f"{self.client.org_url}/{project_name}/_git/{repository}{file_path}",
                        "hit_count": hit_count,
                    }
                    matching_files.append(file_info)

            return matching_files
        return []

    def _search_code(self, search: str, project: str, download: bool):
        search_terms = [term.strip() for term in search.split(",") if term.strip()]
        if not search_terms:
            print("[-] ERROR: No search terms provided")
            return

        print(
            f"\n[*] INFO: Searching for code content: '{search}' using Azure DevOps Code Search API..."
        )

        response = self._make_api_request(" OR ".join(search_terms), "code")

        if response and response.status_code == 200:
            results = response.json()
            matching_files = self._process_search_results(results, project, "code")

            if matching_files:
                print(
                    f"\n[+] SUCCESS: Found {len(matching_files)} files with matching code content"
                )
                DisplayManager.display_search(matching_files, "CODE FILES")
                self._handle_download(matching_files, search, project, download)
            else:
                print("[-] INFO: No code matches found")
        else:
            if response:
                print(
                    f"[-] ERROR: API request failed with status {response.status_code}\nResponse: {response.text}"
                )
            else:
                print("[-] ERROR: Failed to make API request")

    def _handle_download(
        self, matching_files: list, search: str, project: str, download: bool
    ):
        download_manager = get_download_manager()
        if download_manager:
            download_manager.save_search_results(matching_files, search, project)

            if download and matching_files:
                print(f"\n[*] INFO: Starting parallel downloads...")
                download_manager.download_parallel(
                    self.client.pat_token, self.client.org_url, matching_files
                )

    def _search_files(self, search: str, project: str, download: bool):
        if not search:
            search_terms = [
                ".properties",
                ".json",
                ".yaml",
                ".yml",
                ".xml",
                ".ini",
                ".cfg",
                ".conf",
                ".config",
                ".env",
            ]
            print(f"[*] INFO: Using default file type patterns")
        else:
            search_terms = [term.strip() for term in search.split(",") if term.strip()]

        if not search_terms:
            print("[-] ERROR: No search terms provided")
            return

        print(f"\n[*] INFO: Searching for files using Azure DevOps Code Search API...")

        response = self._make_api_request(" OR ".join(search_terms), "files")

        if response and response.status_code == 200:
            matching_files = self._process_search_results(
                response.json(), project, "files"
            )

            if matching_files:
                print(
                    f"\n[+] SUCCESS: Found {len(matching_files)} files matching search criteria"
                )
                DisplayManager.display_search(matching_files, "FILES")
                self._handle_download(matching_files, search, project, download)
            else:
                print("[-] INFO: No files found matching the search criteria")
        else:
            if response:
                print(
                    f"[-] ERROR: API request failed with status {response.status_code}\nResponse: {response.text}"
                )
            else:
                print("[-] ERROR: Failed to make API request")
