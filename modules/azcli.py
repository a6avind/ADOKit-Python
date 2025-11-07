import base64
import requests
from typing import Any, Dict, List, Optional
from msrest.authentication import BasicAuthentication
from azure.devops.connection import Connection
from azure.devops.v7_0.core.core_client import CoreClient
from azure.devops.v7_0.git.git_client import GitClient
from azure.devops.v7_0.identity.identity_client import IdentityClient
from azure.devops.v7_0.member_entitlement_management.member_entitlement_management_client import (
    MemberEntitlementManagementClient,
)
from azure.devops.v7_0.member_entitlement_management.models import (
    UserEntitlement,
    AccessLevel,
    UserEntitlementOperationReference,
    UserEntitlementOperationResult,
)
from azure.devops.v7_0.work_item_tracking.work_item_tracking_client import (
    WorkItemTrackingClient,
)
from azure.devops.v7_0.pipelines.pipelines_client import PipelinesClient
from azure.devops.v7_0.service_endpoint.service_endpoint_client import (
    ServiceEndpointClient,
)
from azure.devops.v7_0.wiki.wiki_client import WikiClient
from azure.devops.v7_0.work.work_client import WorkClient
from azure.devops.v7_1.core.core_client import CoreClient as TeamCoreClient
from azure.devops.v7_0.identity.models import Identity
from azure.devops.v7_0.graph.graph_client import GraphClient
from azure.devops.v7_0.graph.models import GraphGroup, GraphUser, GraphMembership
from azure.identity import DefaultAzureCredential
from azure.core.credentials import AccessToken
from modules.core import get_auth_headers, rate_limiter


class AzCli:

    def __init__(self, org_url: str, pat_token: Optional[str] = None):
        self.org_url = org_url.rstrip("/")
        self.pat_token = pat_token

        if pat_token:
            credentials = BasicAuthentication("", pat_token)
        else:
            credentials = DefaultAzureCredential()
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
            token = credential.get_token("https://vssps.dev.azure.com/.default")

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

            if (
                result
                and hasattr(result, "operation_result")
                and result.operation_result == UserEntitlementOperationResult.SUCCESS
            ):
                print(
                    f"[+] SUCCESS: User {user_email} added with license {license_type}"
                )
                return True
            else:
                print(f"[-] ERROR: Failed to add user {user_email}")
                return False

        except Exception as e:
            return False

    def _list_users(self) -> List[Dict[str, Any]]:
        try:
            if self.mem_client is None:
                return []

            user_entitlements = self.mem_client.search_user_entitlements()
            users = []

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

            return users

        except Exception as e:
            return []

    def get_user_descriptor(self, user_email: str) -> Optional[str]:

        users = self._list_users()
        user_email_lower = (user_email or "").lower()
        for user in users:
            if (
                user.get("principalName", "").lower() == user_email_lower
                or user.get("mailAddress", "").lower() == user_email_lower
            ):
                return user.get("descriptor")
        return None

    def _list_groups(self, project: Optional[str] = None) -> List[Dict[str, Any]]:
        try:
            if project:
                projects = self.core_client.get_projects()
                project_id = None
                for proj in projects:
                    if proj.name == project:
                        project_id = proj.id
                        break

                if project_id:
                    scope_descriptor = self.graph_client.get_descriptor(project_id)
                    groups_response = self.graph_client.list_groups(
                        scope_descriptor=scope_descriptor
                    )
                else:
                    print(f"[-] ERROR: Project '{project}' not found")
                    return []
            else:
                groups_response = self.graph_client.list_groups()

            group_list = []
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
                    url = f"{self.org_url}/_apis/graph/subjects/{member_descriptor}?api-version=7.0"

                    response = rate_limiter.with_retry(requests.get)(
                        url, headers=headers, timeout=10
                    )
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
            result = self.identity_client.add_member_to_group(
                group_descriptor=group_descriptor, member_descriptor=member_descriptor
            )

            if result:
                print(
                    f"[+] SUCCESS: Added member {member_descriptor} to group {group_descriptor}"
                )
                return True
            else:
                print(f"[-] ERROR: Failed to add member to group")
                return False
        except Exception as e:
            return False

    def remove_group_membership(
        self, group_descriptor: str, member_descriptor: str
    ) -> bool:

        try:
            result = self.identity_client.remove_member_from_group(
                group_descriptor=group_descriptor, member_descriptor=member_descriptor
            )

            if result:
                print(
                    f"[+] SUCCESS: Removed member {member_descriptor} from group {group_descriptor}"
                )
                return True
            else:
                print(f"[-] ERROR: Failed to remove member from group")
                return False
        except Exception as e:
            return False

    def _list_repos(self, project: Optional[str] = None) -> List[Dict[str, Any]]:

        try:
            if project:
                repos = self.git_client.get_repositories(project=project)
            else:
                repos = []
                for proj in self.core_client.get_projects():
                    repos.extend(self.git_client.get_repositories(project=proj.name))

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
            return []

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
            return []

    def list_repo_commits(
        self, project: str, repo_id: str, top: int = 50
    ) -> List[Dict[str, Any]]:

        try:
            commits = self.git_client.get_commits(
                repository_id=repo_id, project=project, top=top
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
            blob = self.git_client.get_blob(
                repository_id=repo_id, project=project, sha1=object_id
            )
            if blob and blob.url:
                response = rate_limiter.with_retry(requests.get)(
                    blob.url, auth=("", self.pat_token), timeout=30
                )
                if response.status_code == 200:
                    return response.text
            return None
        except Exception as e:
            print(f"Error getting blob text: {e}")
            return None

    def get_item_text(self, project: str, repo_id: str, path: str) -> Optional[str]:

        try:
            meta = self.get_item_metadata(project, repo_id, path)
            if not meta:
                return None

            object_id = meta.get("objectId")
            if not object_id:
                return None

            return self.get_blob_text(project, repo_id, object_id)
        except Exception as e:
            print(f"Error getting item text: {e}")
            return None

    def _list_teams(self, project: Optional[str] = None) -> List[Dict[str, Any]]:

        try:
            if project:
                teams = self.team_client.get_teams(project_id=project)
            else:

                projects = self.core_client.get_projects()
                teams = []
                for proj in projects:
                    project_teams = self.team_client.get_teams(project_id=proj.name)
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
