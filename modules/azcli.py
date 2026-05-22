import requests
from urllib.parse import quote, urlencode
from typing import Any, Dict, List, Optional
from msrest.authentication import BasicAuthentication, BasicTokenAuthentication
from azure.devops.connection import Connection
from azure.devops.v7_0.member_entitlement_management.models import (
    UserEntitlement,
    AccessLevel,
)
from azure.devops.v7_0.git.models import GitQueryCommitsCriteria
from azure.devops.v7_0.identity.models import Identity
from azure.identity import DefaultAzureCredential
from modules.core import get_auth_headers, rate_limiter
import msrest.service_client
msrest.service_client.ServiceClient.send = rate_limiter.with_retry(msrest.service_client.ServiceClient.send)


class AzCli:

    def __init__(
        self,
        org_url: str,
        pat_token: Optional[str] = None,
        proxy: Optional[str] = None,
    ):
        self.org_url = org_url.rstrip("/")
        self.url = self.org_url
        self.pat_token = pat_token
        self.proxy = proxy
        self.proxies = {"http": proxy, "https": proxy} if proxy else None
        self._repo_id_cache = {}
        self._user_descriptor_cache = {}
        self.session = requests.Session()
        if self.proxies:
            self.session.proxies.update(self.proxies)

        if pat_token:
            credentials = BasicAuthentication("", pat_token)
        else:
            try:
                azure_cred = DefaultAzureCredential()
                token = azure_cred.get_token("499b84ac-1321-427f-aa17-267ca6975798/.default").token
                credentials = BasicTokenAuthentication({"access_token": token})
            except Exception as e:
                print(f"[-] WARNING: Azure AD token fetch failed: {e}")
                credentials = BasicAuthentication("", "")
        self.connection = Connection(base_url=org_url, creds=credentials)
        self.core_client = self.connection.clients.get_core_client()
        self.git_client = self.connection.clients.get_git_client()
        self.identity_client = self.connection.clients.get_identity_client()
        self.mem_client = (
            self.connection.clients.get_member_entitlement_management_client()
        )
        self.wit_client = self.connection.clients.get_work_item_tracking_client()
        self.pipelines_client = self.connection.clients.get_pipelines_client()
        self.se_client = self.connection.clients.get_service_endpoint_client()
        self.team_client = self.connection.clients.get_core_client()
        self.graph_client = self.connection.clients.get_graph_client()
 
    def get_access_token(self, verify_only=False):
        if self.pat_token:
            return self.pat_token if not verify_only else (True, "PAT Token")
 
        try:
            credential = DefaultAzureCredential()
            token = credential.get_token("499b84ac-1321-427f-aa17-267ca6975798/.default")
 
            if token and token.token:
                if verify_only:
                    return True, "Azure AD"
                return token.token
            else:
                if verify_only:
                    return False, "No token received"
                return None
        except Exception as e:
            error_msg = f"Azure AD auth failed: {str(e)}"
            if verify_only:
                return False, error_msg
            print(f"[-] ERROR: {error_msg}")
            return None

    def _headers(self):
        if self.pat_token:
            return get_auth_headers(pat_token=self.pat_token)
        azure_token = self.get_access_token()
        return (
            get_auth_headers(azure_token=azure_token)
            if azure_token
            else get_auth_headers()
        )

    def request(self, method: str, url: str, **kwargs):
        kwargs.setdefault("headers", self._headers())
        kwargs.setdefault("timeout", 30)
        if self.proxies and "proxies" not in kwargs:
            kwargs["proxies"] = self.proxies
        return rate_limiter.with_retry(self.session.request)(method, url, **kwargs)

    def _invoke_impl(
        self,
        area: str,
        resource: str,
        method: str = "GET",
        data: Optional[Dict[str, Any]] = None,
        api_version: str = "7.1",
        route_parameters: Optional[Dict[str, Any]] = None,
        query_parameters: Optional[Dict[str, Any]] = None,
        project: Optional[str] = None,
    ):
        route_parameters = route_parameters or {}
        query_parameters = dict(query_parameters or {})

        if not project and query_parameters.get("project"):
            project = query_parameters.pop("project")

        resource = resource.strip("/")
        if route_parameters.get("repositoryId") and resource == "repositories":
            resource = f"repositories/{route_parameters['repositoryId']}"

        project_part = f"/{quote(str(project), safe='')}" if project else ""
        api_path = f"_apis/{area}/{resource}" if resource else f"_apis/{area}"
        url = f"{self.org_url}{project_part}/{api_path}"
        query_parameters["api-version"] = api_version
        url = f"{url}?{urlencode(query_parameters)}"

        response = self.request(method, url, json=data if data is not None else None)
        if response.status_code == 204:
            return {}
        if 200 <= response.status_code < 300:
            if not response.text:
                return {}
            content_type = response.headers.get("Content-Type", "")
            return (
                response.json()
                if "json" in content_type.lower()
                else {"content": response.text}
            )

        print(
            f"[-] ERROR: {method} {url} failed with HTTP "
            f"{response.status_code}: {response.text[:500]}"
        )
        return None

    def _list_projects(self) -> List[Dict[str, Any]]:
        try:
            projects = self.core_client.get_projects()
            return [
                {
                    "id": project.id,
                    "name": project.name,
                    "description": project.description or "",
                    "url": project.url,
                    "state": project.state,
                    "visibility": project.visibility,
                    "last_update_time": (
                        project.last_update_time.isoformat()
                        if project.last_update_time
                        else None
                    ),
                }
                for project in projects
            ]
        except Exception as e:
            print(f"[-] ERROR: {e}")
            return []

    def add_user(self, user_email: str, license_type: str) -> bool:

        try:
            user_entitlement = UserEntitlement(
                AccessLevel(account_license_type=license_type),
                user=Identity(principal_name=user_email, subject_kind="user"),
            )

            result = self.mem_client.add_user_entitlement(
                user_entitlement=user_entitlement
            )

            if result and getattr(result, "is_success", False):
                print(
                    f"[+] SUCCESS: User {user_email} added with license {license_type}"
                )
                return True
            else:
                errors = getattr(result, "errors", []) or []
                reason = errors[0].get("value", "unknown error") if errors else "unknown error"
                print(f"[-] ERROR: Failed to add user {user_email}: {reason}")
                return False

        except Exception as e:
            print(f"[-] ERROR: {e}")
            return False

    def _list_users(self) -> List[Dict[str, Any]]:
        try:
            if self.mem_client is None:
                return []

            continuation_token = None
            users = []
            original_send = self.mem_client._send
            captured_token = None

            def wrapped_send(request, headers=None, content=None, **kwargs):
                nonlocal captured_token
                response = original_send(request, headers, content, **kwargs)
                if response and hasattr(response, "headers"):
                    for k, v in response.headers.items():
                        if k.lower() == "x-ms-continuationtoken":
                            captured_token = v
                            break
                return response

            self.mem_client._send = wrapped_send

            try:
                while True:
                    captured_token = None
                    user_entitlements = self.mem_client.search_user_entitlements(
                        continuation_token=continuation_token
                    )
                    
                    if hasattr(user_entitlements, "members") and user_entitlements.members:
                        for entitlement in user_entitlements.members:
                            if hasattr(entitlement, "user") and entitlement.user:
                                users.append(
                                    {
                                        "displayName": entitlement.user.display_name or "",
                                        "principalName": entitlement.user.principal_name or "",
                                        "mailAddress": entitlement.user.principal_name or "",
                                        "subjectKind": entitlement.user.subject_kind or "user",
                                        "descriptor": entitlement.user.descriptor or "",
                                        "accessLevel": {
                                            "displayName": (
                                                entitlement.access_level.license_display_name
                                                if entitlement.access_level
                                                else ""
                                            )
                                        },
                                    }
                                )
                    
                    if not captured_token or captured_token == continuation_token:
                        break
                    continuation_token = captured_token
            finally:
                self.mem_client._send = original_send

            return users

        except Exception as e:
            print(f"[-] ERROR: {e}")
            return []

    def get_user_descriptor(self, user_email: str) -> Optional[str]:

        user_email_lower = (user_email or "").lower()
        if user_email_lower in self._user_descriptor_cache:
            return self._user_descriptor_cache[user_email_lower]

        users = self._list_users()
        for user in users:
            if (
                user.get("principalName", "").lower() == user_email_lower
                or user.get("mailAddress", "").lower() == user_email_lower
            ):
                descriptor = user.get("descriptor")
                self._user_descriptor_cache[user_email_lower] = descriptor
                return descriptor
        return None

    def _list_groups(self, project: Optional[str] = None) -> List[Dict[str, Any]]:
        try:
            continuation_token = None
            group_list = []
            original_send = self.graph_client._send
            captured_token = None

            def wrapped_send(request, headers=None, content=None, **kwargs):
                nonlocal captured_token
                response = original_send(request, headers, content, **kwargs)
                if response and hasattr(response, "headers"):
                    for k, v in response.headers.items():
                        if k.lower() in ("x-ms-continuationtoken", "continuationtoken"):
                            captured_token = v
                            break
                return response

            self.graph_client._send = wrapped_send

            try:
                while True:
                    captured_token = None
                    if project:
                        projects = self.core_client.get_projects()
                        project_id = None
                        for proj in projects:
                            if proj.name == project:
                                project_id = proj.id
                                break

                        if project_id:
                            scope_descriptor = self.graph_client.get_descriptor(project_id).value
                            groups_response = self.graph_client.list_groups(
                                scope_descriptor=scope_descriptor,
                                continuation_token=continuation_token
                            )
                        else:
                            print(f"[-] ERROR: Project '{project}' not found")
                            return []
                    else:
                        groups_response = self.graph_client.list_groups(
                            continuation_token=continuation_token
                        )

                    if hasattr(groups_response, "graph_groups"):
                        groups = groups_response.graph_groups
                    else:
                        groups = groups_response

                    for group in groups:
                        group_list.append(
                            {
                                "displayName": group.display_name or "",
                                "principalName": group.principal_name or "",
                                "description": group.description or "",
                                "descriptor": group.descriptor or "",
                            }
                        )

                    next_token = getattr(groups_response, "continuation_token", None) or captured_token
                    if not next_token or next_token == continuation_token:
                        break
                    continuation_token = next_token
            finally:
                self.graph_client._send = original_send

            return group_list
        except Exception as e:
            print(f"[-] ERROR: Failed to retrieve groups: {e}")
            return []

    def list_group_members(self, group_descriptor: str) -> List[Dict[str, Any]]:
        try:
            memberships_response = self.graph_client.list_memberships(
                subject_descriptor=group_descriptor, direction="down"
            )

            member_list = []
            if hasattr(memberships_response, "graph_memberships"):
                memberships = memberships_response.graph_memberships
            else:
                memberships = memberships_response

            for membership in memberships:
                try:
                    member_descriptor = membership.member_descriptor
                    headers = get_auth_headers(pat_token=self.pat_token)
                    url = f"{self.org_url}/_apis/graph/subjects/{member_descriptor}?api-version=7.1"

                    response = self.request("GET", url, headers=headers, timeout=10)
                    if response.status_code == 200:
                        member_data = response.json()
                        member_list.append(
                            {
                                "displayName": member_data.get("displayName", ""),
                                "principalName": member_data.get("principalName", ""),
                                "mailAddress": member_data.get("mailAddress", ""),
                                "type": member_data.get("subjectKind", ""),
                                "descriptor": member_descriptor,
                            }
                        )
                    else:
                        member_list.append(
                            {
                                "displayName": "",
                                "principalName": "",
                                "mailAddress": "",
                                "type": "",
                                "descriptor": member_descriptor,
                            }
                        )
                except Exception as e:
                    print(f"WARNING: Failed to get member details: {e}")
                    member_list.append(
                        {
                            "displayName": "",
                            "principalName": "",
                            "mailAddress": "",
                            "type": "",
                            "descriptor": membership.member_descriptor or "",
                        }
                    )
                    continue

            return member_list
        except Exception as e:
            print(f"[-] ERROR: Failed to retrieve group members: {e}")
            return []

    def add_group_membership(
        self, group_descriptor: str, member_descriptor: str
    ) -> bool:
        try:
            self.graph_client.add_membership(
                subject_descriptor=member_descriptor,
                container_descriptor=group_descriptor,
            )
            print(
                f"[+] SUCCESS: Added member {member_descriptor} to group {group_descriptor}"
            )
            return True
        except Exception as e:
            print(f"[-] ERROR: {e}")
            return False

    def remove_group_membership(
        self, group_descriptor: str, member_descriptor: str
    ) -> bool:
        try:
            self.graph_client.remove_membership(
                subject_descriptor=member_descriptor,
                container_descriptor=group_descriptor,
            )
            print(
                f"[+] SUCCESS: Removed member {member_descriptor} from group {group_descriptor}"
            )
            return True
        except Exception as e:
            print(f"[-] ERROR: {e}")
            return False

    def _list_repos(self, project: Optional[str] = None) -> List[Dict[str, Any]]:

        try:
            if project:
                repos = self.git_client.get_repositories(project=project)
            else:
                repos = self.git_client.get_repositories()

            result = []
            for repo in repos:
                project_name = ""
                if hasattr(repo, "project"):
                    if hasattr(repo.project, "name"):
                        project_name = repo.project.name
                    elif isinstance(repo.project, dict):
                        project_name = repo.project.get("name", "")

                result.append(
                    {
                        "id": repo.id,
                        "name": repo.name,
                        "url": repo.url,
                        "defaultBranch": repo.default_branch or "",
                        "size": getattr(repo, "size", 0) or 0,
                        "remoteUrl": repo.remote_url or "",
                        "sshUrl": repo.ssh_url or "",
                        "webUrl": repo.web_url or "",
                        "project": project_name,
                        "lastUpdateTime": (
                            getattr(repo, "last_update_time", None).isoformat()
                            if getattr(repo, "last_update_time", None)
                            else None
                        ),
                    }
                )
            return result
        except Exception as e:
            print(f"[-] ERROR: {e}")
            return []

    def resolve_repo_id(self, project: str, repository: str) -> Optional[str]:
        if not project or not repository:
            return None

        cache_key = (project.lower(), repository.lower())
        if cache_key in self._repo_id_cache:
            return self._repo_id_cache[cache_key]

        for repo in self._list_repos(project=project):
            if (
                repo.get("id") == repository
                or repo.get("name", "").lower() == repository.lower()
            ):
                repo_id = repo.get("id")
                self._repo_id_cache[cache_key] = repo_id
                return repo_id
        return None

    def list_repo_items(
        self,
        project: str,
        repo_id: str,
        top: int = 100,
        recursion_level: str = "OneLevel",
    ) -> List[Dict[str, Any]]:

        try:
            items = self.git_client.get_items(
                repository_id=repo_id,
                project=project,
                recursion_level=recursion_level,
            )

            return [
                {
                    "path": item.path or "",
                    "objectId": item.object_id or "",
                    "gitObjectType": item.git_object_type or "",
                    "isFolder": getattr(item, "is_folder", False) or False,
                    "url": item.url or "",
                }
                for item in items
            ]
        except Exception as e:
            print(f"[-] ERROR: {e}")
            return []

    def list_repo_commits(
        self, project: str, repo_id: str, top: int = 50
    ) -> List[Dict[str, Any]]:

        try:
            commits = self.git_client.get_commits(
                repository_id=repo_id,
                search_criteria=GitQueryCommitsCriteria(),
                project=project,
                top=top,
            )

            return [
                {
                    "commitId": commit.commit_id or "",
                    "author": {
                        "name": commit.author.name if commit.author else "",
                        "email": commit.author.email if commit.author else "",
                        "date": (
                            commit.author.date.isoformat()
                            if commit.author and commit.author.date
                            else None
                        ),
                    },
                    "committer": {
                        "name": commit.committer.name if commit.committer else "",
                        "email": commit.committer.email if commit.committer else "",
                        "date": (
                            commit.committer.date.isoformat()
                            if commit.committer and commit.committer.date
                            else None
                        ),
                    },
                    "comment": commit.comment or "",
                    "url": commit.url or "",
                    "remoteUrl": commit.remote_url or "",
                }
                for commit in commits
            ]
        except Exception as e:
            print(f"Error listing repository commits: {e}")
            return []

    def get_item_metadata(
        self, project: str, repo_id: str, path: str
    ) -> Optional[Dict[str, Any]]:

        try:
            item = self.git_client.get_item(
                repository_id=repo_id, project=project, path=path
            )

            return {
                "path": item.path or "",
                "objectId": item.object_id or "",
                "gitObjectType": item.git_object_type or "",
                "isFolder": getattr(item, "is_folder", False) or False,
                "url": item.url or "",
            }
        except Exception as e:
            print(f"Error getting item metadata: {e}")
            return None

    def get_blob_text(
        self, project: str, repo_id: str, object_id: str
    ) -> Optional[str]:
        try:
            url = (
                f"{self.org_url}/{quote(str(project), safe='')}/_apis/git/repositories"
                f"/{repo_id}/blobs/{object_id}"
                f"?$format=text&api-version=7.1"
            )
            headers = self._headers()
            headers["Accept"] = "text/plain"
            response = self.request("GET", url, headers=headers)
            if response.status_code == 200:
                return response.text
            return None
        except Exception as e:
            print(f"Error getting blob text: {e}")
            return None

    def get_item_text(self, project: str, repo_id: str, path: str) -> Optional[str]:

        try:
            item = self.git_client.get_item(repository_id=repo_id, path=path, project=project, include_content=True)
            if item and hasattr(item, "content"):
                return item.content
            return None
        except Exception as e:
            print(f"Error getting item text: {e}")
            return None

    def _list_teams(self, project: Optional[str] = None) -> List[Dict[str, Any]]:

        try:
            def _get_paginated_teams(proj_id):
                teams_list = []
                top = 100
                skip = 0
                while True:
                    batch = self.team_client.get_teams(project_id=proj_id, top=top, skip=skip)
                    if not batch:
                        break
                    teams_list.extend(batch)
                    if len(batch) < top:
                        break
                    skip += top
                return teams_list

            if project:
                teams = _get_paginated_teams(project)
            else:
                projects = self.core_client.get_projects()
                teams = []
                for proj in projects:
                    project_teams = _get_paginated_teams(proj.name)
                    for team in project_teams:
                        team.project_name = proj.name
                    teams.extend(project_teams)

            return [
                {
                    "id": team.id or "",
                    "name": team.name or "",
                    "description": team.description or "",
                    "url": team.url or "",
                    "identityUrl": team.identity_url or "",
                    "projectName": getattr(team, "project_name", "") or "",
                }
                for team in teams
            ]
        except Exception as e:
            print(f"Error listing teams: {e}")
            return []

    def list_team_members(self, project: str, team: str) -> List[Dict[str, Any]]:

        try:
            members = self.team_client.get_team_members_with_extended_properties(
                project=project, team_id=team
            )

            return [
                {
                    "displayName": member.display_name or "",
                    "principalName": member.principal_name or "",
                    "mailAddress": member.principal_name or "",
                    "type": member.descriptor or "",
                }
                for member in members
            ]
        except Exception as e:
            print(f"Error listing team members: {e}")
            return []

    def get_pipelines(self, project: str) -> List[Dict[str, Any]]:

        try:
            pipelines = self.pipelines_client.get_pipelines(project=project)
            return [
                {
                    "id": pipeline.id,
                    "name": pipeline.name,
                    "url": pipeline.url,
                    "revision": pipeline.revision,
                    "folder": pipeline.folder,
                    "type": pipeline.type,
                }
                for pipeline in pipelines
            ]
        except Exception as e:
            print(f"Error getting pipelines: {e}")
            return []

    def get_pipeline_runs(self, project: str, pipeline_id: int) -> List[Dict[str, Any]]:

        try:
            runs = self.pipelines_client.get_runs(
                project=project, pipeline_id=pipeline_id
            )
            return [
                {
                    "id": run.id,
                    "name": run.name,
                    "state": run.state,
                    "result": run.result,
                    "created_date": (
                        run.created_date.isoformat() if run.created_date else ""
                    ),
                    "finished_date": (
                        run.finished_date.isoformat() if run.finished_date else ""
                    ),
                    "url": run.url,
                }
                for run in runs
            ]
        except Exception as e:
            print(f"Error getting pipeline runs: {e}")
            return []

    def get_service_endpoints(self, project: str) -> List[Dict[str, Any]]:

        try:
            endpoints = self.se_client.get_service_endpoints(project=project)
            return [
                {
                    "id": endpoint.id,
                    "name": endpoint.name,
                    "type": endpoint.type,
                    "url": endpoint.url,
                    "description": endpoint.description or "",
                    "authorization": (
                        endpoint.authorization.scheme if endpoint.authorization else ""
                    ),
                    "is_ready": endpoint.is_ready,
                }
                for endpoint in endpoints
            ]
        except Exception as e:
            print(f"Error getting service endpoints: {e}")
            return []

    def get_pipeline_log(
        self, project: str, pipeline_id: int, run_id: int, log_id: int
    ) -> Optional[str]:

        try:
            log = self.pipelines_client.get_log(project, pipeline_id, run_id, log_id)
            return log.content if log else None
        except Exception as e:
            print(f"Error getting pipeline log: {e}")
            return None
