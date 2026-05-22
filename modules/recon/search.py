import signal
import requests
from urllib.parse import quote
from modules.display import DisplayManager
from modules.download import get_download_manager
from modules.core import get_auth_headers, timeout_handler, rate_limiter


class Search:
    def __init__(self, client):
        self.client = client
        self.search_url = client.org_url.replace(
            "dev.azure.com", "almsearch.dev.azure.com"
        )
        self.api_url = f"{self.search_url}/_apis/search/codeAdvancedQueryResults?api-version=7.1-preview.1"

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

    def _make_api_request(self, search_query: str, search_type: str, skip: int = 0):
        pat_token = self.client.pat_token if hasattr(self.client, "pat_token") else None
        azure_token = self.client.get_access_token() if not pat_token else None
        headers = get_auth_headers(pat_token=pat_token, azure_token=azure_token)

        search_payload = {
            "searchText": search_query,
            "skipResults": skip,
            "takeResults": 1000,
            "includeSnippet": True,
        }

        try:
            if hasattr(self.client, "request"):
                response = self.client.request(
                    "POST", self.api_url, json=search_payload, headers=headers
                )
            else:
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
                    project_item = result.get("project", "N/A")
                    repo_name = (
                        repository.get("name", "N/A")
                        if isinstance(repository, dict)
                        else repository
                    )
                    repo_id = (
                        repository.get("id", "") if isinstance(repository, dict) else ""
                    )
                    project_name = (
                        project_item.get("name", "N/A")
                        if isinstance(project_item, dict)
                        else project_item
                    )
                    hit_count = result.get("hitCount", 0)

                    if (
                        project
                        and project.lower() != "all"
                        and project_name.lower() != project.lower()
                    ):
                        continue

                    file_info = {
                        "path": file_path,
                        "repository": {"name": repo_name, "id": repo_id},
                        "project": {"name": project_name},
                        "size": 0,
                        "url": (
                            f"{self.client.org_url}/{quote(project_name, safe='')}"
                            f"/_git/{quote(repo_name, safe='')}"
                            f"?path={quote(file_path, safe='')}"
                        ),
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

        matching_files = []
        skip = 0
        take = 1000
        while True:
            response = self._make_api_request(" OR ".join(search_terms), "code", skip=skip)

            if response and response.status_code == 200:
                results = response.json()
                batch = self._process_search_results(results, project, "code")
                if not batch:
                    break
                matching_files.extend(batch)

                total_values = 0
                if "results" in results and isinstance(results["results"], dict) and "values" in results["results"]:
                    total_values = len(results["results"]["values"])
                
                if total_values < take:
                    break
                skip += take
            else:
                if response:
                    print(
                        f"[-] ERROR: API request failed with status {response.status_code}\nResponse: {response.text}"
                    )
                else:
                    print("[-] ERROR: Failed to make API request")
                break

        if matching_files:
            print(
                f"\n[+] SUCCESS: Found {len(matching_files)} files with matching code content"
            )
            DisplayManager.display_search(matching_files, "CODE FILES")
            self._handle_download(matching_files, search, project, download)
        else:
            print("[-] INFO: No code matches found")

    def _handle_download(
        self, matching_files: list, search: str, project: str, download: bool
    ):
        download_manager = get_download_manager()
        if download_manager:
            download_manager.save_search_results(matching_files, search, project)

            if download and matching_files:
                print("\n[*] INFO: Starting parallel downloads...")
                download_manager.download_parallel(
                    self.client.pat_token,
                    self.client.org_url,
                    matching_files,
                    client=self.client,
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
            print("[*] INFO: Using default file type patterns")
        else:
            search_terms = [term.strip() for term in search.split(",") if term.strip()]

        if not search_terms:
            print("[-] ERROR: No search terms provided")
            return

        print("\n[*] INFO: Searching for files using Azure DevOps Code Search API...")

        matching_files = []
        skip = 0
        take = 1000
        while True:
            response = self._make_api_request(" OR ".join(search_terms), "files", skip=skip)

            if response and response.status_code == 200:
                results = response.json()
                batch = self._process_search_results(
                    results, project, "files"
                )
                if not batch:
                    break
                matching_files.extend(batch)

                total_values = 0
                if "results" in results and isinstance(results["results"], dict) and "values" in results["results"]:
                    total_values = len(results["results"]["values"])
                
                if total_values < take:
                    break
                skip += take
            else:
                if response:
                    print(
                        f"[-] ERROR: API request failed with status {response.status_code}\nResponse: {response.text}"
                    )
                else:
                    print("[-] ERROR: Failed to make API request")
                break

        if matching_files:
            print(
                f"\n[+] SUCCESS: Found {len(matching_files)} files matching search criteria"
            )
            DisplayManager.display_search(matching_files, "FILES")
            self._handle_download(matching_files, search, project, download)
        else:
            print("[-] INFO: No files found matching the search criteria")
