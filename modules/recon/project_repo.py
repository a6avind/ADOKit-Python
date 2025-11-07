from modules.core import DataObject
from modules.azcli import AzCli


class ProjectRepo:
    def __init__(self, client):
        self.client = client
        self._projects_cache = None
        self._repos_cache = {}

    def list_projects(self, search: str = ""):
        try:
            if self._projects_cache is not None and not search:
                projects = self._projects_cache
            else:
                projects = self.client._list_projects()
                if not search:
                    self._projects_cache = projects

            if not projects:
                return []

            normalized = []
            for p in projects:
                if search and search.lower() not in p.get("name", "").lower():
                    continue
                normalized.append(DataObject(p, "Project"))
            return normalized
        except Exception as ex:
            return []

    def list_repos(self, project: str = None, search: str = ""):
        try:
            cache_key = project or "all"
            if cache_key in self._repos_cache and not search:
                data = self._repos_cache[cache_key]
            else:
                data = self.client._list_repos(project)
                if not search:
                    self._repos_cache[cache_key] = data

            if not data:
                return []

            normalized = []
            for repo in data:
                if search and search.lower() not in repo.get("name", "").lower():
                    continue
                normalized.append(DataObject(repo, "Repo"))
            return normalized
        except Exception as ex:
            print(f"\n[-] ERROR listing repositories: {ex}")
            return []

    def clear_cache(self):
        self._projects_cache = None
        self._repos_cache.clear()
