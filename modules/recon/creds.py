import signal
import requests
import traceback
from modules.core import get_auth_headers, timeout_handler, rate_limiter


class Creds:
    def __init__(self, client):
        self.client = client

    def execute(self, project: str = None, download: bool = False):
        signal.signal(signal.SIGINT, timeout_handler)

        try:
            org_url = self.client.org_url
            api_url = f"{org_url.replace('dev.azure.com', 'almsearch.dev.azure.com')}/_apis/search/codeAdvancedQueryResults?api-version=7.1-preview.1"

            sensitive_terms = [
                "password=",
                "pwd=",
                "secret=",
                "key=",
                "token=",
                "api-key",
                "client-secret",
                "connection-string",
                "azure.cosmos.key",
                "azure.cosmos.uri",
                "instrumentation-key",
                "aws-access-key-id",
                "aws-secret-access-key",
                "-----BEGIN PRIVATE KEY-----",
                "-----BEGIN RSA PRIVATE KEY-----",
                "mongodb://",
                "redis://",
                "mysql://",
                "postgres://",
                "jwt_secret",
                "private_key",
                "client_secret",
            ]

            search_payload = {
                "searchText": " OR ".join(sensitive_terms),
                "skipResults": 0,
                "takeResults": 1000,
                "includeSnippet": True,
            }

            pat_token = (
                self.client.pat_token if hasattr(self.client, "pat_token") else None
            )
            azure_token = self.client.get_access_token() if not pat_token else None
            headers = get_auth_headers(pat_token=pat_token, azure_token=azure_token)

            all_results = []
            skip_results = 0

            while True:
                search_payload["skipResults"] = skip_results
                if hasattr(self.client, "request"):
                    response = self.client.request(
                        "POST", api_url, json=search_payload, headers=headers
                    )
                else:
                    response = rate_limiter.with_retry(requests.post)(
                        api_url, json=search_payload, headers=headers, timeout=30
                    )

                if response.status_code == 200:
                    results = response.json()

                    if (
                        "results" in results
                        and isinstance(results["results"], dict)
                        and "values" in results["results"]
                    ):
                        batch_results = results["results"]["values"]
                        all_results.extend(batch_results)

                        if len(batch_results) < 1000:
                            break

                        skip_results += 1000
                    else:
                        break
                else:
                    break

            if all_results:

                projects_data = {}

                for result in all_results:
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
                            repository.get("id", "")
                            if isinstance(repository, dict)
                            else ""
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

                        if project_name not in projects_data:
                            projects_data[project_name] = []

                        projects_data[project_name].append(
                            {
                                "file_path": file_path,
                                "repository": repo_name,
                                "repo_id": repo_id,
                                "hit_count": hit_count,
                                "hits": result.get("hits", []),
                            }
                        )

                filtered_projects_data = {}
                high_risk_extensions = [
                    ".env",
                    ".config",
                    ".conf",
                    ".ini",
                    ".properties",
                    ".tf",
                    ".tfvars",
                    ".yaml",
                    ".yml",
                    ".json",
                    ".jsonc",
                    ".csv",
                    ".xml",
                    ".java",
                    ".sh",
                    ".pem",
                    ".py",
                    ".ps1",
                    ".md",
                    ".js",
                    ".ts",
                    ".jsx",
                    ".tsx",
                    ".php",
                    ".rb",
                    ".go",
                    ".rs",
                    ".cpp",
                    ".c",
                    ".h",
                    ".hpp",
                    ".cs",
                    ".vb",
                    ".sql",
                    ".pl",
                    ".r",
                    ".m",
                    ".swift",
                    ".kt",
                    ".scala",
                    ".clj",
                    ".hs",
                    ".dockerfile",
                    ".dockerignore",
                    ".gitignore",
                    ".gitattributes",
                ]

                for project_name, files in projects_data.items():
                    filtered_files = []
                    for file_data in files:
                        file_path = file_data["file_path"]
                        if any(
                            file_path.lower().endswith(ext)
                            for ext in high_risk_extensions
                        ):
                            filtered_files.append(file_data)

                    if filtered_files:
                        filtered_projects_data[project_name] = filtered_files

                for project_name, files in filtered_projects_data.items():

                    for file_data in files:
                        file_path = file_data["file_path"]
                        repository = file_data["repository"]
                        repo_id = file_data.get("repo_id")
                        hits = file_data["hits"]

                        print(f"\n[>] {repository}{file_path}")

                        if hits:
                            try:
                                file_content = None
                                file_download_attempted = False
                                for i, hit in enumerate(hits):
                                    snippet = hit.get("codeSnippet")
                                    if not snippet:
                                        if not file_download_attempted:
                                            file_content = self._get_file_content(
                                                project_name, repository, file_path, repo_id
                                            )
                                            file_download_attempted = True
                                        
                                        if file_content:
                                            char_offset = hit.get("charOffset", 0)
                                            length = hit.get("length", 0)
                                            start = max(0, char_offset - 20)
                                            end = min(
                                                len(file_content), char_offset + length + 20
                                            )
                                            snippet = file_content[start:end]
                                    
                                    if snippet:
                                        snippet = snippet.replace("\n", " ").replace("\r", " ")
                                        snippet = " ".join(snippet.split())
                                        if snippet.strip().startswith("https://") or snippet.strip().startswith("http://"):
                                            continue
                                        print(f'\t{i+1}. "{snippet}"')
                            except Exception:
                                pass

        except Exception as ex:
            print(f"\n[-] ERROR: {ex}")
            traceback.print_exc()

    def _get_file_content(
        self, project: str, repository: str, file_path: str, repo_id: str = None
    ) -> str:
        try:
            repo_id = repo_id or self.client.resolve_repo_id(project, repository)
            if not repo_id:
                return ""
            return self.client.get_item_text(project, repo_id, file_path)
        except Exception as e:
            print(f"[-] ERROR: {e}")
            return ""
